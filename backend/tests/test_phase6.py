"""P6 tool-independent composition and presentation regressions."""
from copy import deepcopy
import json
from pathlib import Path
from time import monotonic

import networkx as nx
import pytest

from rtlviz.analysis.register_depth import Analyzer, Route, Segment, summarize
from rtlviz.loader import load_modules
from rtlviz.summary import SummaryAnalyzer, IndexedRoute, compose, refine, collapse_arrays

FIXTURE = Path(__file__).parent / 'fixtures/phase6/hub.json'


def design():
    raw = json.loads(FIXTURE.read_text())
    return dict(top='hub', modules=load_modules(raw['modules'], frontend='verilog', revision='p6'),
                based_on_revision='p6', current_revision='p6', scope='full')


def test_module_timeout_is_not_recomputed_per_caller(monkeypatch):
    calls = []

    def slow(self, key):
        calls.append(key)
        raise TimeoutError('module analysis timeout; timing unavailable')
    monkeypatch.setattr(Analyzer, '_shared', slow)
    analyzer = SummaryAnalyzer(design(), v2=True)
    for _ in range(3):
        with pytest.raises(TimeoutError, match='timing unavailable'):
            analyzer._shared('hub')
    # The first failing module (a child is checked first): one v2 attempt and
    # one structural attempt, never repeated for later callers.
    assert len(calls) == 2 and calls[0] == calls[1]


def test_condition_budget_exhaustion_publishes_provisional_structural_timing(monkeypatch):
    import rtlviz.summary as summary
    v1 = SummaryAnalyzer(design()).analyze('hub')

    def exhausted(left, right):
        raise TimeoutError('module analysis timeout; timing unavailable')
    monkeypatch.setattr(summary, 'compose', exhausted)
    analyzer = SummaryAnalyzer(design(), v2=True)
    result = analyzer.analyze('hub')
    # Children exhaust their own budget; the parent then skips its v2 pass.
    reason = result['condition_budget']['reason']
    assert reason in {'condition exploration budget exhausted', 'child condition budget exhausted'}
    assert analyzer.work_counts['structural_fallback'] >= 1
    # The hub fixture's pairs are unconditioned, so nothing is left to refine
    # and they must not be marked provisional; gated pairs (real PyRPL DSP)
    # are covered by test_real_pyrpl_pages_and_pid_route.
    for name, pair in result['pairs'].items():
        assert pair['modeled_delays'] == v1['pairs'][name]['modeled_delays'], name
        if pair['gates'] or pair['enables']:  # annotations whose refinement was skipped
            assert pair['delays_provisional'] and pair['kind_provisional'], name
            assert pair['analysis_incomplete']['reason'] == reason
        else:
            assert not pair['delays_provisional'], name
    # Nothing provisional, so output latency claims match an unbudgeted v2 run.
    monkeypatch.undo()
    full = SummaryAnalyzer(design(), v2=True).analyze('hub')
    assert {k: v.get('latency_eligible') for k, v in result['outputs'].items()} == \
        {k: v.get('latency_eligible') for k, v in full['outputs'].items()}


def test_condition_memory_budget_uses_structural_fallback(monkeypatch):
    import itertools
    import rtlviz.summary as summary
    v1 = SummaryAnalyzer(design()).analyze('hub')
    counter = itertools.count(0, 1 << 30)  # each sample: 1 GiB more resident memory
    monkeypatch.setattr(summary, 'current_rss', lambda: next(counter))
    analyzer = SummaryAnalyzer(design(), v2=True, memory_limit=1 << 29)
    analyzer.memory_sample_every = 1
    result = analyzer.analyze('hub')
    assert result['condition_budget']
    for name, pair in result['pairs'].items():
        assert pair['modeled_delays'] == v1['pairs'][name]['modeled_delays'], name
        assert pair['delays_provisional'] == bool(pair['gates'] or pair['enables']), name


def test_streamed_cache_equals_encoded_cache(tmp_path):
    from rtlviz.query_cache import decode, encode, save_cache
    analyzer = SummaryAnalyzer(design(), v2=True)
    analyzer.analyze('hub')
    path = tmp_path / 'cache.json'
    save_cache(path, analyzer.cache)
    streamed = json.loads(path.read_text(encoding='utf-8'))
    assert streamed == json.loads(json.dumps(encode(analyzer.cache)))
    restored = decode(streamed)
    key = analyzer.shared_analysis_key('hub')
    assert restored[key]['routes'] == analyzer.cache[key]['routes']


def test_composition_reuses_unique_children_and_preserves_v1():
    d = design()
    old = Analyzer(d).analyze()
    engine = SummaryAnalyzer(d)
    new = engine.analyze()
    assert new == old
    assert engine.analysis_runs['pipe'] == 1
    assert new['pairs']['u->y']['delays'] == [2]
    # Repeated endpoints do not repeat SCC or cut suffix work.
    before = dict(engine.work_counts)
    engine.analyze()
    assert dict(engine.work_counts) == before


def test_v2_hub_golden():
    import yaml
    expected = yaml.safe_load((Path(__file__).resolve().parents[2] /
                               'tests/golden/v2/p6_hub.yaml').read_text())
    analysis = SummaryAnalyzer(design(), v2=True).analyze()
    for name, facts in expected['paths'].items():
        assert {k: analysis['pairs'][name][k] for k in facts} == facts
        assert analysis['pairs'][name]['conditions_complete']


def test_indexed_composition_shifts_and_checks_literals():
    a = IndexedRoute(depth=2, indexed_terms=frozenset({('sel', '1', 0)}))
    b = IndexedRoute(depth=1, indexed_terms=frozenset({('sel', '0', 0)}))
    result = compose(a, b)
    assert result.indexed_terms == frozenset({('sel', '1', 0), ('sel', '0', 2)})
    assert refine([result])['kind'] == 'exact'
    contradiction = compose(a, IndexedRoute(indexed_terms=frozenset({('sel', '0', 0)})))
    # The second literal is at stage 2, so it still does not contradict stage 0.
    assert refine([contradiction])['kind'] == 'exact'
    bad = IndexedRoute(depth=1, indexed_terms=frozenset({('sel', '0', 0), ('sel', '1', 0)}))
    pair = refine([bad])
    assert pair['kind'] == 'none_feasible' and pair['excluded_paths']


def test_variable_timing_and_unknown_offsets_do_not_prune():
    a = IndexedRoute(depth=4, recurrent=True)
    b = IndexedRoute(depth=5, indexed_terms=frozenset({('select', '1', 0)}))
    pair = refine([compose(a, b)])
    assert pair['recurrent'] and pair['first_influence'] == 9
    assert pair['history'] == 'unbounded'
    assert pair['conditions'][0]['terms'][0]['offset'] is None


def test_cdc_and_gated_recurrence_survive_composition():
    adc = IndexedRoute(depth=1, segments=(Segment(('adc_clk', 'pos'), 1),))
    pid = IndexedRoute(depth=4,
                       segments=(Segment(('adc_clk', 'pos'), 4),),
                       gates=frozenset({'input_select'}))
    integral = IndexedRoute(depth=5, recurrent=True,
                            segments=(Segment(('adc_clk', 'pos'), 5, True),),
                            gates=frozenset({'input_select'}))
    summer = IndexedRoute(depth=5, segments=(Segment(('adc_clk', 'pos'), 5),),
                         gates=frozenset({'output_select'}))
    routes = [compose(compose(adc, branch), summer) for branch in (pid, integral)]
    pair = refine(routes)
    assert pair['kind'] == 'recurrent' and pair['first_influence'] == 10
    assert pair['gated'] and pair['history'] == 'unbounded'
    assert pair['acyclic_delays'] == [10]
    dac = IndexedRoute(depth=1, segments=(Segment(('dac_clk_1x', 'pos'), 1),))
    pair = refine([compose(route, dac) for route in routes])
    assert pair['kind'] == 'unknown' and pair['reason'] == 'CDC'
    assert pair['first_influence'] is None and not pair['combined_clock_claim']
    assert pair['segments'][0]['first_influence'] == 10
    assert pair['segments'][1]['first_influence'] == 1


def test_refinement_incomplete_is_never_an_unqualified_exact_claim():
    pair = refine([IndexedRoute(depth=2, conditions_complete=False)])
    assert pair['delays_provisional'] and pair['kind_provisional']
    assert pair['fact_groups']['conditions']['status'] == 'provisional'


def test_scc_transfers_are_prepared_once_per_graph():
    engine = SummaryAnalyzer(design())
    graph = nx.DiGraph()
    graph.add_edge(('input', 'u'), ('r', 'D'), weight=0)
    graph.add_edge(('r', 'D'), ('r', 'Q'), weight=1,
                   domain={'source': 'clk', 'edge': 'pos'})
    graph.add_edge(('r', 'Q'), ('r', 'D'), weight=0)
    graph.add_edge(('r', 'Q'), ('output', 'y'), weight=0)
    deadline = monotonic() + 5
    first = engine._propagate(graph, ('input', 'u'), deadline)
    counts = dict(engine.work_counts)
    assert engine._propagate(graph, ('input', 'u'), deadline) == first
    assert dict(engine.work_counts) == counts
    pair = summarize(first[('output', 'y')])
    assert pair['kind'] == 'recurrent' and pair['first_influence'] == 1


def test_v2_array_collapse_does_not_change_connectivity():
    from rtlviz.diagram_sections import module_blocks
    d = design()
    model, _ = module_blocks(d, 'hub')
    before = deepcopy(model.edges)
    collapse_arrays(model, d['modules']['hub'], SummaryAnalyzer(d))
    arrays = [b for b in model.blocks if b.kind == 'array']
    assert len(arrays) == 1 and '×3' in arrays[0].label
    assert len(arrays[0].elements) == 3
    assert model.edges == before


def test_feedback_scc_does_not_hide_array_instance_boundaries():
    from rtlviz.diagram_sections import module_blocks
    from rtlviz.blocks import Block
    d = design()
    model, _ = module_blocks(d, 'hub')
    members = [e for b in model.blocks for e in b.elements]
    model.blocks = [Block('feedback', 'feedback', 'recurrence', 'confirmed', members,
                          recurrences=[members])]
    model.owner = {e: 'feedback' for e in members}
    collapse_arrays(model, d['modules']['hub'], SummaryAnalyzer(d))
    array = next(b for b in model.blocks if b.kind == 'array')
    assert len(array.elements) == 3 and array.recurrences


def test_parallel_instance_nets_are_one_labelled_edge():
    from rtlviz.diagram_sections import module_blocks, ModuleView
    raw = json.loads(FIXTURE.read_text())['modules']
    raw['pipe']['ports'].update(v={'direction': 'input', 'bits': [5]}, z={'direction': 'output', 'bits': [5]})
    raw['pipe']['netnames'].update(v={'bits': [5]}, z={'bits': [5]})
    for name, c in raw['hub']['cells'].items():
        c['port_directions'].update(v='input', z='output')
        c['connections'].update(v=[7] if name == 'p1' else [3], z=[7] if name == 'p0' else [8 if name == 'p1' else 9])
    raw['hub']['ports']['debug'] = {'direction': 'output', 'bits': [8]}
    raw['hub']['netnames']['status'] = {'bits': [7]}
    d = dict(top='hub', modules=load_modules(raw, frontend='verilog', revision='p6'),
             based_on_revision='p6', current_revision='p6')
    engine = SummaryAnalyzer(d)
    model, _ = module_blocks(d, 'hub')
    view = ModuleView('hub', engine.modules['hub'], model, None, 30, {}, Path('.'), True)
    _, _, edges = view.top()
    a, b = view.block_ids[model.owner['c:p0']], view.block_ids[model.owner['c:p1']]
    bundled = [label for s, t, label, _ in edges if (s, t) == (a, b)]
    assert len(bundled) == 1 and 'middle' in bundled[0] and 'status' in bundled[0]


def test_bound_context_does_not_mutate_shared_cache():
    engine = SummaryAnalyzer(design(), v2=True)
    before = deepcopy(engine._shared('pipe')['routes'])
    context = engine.instance_context('hub.p0')
    assert context['identity']['instance_path'] == 'hub.p0'
    assert context['scope_label'].startswith('scope: hub.p0')
    assert engine._shared('pipe')['routes'] == before
    assert context['bound_summary']['pairs']['u->y']['delays'] == [1]


def test_v2_bundles_all_observed_net_names_once():
    from rtlviz.diagram_sections import ModuleView
    from types import SimpleNamespace
    view = ModuleView('hub', {}, SimpleNamespace(blocks=[]), None, 30, {}, Path('.'), True)
    label = view.edge_label([dict(net=n, width=1, signed=False) for n in ('data', 'valid', 'ready')])
    assert all(n in label for n in ('data', 'valid', 'ready'))


def test_hierarchy_index_links_every_page_and_instance(tmp_path):
    from rtlviz.render import render_design
    d = design()
    # Rendering consumes the ordinary serialized inventory shape.
    from rtlviz.graph import record
    d['modules'] = {k: record(v) for k, v in d['modules'].items()}
    d.update(frontend='verilog', requested_frontend='verilog', status='fresh',
             warnings=[], changed_files=[], config_snapshot={'large_designs': True})
    pages = render_design(d, tmp_path)
    index = (tmp_path / 'index.md').read_text()
    assert 'Instance hierarchy' in index
    assert all(Path(p).name in index for p in pages.values())
    assert len(list((tmp_path / 'instances').glob('*.json'))) == 4
    parent = Path(pages['hub']).read_text()
    assert '×3' in parent or '#215;3' in parent
    assert 'instance view' in parent


def test_edit_refresh_backend_separates_scope_and_inputs(tmp_path):
    from rtlviz.edit_refresh import edit_refresh_plan
    from types import SimpleNamespace
    edited = tmp_path / 'child.sv'
    index = SimpleNamespace(definitions={'pipe': [dict(file=str(edited), unit=str(edited),
        line=1, name='pipe', instances=[])]}, records={str(edited): {'modules': []}})
    plan = edit_refresh_plan(index, edited_file=edited, module='pipe',
        files=[tmp_path / 'top.sv', edited], top='hub', out_dir=tmp_path / 'pages')
    assert plan['fast']['files'] == [str(edited)]
    assert plan['fast']['scope'] == 'standalone'
    assert plan['full']['top'] == 'hub'
    assert plan['fast']['out_dir'] != plan['full']['out_dir']
    assert plan['debounce_ms'] == 500


def test_instance_constant_prunes_without_changing_shared_route():
    engine = SummaryAnalyzer(design(), v2=True)
    child = engine._shared('pipe')
    custom = {**child, 'routes': {('u', 'y'): [IndexedRoute(depth=1,
              indexed_terms=frozenset({('u', '1', 0)}))]}}
    instance = dict(name='tied', module='pipe', parameters={}, connections={'clk': [2], 'u': ['0'], 'y': [7]})
    from rtlviz.graph import ClockResolver
    bound = engine._bind(custom, instance, ClockResolver(engine.modules['hub']))
    pair = engine.summarize(bound['u', 'y'])
    assert pair['kind'] == 'none_feasible'
    assert pair['excluded_paths'][0]['evidence']
    assert custom['routes']['u', 'y'][0].constant_exclusions == ()


def test_binding_merges_symbolic_recurrent_clock_domains():
    from rtlviz.analysis.register_depth import Cut
    from rtlviz.graph import ClockResolver
    engine = SummaryAnalyzer(design(), v2=True)
    child = {**engine._shared('pipe'), 'clock_port_sources': {'clk': ('clk', 0), 'u': ('u', 0)},
        'routes': {('u', 'y'): [IndexedRoute(depth=2, recurrent=True,
            segments=(Segment(('clk', 'pos'), 1, True), Segment(('u', 'pos'), 1, True)),
            unordered_domains=frozenset({('clk', 'pos'), ('u', 'pos')}),
            cuts=(Cut('cdc', 'recurrent SCC', None, 'recurrence spans different timing domains'),))]}}
    inst = dict(name='same', module='pipe', connections={'clk': [2], 'u': [2], 'y': [7]})
    bound = engine._bind(child, inst, ClockResolver(engine.modules['hub']))
    pair = engine.summarize(bound['u', 'y'])
    assert pair['kind'] == 'recurrent' and pair['first_influence'] == 2
    assert not pair['unmodeled_routes']


def test_condition_budget_keeps_excluded_and_unchecked_routes_separate():
    engine = SummaryAnalyzer(design(), v2=True, condition_limit=1)
    excluded = IndexedRoute(depth=1, constant_exclusions=('u tied 0 at hub.p0 (hub.sv:9)',))
    retained = IndexedRoute(depth=1, indexed_terms=frozenset({('sel', '1', 0)}))
    pair = engine.summarize(engine._coalesce([excluded, retained]))
    assert pair['kind'] == 'exact' and pair['delays'] == [1]
    assert pair['kind_provisional'] and pair['excluded_paths']


def test_related_capture_edges_require_an_explicit_group():
    engine = SummaryAnalyzer(design(), v2=True)
    route = IndexedRoute(depth=2, segments=(Segment(('clk', 'pos'), 1), Segment(('u', 'pos'), 1)))
    assert engine.context_pair([route])['kind'] == 'unknown'
    engine.design['config_snapshot'] = {'clock_groups': {'related': ['clk:pos', 'u:pos']}}
    pair = engine.context_pair([route])
    assert pair['kind'] == 'exact' and pair['delays'] == [2]
    assert pair['assumptions'] == ['assumed (clock_groups: related)']
    engine.design['config_snapshot']['clock_groups'] = {'bad': ['absent:pos']}
    with pytest.raises(ValueError, match='unknown net'):
        engine.context_pair([route])


def test_crossbar_is_one_inferred_presentation_block():
    from rtlviz.diagram_sections import module_blocks
    from rtlviz.summary import collapse_crossbars
    raw = json.loads(FIXTURE.with_name('crossbar.json').read_text())
    d = dict(top='crossbar', modules=load_modules(raw['modules'], frontend='verilog', revision='p6'),
             based_on_revision='p6', current_revision='p6')
    model, _ = module_blocks(d, 'crossbar')
    original = deepcopy(model.edges)
    collapse_crossbars(model, SummaryAnalyzer(d).modules['crossbar'])
    bars = [b for b in model.blocks if b.name.startswith('crossbar:')]
    assert len(bars) == 1 and set(bars[0].elements) == {'c:m0', 'c:m1'}
    assert bars[0].confidence == 'inferred'
    assert model.edges == original


def test_unmodeled_routes_survive_composition_and_constant_exclusions():
    from rtlviz.analysis.register_depth import Cut
    for via in ('memory', 'blackbox', 'split'):
        route = compose(IndexedRoute(depth=2), IndexedRoute(cuts=(Cut(via, 'opaque', 0, 'unmodeled'),)))
        pair = refine([route, IndexedRoute(depth=3)])
        assert pair['kind'] == ('unavailable' if via == 'memory' else 'unknown')
        assert pair['delays'] is None and pair['first_influence'] is None
        assert pair['modeled_delays'] == [3] and pair['unmodeled_routes'][0]['entry_depth'] == 2
        pruned = refine([IndexedRoute(depth=3), replace_excluded(route)])
        assert pruned['kind'] == 'exact' and pruned['delays'] == [3]
        assert pruned['excluded_routes'][0]['evidence']


def test_combinational_suffix_after_cut_has_unknown_condition_offsets():
    from dataclasses import replace
    from rtlviz.analysis.register_depth import Cut
    engine = SummaryAnalyzer(design(), v2=True)
    prefix = IndexedRoute(depth=2, indexed_terms=frozenset({('select', '0', 0)}))
    suffix = engine._cut_tail(IndexedRoute(indexed_terms=frozenset({('select', '1', 0)})))
    route = replace(compose(prefix, suffix), cuts=(Cut('blackbox', 'opaque', 2, 'unmodeled'),))
    pair = refine([route])
    assert pair['kind'] == 'unknown'
    assert any(t['offset'] is None for t in pair['unmodeled_routes'][0]['external_terms'])
    assert not pair['excluded_paths']


def replace_excluded(route):
    from dataclasses import replace
    return replace(route, constant_exclusions=("use_ram tied 1'b0 at hub.p0 (hub.sv:9)",))


def test_cache_roundtrip_preserves_indexed_route_and_v1_separation():
    from rtlviz.query_cache import encode, decode
    route = IndexedRoute(depth=2, indexed_terms=frozenset({('sel', '1', None)}),
                         conditions_complete=False)
    assert decode(json.loads(json.dumps(encode(route)))) == route


def test_full_binding_aliases_enables_buffers_and_subtree_boundary():
    def p(direction, bit):
        return dict(direction=direction, bits=[bit])
    def c(kind, connections, outputs, parameters=None):
        return dict(type=kind, connections={k: [v] for k, v in connections.items()},
                    port_directions={k: 'output' if k in outputs else 'input' for k in connections},
                    parameters=parameters or {})
    child = dict(ports={n: p('output' if n == 'y' else 'input', b) for n, b in
                 [('clk', 2), ('u', 3), ('sel_a', 4), ('sel_b', 5), ('en', 6), ('y', 9)]},
        netnames={}, cells={
            'a': c('$mux', {'A': '0', 'B': 3, 'S': 4, 'Y': 7}, {'Y'}, {'WIDTH': '1'}),
            'b': c('$mux', {'A': 7, 'B': '0', 'S': 5, 'Y': 8}, {'Y'}, {'WIDTH': '1'}),
            'r': c('$dffe', {'CLK': 2, 'D': 8, 'EN': 6, 'Q': 9}, {'Q'},
                   {'WIDTH': '1', 'CLK_POLARITY': '1', 'EN_POLARITY': '1'})})
    parent = dict(ports={n: p('input', b) for n, b in [('clk', 2), ('u', 3), ('select', 4), ('other', 5)]},
                  netnames={}, cells={'buffer': c('$buf', {'A': '1', 'Y': 12}, {'Y'})})
    for index, (name, select, enable) in enumerate([('independent', 5, '1'), ('aliased', 4, '1'), ('inactive', 5, '0'), ('buffered', 5, 12)]):
        parent['ports'][name] = p('output', 20 + index)
        parent['cells'][name] = c('child', {'clk': 2, 'u': 3, 'sel_a': 4, 'sel_b': select,
                                           'en': enable, 'y': 20 + index}, {'y'})
    d = dict(top='top', modules=load_modules({'top': parent, 'child': child}, frontend='verilog', revision='p6'),
             based_on_revision='p6', current_revision='p6')
    engine = SummaryAnalyzer(d, v2=True)
    shared = deepcopy(engine._shared('child')['routes'])
    independent = engine.instance_context('top.independent')['bound_summary']['pairs']['u->y']
    assert independent['kind'] == 'exact' and independent['delays'] == [1] and not independent['enables']
    assert engine.instance_context('top.aliased')['bound_summary']['pairs']['u->y']['kind'] == 'none_feasible'
    assert engine.instance_context('top.inactive')['bound_summary']['pairs']['u->y']['kind'] == 'none_feasible'
    assert engine.instance_context('top.buffered')['bound_summary']['pairs']['u->y']['kind'] == 'exact'
    subtree = engine.instance_context('top.aliased', scope_mode='subtree')
    assert subtree['boundary_unconstrained']
    pair = subtree['bound_summary']['pairs']['u->y']
    assert pair['kind'] == 'conditional' and pair['enables'] == ['en']
    assert engine._shared('child')['routes'] == shared


def test_parameter_mismatch_is_not_an_array():
    from rtlviz.diagram_sections import module_blocks
    d = design()
    d['modules']['hub'].instances[2].parameters = {'W': '10'}
    model, _ = module_blocks(d, 'hub')
    collapse_arrays(model, d['modules']['hub'], SummaryAnalyzer(d))
    arrays = [b for b in model.blocks if b.kind == 'array']
    assert len(arrays) == 1 and len(arrays[0].elements) == 2


ROOT = Path(__file__).resolve().parents[2]
PYRPL = ROOT / 'examples/pyrpl_src/pyrpl/fpga/rtl'


@pytest.mark.skipif(not (PYRPL / 'red_pitaya_dsp.v').is_file(), reason='stock PyRPL absent')
def test_real_pyrpl_pages_and_pid_route(tmp_path):
    """Opt-in by source presence, as for other real-PyRPL acceptance tests."""
    import subprocess
    import sys
    from rtlviz.queries import QueryEngine
    from rtlviz.graph import module_record
    command = [sys.executable, '-m', 'rtlviz', 'gen', '--config', str(ROOT / 'examples/pyrpl.yaml'),
               '--large-designs', '--out', str(tmp_path / 'pages'), '--cache-dir', str(tmp_path / 'cache'),
               '--facts-dir', str(tmp_path / 'facts')]
    run = subprocess.run(command, capture_output=True, text=True, timeout=900)
    assert run.returncode == 0, run.stderr
    response = json.loads(run.stdout)
    assert len(response['pages']) >= 45
    d = json.loads((tmp_path / 'pages/design_ir.json').read_text())
    dsp = next(k for k, m in d['modules'].items() if m['base_name'] == 'red_pitaya_dsp')
    page = Path(response['pages'][dsp]).read_text()
    assert 'Timing unavailable:' not in page
    assert 'crossbar' in page and ('×3' in page or '#215;3' in page)
    assert 'Timing unavailable:' not in Path(response['pages'][d['top']]).read_text()
    engine = SummaryAnalyzer(d, timeout=5, v2=True)
    # The PID is tested in isolation as well: a parent feedback SCC must not
    # substitute its shortest route for this child's documented first effect.
    pid = next(k for k, m in d['modules'].items() if m['base_name'] == 'red_pitaya_pid_block')
    pair = engine.analyze(pid)['pairs']['dat_i->dat_o']
    assert pair['first_influence'] == 4 and pair['recurrent']
    assert pair['history'] == 'unbounded'
    integral_routes = [r for r in engine._shared(pid)['routes']['dat_i', 'dat_o'] if r.recurrent]
    assert min(r.depth for r in integral_routes) == 5
    # Locate the real instance name, including frontend generate spelling.
    dsp_ir = module_record(d['modules'][dsp])
    pids = sorted(i['name'] for i in dsp_ir['instances']
                  if d['modules'][i['module']]['base_name'] == 'red_pitaya_pid_block')
    dsp_design = {**d, 'top': dsp}
    query = QueryEngine(SummaryAnalyzer(dsp_design, timeout=5, v2=True),
                        [pids[0] + '.dat_o', 'sum1'])
    pairs, _, _ = query.run('path', pids[0] + '.dat_o', 'sum1')
    summer = pairs[pids[0] + '.dat_o->sum1']
    # Hand trace: output_direct -> presum1 chain -> sum1 is 5 registers. The
    # crossbar also routes the PID output into the IIR's memories, so overall
    # timing is withheld and only the modeled-route first influence is claimed.
    assert summer['kind'] == 'unavailable' and summer['first_influence'] is None
    assert any(r['via'] == 'memory' for r in summer['unmodeled_routes'])
    assert summer['modeled_first_influence'] == 5 and summer['gated']
    dsp_instance = next(i['name'] for i in d['modules'][d['top']]['instances'] if i['module'] == dsp)
    pid_input = dsp_instance + '.' + pids[0] + '.dat_i'
    pid_output = dsp_instance + '.' + pids[0] + '.dat_o'
    sum_output = dsp_instance + '.sum1'
    query = QueryEngine(SummaryAnalyzer(d, timeout=5, v2=True),
                        ['adc_dat_a_i', pid_input, pid_output, sum_output])
    a = query.endpoint('adc_dat_a_i', 'from')
    b = query.endpoint(pid_input, 'to')
    c = query.endpoint(pid_output, 'from')
    e = query.endpoint(sum_output, 'to')
    deadline = monotonic() + 5
    prefix = min(query.analyzer._propagate(query.graph, a, deadline)[b], key=lambda r: r.depth)
    suffix = min(query.analyzer._propagate(query.graph, c, deadline)[e], key=lambda r: r.depth)
    child = query.analyzer._shared(pid)['routes']['dat_i', 'dat_o']
    child = min(child, key=lambda r: r.depth)
    child = query.analyzer.bind_query_route(child, (dsp_instance, pids[0]))
    assert prefix.depth == 1 and child.depth == 4 and suffix.depth == 5
    via_pid = refine([compose(compose(prefix, child), suffix)])
    assert via_pid['first_influence'] == 10 and via_pid['recurrent'] and via_pid['gated']
    assert any('input_select' in gate for gate in via_pid['gates'])
    assert any('output_select' in gate for gate in via_pid['gates'])
    # ADC top boundary to DAC register crosses the two observed capture clocks.
    query = QueryEngine(SummaryAnalyzer(d, timeout=5, v2=True), ['adc_dat_a_i', 'dac_dat_a'])
    pairs, _, _ = query.run('path', 'adc_dat_a_i', 'dac_dat_a')
    crossing = pairs['adc_dat_a_i->dac_dat_a']
    assert crossing['kind'] == 'unknown' and 'cdc' in crossing['reasons']
    assert crossing['first_influence'] is None and not crossing['combined_clock_claim']
    assert crossing['gated'] and crossing['recurrent']
    pairs, _, _ = query.run('path', 'adc_dat_a_i', 'dac_dat_o')
    external = pairs['adc_dat_a_i->dac_dat_o']
    assert external['blackboxes'] and external['first_influence'] is None
