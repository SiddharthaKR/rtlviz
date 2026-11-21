"""P14 acceptance with real frontends; reviewer runs these in WSL."""
from copy import deepcopy
from pathlib import Path

import pytest

from rtlviz.facts import build_snapshots, compare_facts
from rtlviz.facts_store import FactsStore
from rtlviz.frontend import elaborate
from rtlviz.loader import load_design

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).with_name('fixtures') / 'phase14'


def analyze(source, top, cache, frontend):
    result = elaborate([source], top=top, cache_dir=cache, frontend=frontend)
    return load_design(result, top=top).to_dict()


@pytest.mark.parametrize('frontend', ['verilog', 'slang'])
def test_tiny_temp_copy_new_pipeline_register_only_intended_changes(tmp_path, frontend):
    source = tmp_path / 'two_stage.sv'
    original = (ROOT / 'examples/tiny/two_stage.sv').read_text()
    source.write_text(original)
    old = build_snapshots(analyze(source, 'two_stage', tmp_path / 'cache', frontend))[0]
    changed = original.replace('  logic [W:0] a;', '  logic [W:0] a;\n  logic [W-1:0] z_pipe;')
    changed = changed.replace("begin a <= '0; b <= '0; end", "begin a <= '0; b <= '0; z_pipe <= '0; end")
    changed = changed.replace('b <= a * z;', 'z_pipe <= z;\n      b <= a * z_pipe;')
    assert changed != original
    source.write_text(changed)
    new = build_snapshots(analyze(source, 'two_stage', tmp_path / 'cache', frontend))[0]
    result = compare_facts(old, new)
    assert {c['fact'] for c in result['changes']} == {
        'path:z->b:delays', 'alignment:b', 'register:z_pipe'}
    delays = next(c for c in result['changes'] if c['fact'] == 'path:z->b:delays')
    assert delays['before'] == [1] and delays['after'] == [2]
    align = next(c for c in result['changes'] if c['fact'] == 'alignment:b')
    assert align['before'] == 'misaligned' and align['after'] == 'aligned'
    assert any('new register z_pipe' in line for line in result['human'])
    assert (ROOT / 'examples/tiny/two_stage.sv').read_text() == original


def test_instance_paths_keep_distinct_bound_clock_results(tmp_path):
    design = analyze(FIXTURES / 'instances.sv', 'instances', tmp_path / 'cache', 'verilog')
    snapshots = build_snapshots(design)
    assert {s['identity']['instance_path'] for s in snapshots} == {'instances', 'instances.u_a', 'instances.u_b'}
    a, b = [s for s in snapshots if s['module'] == 'stage']
    assert a['identity'] != b['identity']
    assert a['facts']['register:q']['value']['clock'] == 'instances.clk_a'
    assert b['facts']['register:q']['value']['clock'] == 'instances.clk_b'
    with pytest.raises(ValueError, match='instance_path'):
        compare_facts(a, b)
    store = FactsStore(tmp_path / 'facts')
    for snapshot in snapshots:
        store.save(snapshot)
    with pytest.raises(ValueError, match='ambiguous'):
        store.latest('stage')
    subtree = deepcopy(design)
    subtree.update(top='stage', scope='subtree', scope_mode='subtree', boundary_root='instances.u_a')
    selected = build_snapshots(subtree)[0]
    assert selected['identity']['instance_path'] == a['identity']['instance_path']
    assert selected['facts']['register:q']['value']['clock'] == 'clk'
    full_path = store.save(a)
    subtree_path = store.save(selected)
    assert full_path != subtree_path and store.read(full_path)['identity'] == a['identity']
    with pytest.raises(ValueError, match='scope_mode'):
        compare_facts(a, selected)


def test_generation_snapshots_v2_section_and_v1_page_stability(tmp_path):
    from rtlviz.generate import generate
    options = dict(top='pipeline', cache_dir=tmp_path / '.rtlviz/cache',
                   facts_dir=tmp_path / '.rtlviz/facts', frontend='verilog')
    source = FIXTURES / 'pipeline.sv'
    response, failure = generate([source], out_dir=tmp_path / 'v1', **options)
    assert failure is None
    first = Path(response['pages']['pipeline']).read_bytes()
    assert b'Changes since last commit' not in first
    store = FactsStore(tmp_path / '.rtlviz/facts')
    assert store.latest('pipeline')['facts']['path:x->y:delays']['value'] == [2]
    response, failure = generate([source], out_dir=tmp_path / 'v2', facts_diff=True, **options)
    assert failure is None
    page = Path(response['pages']['pipeline'])
    body = page.read_bytes()
    assert b'Changes since last commit' in body and b'boundary_root' in body
    response, failure = generate([source], out_dir=tmp_path / 'v2', facts_diff=True, **options)
    assert failure is None and page.read_bytes() == body
    response, failure = generate([source], out_dir=tmp_path / 'v1', **options)
    assert failure is None and Path(response['pages']['pipeline']).read_bytes() == first


def test_optional_real_pyrpl_snapshots(tmp_path):
    rtl = ROOT / 'examples/pyrpl_src/pyrpl/fpga/rtl'
    files = [rtl / name for name in ('red_pitaya_pid_block.v', 'red_pitaya_filter_block.v', 'red_pitaya_lpf_block.v')]
    if not all(p.is_file() for p in files):
        pytest.skip('real PyRPL RTL checkout absent')
    result = elaborate(files, top='red_pitaya_pid_block', cache_dir=tmp_path / 'cache', frontend='verilog')
    design = load_design(result, top='red_pitaya_pid_block').to_dict()
    snapshots = build_snapshots(design)
    assert snapshots and all(s['identity']['scope_mode'] == 'full' for s in snapshots)
    root = snapshots[0]
    assert 'port:dat_o:width' in root['facts']
    assert compare_facts(root, deepcopy(root))['changes'] == []


@pytest.mark.parametrize('frontend', ['verilog', 'slang'])
def test_missing_module_generation_keeps_available_inventory(tmp_path, frontend):
    import json
    import subprocess
    import sys
    facts_dir = tmp_path / 'facts'
    source = tmp_path / 'missing.sv'
    source.write_bytes((FIXTURES / 'missing.sv').read_bytes())
    run = subprocess.run([sys.executable, '-m', 'rtlviz', 'gen', str(source),
        '--top', 'top', '--frontend', frontend, '--out', str(tmp_path / 'pages'),
        '--cache-dir', str(tmp_path / 'cache'), '--facts-dir', str(facts_dir)],
        capture_output=True, text=True, cwd=tmp_path)
    assert run.returncode == 0, run.stderr
    response = json.loads(run.stdout)
    assert response['status'] == 'ok'
    store = FactsStore(facts_dir)
    root = store.latest('top')
    assert root['facts']['port:x:width']['value'] == {'left': 7, 'right': 0}
    child = store.latest('top.u')
    assert child['collections']['ports']['status'] == 'unavailable'
    assert child['collections']['ports']['reason']
    for name in ('a', 'z'):
        for field in ('width', 'direction', 'signed'):
            evidence = child['facts'][f'port:{name}:{field}']
            assert evidence['status'] == 'unavailable' and evidence['value'] is None
            assert evidence['reason']
    if frontend == 'verilog':
        assert root['collections']['paths']['status'] == 'unavailable'
        assert 'directions unavailable' in root['collections']['paths']['reason']


def test_cached_query_never_snapshots_or_calls_git(tmp_path, monkeypatch):
    from rtlviz.queries import query
    from rtlviz.analysis.register_depth import Analyzer
    options = dict(top='pipeline', out_dir=tmp_path / 'pages',
                   cache_dir=tmp_path / 'cache', frontend='verilog')
    source = FIXTURES / 'pipeline.sv'
    query([source], mode='path', source='x', target='y', **options)
    def forbidden(*args, **kwargs):
        raise AssertionError('cached query must not snapshot, call git, or re-elaborate')
    monkeypatch.setattr('rtlviz.facts_store.publish_facts', forbidden)
    monkeypatch.setattr('rtlviz.facts_store._git', forbidden)
    monkeypatch.setattr('rtlviz.generate.elaborate', forbidden)
    # Repeat the same pair: a cached repeat must not snapshot, call git or
    # re-elaborate. (A different pair may legitimately propagate.)
    response = query([source], mode='path', source='x', target='y', **options)
    assert response['status'] == 'ok' and 'x->y' in response['pairs']
    assert not (tmp_path / 'facts').exists()


@pytest.mark.parametrize('failure_stage', ['extractor', 'storage'])
def test_optional_snapshot_errors_leave_generation_successful(tmp_path, monkeypatch, capsys, failure_stage):
    from rtlviz.generate import generate
    def unavailable(*args, **kwargs):
        raise RuntimeError('optional snapshot failure')
    target = ('rtlviz.facts_store.build_snapshots' if failure_stage == 'extractor'
              else 'rtlviz.facts_store.FactsStore.save')
    monkeypatch.setattr(target, unavailable)
    response, failure = generate([FIXTURES / 'pipeline.sv'], top='pipeline', frontend='verilog',
        out_dir=tmp_path / 'pages', cache_dir=tmp_path / 'cache',
        facts_dir=tmp_path / 'facts', facts_diff=True)
    assert failure is None and response['status'] == 'ok'
    assert '## Ports' in Path(response['pages']['pipeline']).read_text()
    captured = capsys.readouterr()
    assert not captured.out and 'facts snapshot unavailable: optional snapshot failure' in captured.err
