"""P14 comparison contract; these tests need no RTL tools."""
from copy import deepcopy
import json

import pytest

from rtlviz.facts import ResultIdentity, compare_facts, fact
from rtlviz.facts_store import FactsStore


def snapshot(revision='old', **identity):
    return dict(identity=ResultIdentity('top.u', revision, 'full', 'top', 'assumptions').to_dict() | identity,
                module='pipe', fresh=True, based_on_revision=revision, current_revision=revision,
                facts={'path:x->y:delays': fact([1]), 'register:q': fact({'width': 8})},
                collections={'ports': fact(True), 'parameters': fact(True), 'registers': fact(True),
                             'paths': fact(True), 'alignment': fact(True)},
                input_manifest={}, git_commit=None)


@pytest.mark.parametrize('key,value', [('scope_mode', 'subtree'), ('boundary_root', 'top.u'),
                                      ('assumptions_hash', 'different'), ('instance_path', 'top.v')])
def test_refuse_incompatible_identity(key, value):
    with pytest.raises(ValueError, match=key):
        compare_facts(snapshot(), snapshot('new', **{key: value}))


def test_complete_historical_values_and_human_lines():
    old, new = snapshot(), snapshot('new')
    new['facts']['path:x->y:delays'] = fact([2])
    new['facts']['register:q2'] = fact(dict(clock='clk', reset_kind='sync', reset_value='0'))
    result = compare_facts(old, new)
    assert {c['fact'] for c in result['changes']} == {'path:x->y:delays', 'register:q2'}
    assert any('{1} → {2}' in line for line in result['human'])
    assert any('new register q2 (clk, sync reset 0)' in line for line in result['human'])


def test_refinement_and_status_only_are_not_rtl_changes():
    old, new = snapshot(), snapshot()
    old['facts']['path:x->y:delays'] = fact([1], 'provisional', 'budget exhausted')
    new['facts']['path:x->y:delays'] = fact([2])
    result = compare_facts(old, new)
    assert result['changes'] == []
    assert result['refined'][0]['message'] == 'analysis refined'
    assert 'analysis refined' in result['human'][0]
    old['facts']['path:x->y:delays'] = fact([2])
    old['facts']['path:x->y:delays']['reason'] = 'old diagnostic'
    assert compare_facts(old, new)['changes'] == []


@pytest.mark.parametrize('stale', [True, False])
def test_skipped_stale_or_provisional(stale):
    old, new = snapshot(), snapshot('new')
    new['facts']['path:x->y:delays'] = fact([2])
    if stale:
        old['current_revision'] = 'attempted'
        old['fresh'] = False
    else:
        old['facts']['path:x->y:delays'] = fact([1], 'provisional', 'budget exhausted')
    result = compare_facts(old, new)
    assert result['changes'] == []
    assert any(('stale' if stale else 'budget exhausted') in s['reason'] for s in result['skipped'])


def test_missing_unavailable_analysis_is_not_addition():
    old, new = snapshot(), snapshot('new')
    old['collections']['paths'] = fact(None, 'unavailable', 'not analyzed')
    old['facts'].pop('path:x->y:delays')
    assert compare_facts(old, new)['changes'] == []
    assert compare_facts(old, new)['skipped']


def test_scopes_coexist_and_identity_hash_uses_all_fields(tmp_path):
    store = FactsStore(tmp_path / 'facts')
    a, b = snapshot(), snapshot(scope_mode='subtree', boundary_root='top.u')
    pa, pb = store.save(a), store.save(b)
    assert pa != pb
    assert json.loads(pa.read_text())['identity'] == a['identity']
    assert len(store.entries()) == 2
    assert store.latest('top.u', scope_mode='subtree')['identity'] == b['identity']
    assert store.latest('top.u')['identity']['scope_mode'] == 'full'
    c = snapshot(assumptions_hash='different')
    store.save(c)
    with pytest.raises(ValueError, match='ambiguous'):
        store.latest('top.u')


def test_fact_freshness_is_independent(tmp_path):
    old, new = snapshot(), snapshot('new')
    new['facts']['path:x->y:delays'] = fact([2])
    old['facts']['path:x->y:delays']['fresh'] = False
    result = compare_facts(old, new)
    assert not result['changes'] and len(result['skipped']) == 1


def test_newly_available_category_is_not_fabricated_additions():
    old, new = snapshot(), snapshot('new')
    new['facts']['fsm:event'] = fact('12+w')
    new['collections']['fsm'] = fact(True)
    assert not compare_facts(old, new)['changes']


def test_unknown_fact_status_is_never_complete():
    old, new = snapshot(), snapshot('new')
    old['facts']['path:x->y:delays']['status'] = 'unexpected'
    new['facts']['path:x->y:delays'] = fact([2])
    assert not compare_facts(old, new)['changes']


def test_assumptions_use_existing_categories_exclude_run_and_presentation():
    from rtlviz.facts import assumptions_hash
    a = dict(config_snapshot={'standalone_params': {'W': '8'}, 'timeout': 1, 'blocks': {}})
    b = deepcopy(a)
    b['config_snapshot'].update(timeout=999, blocks={'renamed': {'label': 'other'}}, analysis_budgets={'page_seconds': 100})
    assert assumptions_hash(a) == assumptions_hash(b)
    b['config_snapshot']['standalone_params'] = {'W': '9'}
    assert assumptions_hash(a) != assumptions_hash(b)


def test_stale_generation_does_not_destroy_historical_snapshot(tmp_path):
    store = FactsStore(tmp_path / 'facts')
    old = snapshot()
    path = store.save(old)
    stale = deepcopy(old)
    stale.update(fresh=False, current_revision='failed')
    store.save(stale)
    assert store.read(path) == old


def test_head_baseline_requires_clean_source_evidence(tmp_path):
    import hashlib
    import subprocess
    from rtlviz.facts_store import git_provenance, diff_snapshot
    def git(*args):
        return subprocess.run(['git', '-C', str(tmp_path), *args], capture_output=True, check=True)
    git('init')
    source = tmp_path / 'pipe.sv'
    source.write_bytes(b'module pipe; endmodule\n')
    git('add', 'pipe.sv')
    git('-c', 'user.name=P14 test', '-c', 'user.email=p14@example.invalid', 'commit', '-m', 'fixture')
    manifest = {str(source): hashlib.sha256(source.read_bytes()).hexdigest()}
    provenance = git_provenance(tmp_path, manifest)
    assert provenance['matches_commit']
    old = snapshot() | provenance | dict(input_manifest=manifest)
    store = FactsStore(tmp_path / '.rtlviz/facts')
    baseline = store.save(old)
    source.write_bytes(b'module pipe; wire changed; endmodule\n')
    current = snapshot('new')
    current['input_manifest'] = {str(source): hashlib.sha256(source.read_bytes()).hexdigest()}
    current.update(git_provenance(tmp_path, current['input_manifest']))
    current['facts']['path:x->y:delays'] = fact([2])
    assert not current['matches_commit']
    store.save(current)
    result = diff_snapshot(store, current, root=tmp_path)
    assert len(result['changes']) == 1 and store.read(baseline) == old


def test_edited_workspace_is_skipped_until_generated(tmp_path):
    from rtlviz.frontend import file_hash
    source = tmp_path / 'source.sv'
    source.write_text('module m; endmodule\n')
    old = snapshot()
    old['input_manifest'] = {str(source): file_hash(source)}
    store = FactsStore(tmp_path / 'facts')
    store.save(old)
    source.write_text('module m; wire changed; endmodule\n')
    current = store.latest('top.u', check_workspace=True)
    result = compare_facts(old, current)
    assert not result['changes'] and result['skipped']


def test_cli_one_json_and_located_refusal(tmp_path):
    import subprocess
    import sys
    store = FactsStore(tmp_path / 'facts')
    before = store.save(snapshot())
    after = store.save(snapshot('new', assumptions_hash='changed'))
    run = subprocess.run([sys.executable, '-m', 'rtlviz', 'diff', 'top.u', '--snapshot', str(after),
                          '--against', str(before)], capture_output=True, text=True)
    assert run.returncode != 0
    response = json.loads(run.stdout)
    assert response['stage'] == 'facts' and response['file'] and 'line' in response
    assert 'assumptions_hash' in response['message'] and run.stderr


def test_snapshot_optional_phase_facts_ignore_source_and_evidence_churn():
    from rtlviz.facts import build_snapshots
    module = dict(ports=[], parameters={}, registers=[], instances=[], cells={}, nets={},
                  connectivity_available=False, based_on_revision='old', current_revision='old', status='fresh')
    entry = dict(name='gain', offset=4, width=8, access='R/W', reset='0',
                 address_bits=[11, 12], evidence=['$old'], src=dict(file='fixture.sv', line=10))
    design = dict(top='m', status='fresh', scope='full', based_on_revision='old', current_revision='old',
                  modules={'m': module}, fsm_analysis={'modules': {'m': {'machines': [dict(
                      state_register='state', timing=[dict(source='start', target='done', clocks='12+w',
                                                          symbolic_terms={'w': 'wait clocks'}, inferred=True)])]}}},
                  register_map={'modules': {'m': {'entries': [entry]}}, 'entries': []})
    old = build_snapshots(design)[0]
    assert old['facts']['fsm:state:start->done']['value']['clocks'] == '12+w'
    assert old['facts']['regmap:gain']['value']['offset'] == 4
    design.update(based_on_revision='new', current_revision='new')
    module.update(based_on_revision='new', current_revision='new')
    entry.update(address_bits=[90, 91], evidence=['$new'], src=dict(file='fixture.sv', line=30))
    new = build_snapshots(design)[0]
    assert not compare_facts(old, new)['changes']
    design['fsm_analysis']['modules']['m']['machines'][0]['timing'][0]['clocks'] = '13+w'
    entry['reset'] = '1'
    changed = build_snapshots(design)[0]
    assert {c['fact'] for c in compare_facts(old, changed)['changes']} == {
        'fsm:state:start->done', 'regmap:gain'}


def test_same_identity_retains_completed_optional_facts(tmp_path):
    store = FactsStore(tmp_path / 'facts')
    old = snapshot()
    old['facts']['fsm:event'] = fact('12+w')
    old['collections']['fsm'] = fact(True)
    path = store.save(old)
    less_analysis = snapshot()
    less_analysis['collections']['fsm'] = fact(None, 'unavailable', 'not requested')
    store.save(less_analysis)
    assert store.read(path)['facts']['fsm:event'] == old['facts']['fsm:event']


def test_commit_baseline_survives_same_identity_refinement(tmp_path):
    store = FactsStore(tmp_path / 'facts')
    old = snapshot() | dict(git_commit='a' * 40, matches_commit=True)
    old['facts']['path:x->y:delays'] = fact([1], 'provisional', 'budget exhausted')
    store.save(old)
    complete = snapshot() | dict(git_commit='a' * 40, matches_commit=True)
    store.save(complete)
    baseline = store.latest('top.u', commit='a' * 40)
    current = store.latest('top.u')
    result = compare_facts(baseline, current)
    assert not result['changes'] and result['refined'][0]['message'] == 'analysis refined'


def test_cli_success_contains_human_list_in_one_json(tmp_path):
    import subprocess
    import sys
    store = FactsStore(tmp_path / 'facts')
    before = store.save(snapshot())
    current = snapshot('new')
    current['facts']['path:x->y:delays'] = fact([2])
    after = store.save(current)
    run = subprocess.run([sys.executable, '-m', 'rtlviz', 'diff', 'top.u', '--snapshot', str(after),
                          '--against', str(before)], capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    result = json.loads(run.stdout)
    assert result['human'] == ['x->y register depth: {1} → {2}']


@pytest.mark.parametrize('git_available', [True, False])
def test_generation_resolves_git_head_once_even_for_page_diffs(tmp_path, monkeypatch, git_available):
    import hashlib
    from rtlviz.facts_store import publish_facts
    source = tmp_path / 'source.sv'
    content = b'module fixture; endmodule\n'
    source.write_bytes(content)
    manifest = {str(source): hashlib.sha256(content).hexdigest()}
    a, b = snapshot(), snapshot(instance_path='top.v')
    for current in (a, b):
        current['input_manifest'] = manifest
    monkeypatch.setattr('rtlviz.facts_store.build_snapshots', lambda *args: [a, b])
    calls = []
    def git(root, *args):
        calls.append(args)
        if not git_available:
            return None
        if args[0] == 'rev-parse':
            return (str(tmp_path) + '\n' + 'a' * 40 + '\n').encode()
        assert args[0] == 'show'
        return content
    monkeypatch.setattr('rtlviz.facts_store._git', git)
    design = {}
    paths = publish_facts(design, directory=tmp_path / 'facts', root=tmp_path, page_changes=True)
    assert len(paths) == 2 and design['facts_changes']
    assert [c for c in calls if c[0] == 'rev-parse'] == [('rev-parse', '--show-toplevel', 'HEAD')]


def test_optional_git_has_short_timeout(monkeypatch, tmp_path):
    import subprocess
    from rtlviz.facts_store import _git
    def timeout(command, **kwargs):
        assert 0 < kwargs['timeout'] <= 1.0
        raise subprocess.TimeoutExpired(command, kwargs['timeout'])
    monkeypatch.setattr('rtlviz.facts_store.subprocess.run', timeout)
    assert _git(tmp_path, 'rev-parse', 'HEAD') is None


@pytest.mark.parametrize('failure_stage', ['analysis', 'storage'])
def test_snapshot_failures_cannot_fail_inventory_generation(tmp_path, monkeypatch, capsys, failure_stage):
    from rtlviz.facts_store import publish_facts
    from rtlviz.facts import build_snapshots
    design = dict(top='m', status='fresh', scope='full', based_on_revision='old', current_revision='old',
        modules={'m': dict(ports=[dict(name='x', direction='input', signed=False, left=0, right=0, bits=[1])],
            registers=[], instances=[], cells={}, nets={}, connectivity_available=True,
            parameters={}, based_on_revision='old', current_revision='old', status='fresh')})
    if failure_stage == 'analysis':
        class Unavailable:
            def analyze(self, *args):
                raise ValueError('cell port directions unavailable')
        current = build_snapshots(design, Unavailable())[0]
        assert current['facts']['port:x:width']['status'] == 'complete'
        assert current['collections']['paths']['status'] == 'unavailable'
        assert 'directions unavailable' in current['collections']['paths']['reason']
    else:
        def unavailable(*args, **kwargs):
            raise OSError('read-only facts directory')
        monkeypatch.setattr('rtlviz.facts_store.FactsStore.save', unavailable)
        monkeypatch.setattr('rtlviz.facts_store._git', lambda *args: None)
        assert publish_facts(design, directory=tmp_path / 'facts') == []
        captured = capsys.readouterr()
        assert not captured.out and 'read-only facts directory' in captured.err
