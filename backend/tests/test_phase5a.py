"""P5a assertions use real IR and frontend output, never RTL-inferred edges."""
import json
from pathlib import Path
import subprocess
import sys

import pytest
import yaml

from rtlviz.frontend import elaborate
from rtlviz.loader import load_design, load_modules
from rtlviz.graph import build_graph
from copy import deepcopy
from rtlviz.analysis.register_depth import Analyzer

ROOT = Path(__file__).resolve().parents[2]
GOLDEN = ROOT / 'tests/golden'


def golden_files():
    # Decision 20 / section 10: deliberately nonrecursive; v2 is never input.
    return sorted(GOLDEN.glob('*.yaml'))


def test_v1_discovery():
    assert golden_files()
    assert all(p.parent == GOLDEN and 'v2' not in p.parts for p in golden_files())


def captured_design(name):
    path = Path(__file__).parent / 'fixtures/phase5a' / (name + '.netlist.json')
    raw = json.loads(path.read_text())['modules']
    return dict(top=name, modules=load_modules(raw, frontend='slang', revision='capture'),
                current_revision='capture', based_on_revision='capture')


def test_captured_slang_absorbed_mux_gates():
    analysis = Analyzer(captured_design('gated_two_stage')).analyze()
    pair = analysis['pairs']['u->y']
    assert pair['delays'] == [2] and pair['kind'] == 'exact'
    assert pair['gates'] == ['select'] and pair['gated']
    assert pair['condition_timing_label'] == 'condition timing not analyzed'
    assert 'select' not in analysis['symbolic_reset_ports']


@pytest.mark.parametrize('representation', ['no_witness', 'single_polarity', 'async'])
def test_absorbed_gate_recovery_does_not_guess_resets(representation):
    design = captured_design('gated_two_stage')
    module = design['modules']['gated_two_stage']
    if representation == 'no_witness':
        del module.cells['$1']
        del module.cells['$2']
    elif representation == 'single_polarity':
        for reg in module.registers:
            reg.reset_active = 1
            module.cells[reg.id]['parameters']['SRST_POLARITY'] = '1'
    else:
        reg = module.registers[0]
        cell = module.cells[reg.id]
        reg.reset_kind = 'async'
        cell['type'] = '$adff'
        cell['connections']['ARST'] = cell['connections'].pop('SRST')
    analysis = Analyzer(design).analyze()
    assert analysis['pairs']['u->y']['gates'] == []
    assert analysis['symbolic_reset_ports'] == ['select']
    assert 'select->y' not in analysis['pairs']


def test_captured_slang_copies_share_proven_body():
    design = captured_design('two_clock_bindings')
    analyzer = Analyzer(design)
    analysis = analyzer.analyze()
    copies = [k for k, m in analyzer.modules.items() if m['base_name'] == 'clock_pair']
    assert len(copies) == 2
    assert sum(analyzer.analysis_runs[k] for k in copies) == 1
    assert analyzer.shared_analysis_key(copies[0]) == analyzer.shared_analysis_key(copies[1])
    assert analysis['pairs']['u->y_a']['delays'] == [2]
    assert analysis['pairs']['u->y_b']['reason'] == 'CDC'
    assert analyzer.analyze(copies[1])['module'] == copies[1]
    assert sum(analyzer.analysis_runs[k] for k in copies) == 1


@pytest.mark.parametrize('difference', ['body', 'parameters', 'invocation', 'connection', 'child_body'])
def test_specialized_copy_sharing_requires_identity(difference):
    design = captured_design('two_clock_bindings')
    copies = sorted(k for k in design['modules'] if k != design['top'])
    second = design['modules'][copies[1]]
    if difference == 'body':
        second.cells['$driver$y']['parameters']['CLK_POLARITY'] = '0'
    elif difference == 'parameters':
        second.parameters = {'W': '2'}
    elif difference == 'invocation':
        design['modules'][design['top']].instances[1].parameters = {'W': '2'}
    elif difference == 'connection':
        second.cells['$driver$y']['connections']['D'] = [3]
    else:
        # Equal parent pin shapes must not hide differing descendant bodies.
        leaf1, leaf2 = deepcopy(design['modules'][copies[0]]), deepcopy(second)
        leaf1.name, leaf2.name = 'leaf$top.a', 'leaf$top.b'
        leaf1.base_name = leaf2.base_name = 'leaf'
        leaf2.cells['$driver$y']['parameters']['CLK_POLARITY'] = '0'
        design['modules'][leaf1.name], design['modules'][leaf2.name] = leaf1, leaf2
        for key, leaf in zip(copies, (leaf1, leaf2)):
            parent = design['modules'][key]
            from rtlviz.ir import Instance
            parent.registers = []
            parent.cells = {'nested': dict(type=leaf.name, parameters={},
                connections={'clk1': [4], 'clk2': [5], 'u': [3], 'y': [2]},
                directions={'clk1': 'input', 'clk2': 'input', 'u': 'input', 'y': 'output'}, src=None)}
            parent.instances = [Instance('nested', leaf.name, {}, parent.cells['nested']['connections'], None, False, None)]
    analyzer = Analyzer(design)
    analyzer.analyze()
    assert analyzer.shared_analysis_key(copies[0]) != analyzer.shared_analysis_key(copies[1])
    assert sum(analyzer.analysis_runs[k] for k in copies) == 2


def test_verilog_paramod_identity_uses_hdlname_and_body():
    raw = json.loads((Path(__file__).parent / 'fixtures/phase5a/two_clock_bindings.netlist.json').read_text())['modules']
    original = sorted(k for k in raw if k != 'two_clock_bindings')
    names = ['$paramod$aaa\\clock_pair', '$paramod$bbb\\clock_pair']
    rewritten = {}
    for old, new in zip(original, names):
        rewritten[new] = raw.pop(old)
        rewritten[new]['attributes']['hdlname'] = 'clock_pair'
        rewritten[new]['parameter_default_values'] = {'W': '1'}
    for old, new in zip(original, names):
        for instance in raw['two_clock_bindings']['cells'].values():
            if instance['type'] == old:
                instance['type'] = new
    raw.update(rewritten)
    modules = load_modules(raw, frontend='verilog', revision='paramod')
    analyzer = Analyzer(dict(top='two_clock_bindings', modules=modules, based_on_revision='paramod'))
    analyzer.analyze()
    assert all(analyzer.modules[n]['base_name'] == 'clock_pair' for n in names)
    assert analyzer.shared_analysis_key(names[0]) == analyzer.shared_analysis_key(names[1])
    assert sum(analyzer.analysis_runs[n] for n in names) == 1


def assert_subset(actual, expected):
    if isinstance(expected, dict):
        for key, value in expected.items():
            assert key in actual, (key, actual)
            assert_subset(actual[key], value)
    elif isinstance(expected, list):
        assert len(actual) == len(expected), (actual, expected)
        for a, e in zip(actual, expected):
            assert_subset(a, e)
    else:
        assert actual == expected


@pytest.mark.parametrize('path', golden_files(), ids=lambda p: p.stem)
def test_v1_timing_golden(path, tmp_path):
    spec = yaml.safe_load(path.read_text())
    if not spec.get('paths') and module_not_timing(spec):
        pytest.skip('fixture assertions owned by another phase (inventory/FSM)')
    module = spec['module']
    result = elaborate([ROOT / 'examples/tiny' / (spec.get('source', module + '.sv'))],
                       top=module, cache_dir=tmp_path / 'cache')
    analysis = Analyzer(load_design(result, top=module)).analyze(module)
    json.dumps(analysis)
    for expected in spec.get('paths', []):
        key = expected['from'] + '->' + expected['to']
        assert key in analysis['pairs'], key
        assert_subset(analysis['pairs'][key], {k: v for k, v in expected.items()
                                            if k not in {'from', 'to'}})
    for output, expected in spec.get('outputs', {}).items():
        # Expression rendering is P5b; alignment and reason are P5a.
        assert_subset(analysis['outputs'][output], {k: v for k, v in expected.items()
                                                  if k in {'alignment', 'reason', 'marker'}})
    for name, expected in spec.get('memories', {}).items():
        memory = next(m for m in analysis['memories'] if m['id'] == name)
        assert_subset(memory, {k: v for k, v in expected.items() if k != 'required_port_facts'})
        for port in memory['ports']:
            assert set(expected.get('required_port_facts', [])) <= port.keys()
    if 'local_constant' in spec:
        assert_subset(analysis['pairs']['u->y'], spec['local_constant']['full_and_standalone'])
    if 'shared' in spec:
        shared = spec['shared']
        analyzer = Analyzer(load_design(result, top=module))
        full = analyzer.analyze(module)
        copies = [m for m in analyzer.modules if analyzer.modules[m]['base_name'] == shared['module']]
        assert copies
        child = full['instances']['inst_a']['shared_analysis_module']
        assert child in copies
        symbolic = analyzer.analyze(child)['pairs']['u->y']
        assert symbolic['structural_delays'] == shared['structural_delays']
        assert analyzer.analysis_runs[child] == shared['analysis_runs']
        assert sum(analyzer.analysis_runs[m] for m in copies) == shared['analysis_runs']
        assert len({analyzer.shared_analysis_key(m) for m in copies}) == 1
        assert [dict(source=s['domain']['source'], edge=s['domain']['edge'], delays=s['delays'])
                for s in symbolic['segments']] == shared['symbolic_segments']
        for path, expected in spec['instances'].items():
            pair = full['instances'][path.split('.')[-1]]['pairs']['u->y']
            assert pair['kind'] == expected['kind']
            if 'delays' in expected:
                assert pair['delays'] == expected['delays']
            if 'segment_delays' in expected:
                assert [s['delays'] for s in pair['segments']] == expected['segment_delays']
            if 'merged_segment_count' in expected:
                assert len(pair['segments']) == expected['merged_segment_count']
            assert_subset(pair['domains'], expected['domains'])
            for check in ('reason', 'combined_clock_claim', 'clock_claim'):
                if check in expected:
                    assert pair[check] == expected[check]
        assert_subset(full['module_view'], spec['module_view'])


def module_not_timing(spec):
    return not any(k in spec for k in ('memories', 'local_constant', 'shared'))


def synthetic(spec):
    return {'top': 'top', 'modules': {k: v.__dict__ for k, v in
            load_modules({'top': spec}, frontend='verilog', revision='r').items()},
            'current_revision': 'r', 'based_on_revision': 'r', 'status': 'fresh'}


def cell(kind, connections, directions, **params):
    return dict(type=kind, connections=connections, port_directions=directions,
                parameters=params)


def pipeline(edge='1'):
    return dict(ports={'clk': dict(direction='input', bits=[2]),
                       'u': dict(direction='input', bits=[3]),
                       'y': dict(direction='output', bits=[5])},
                cells={'a': cell('$dff', {'CLK': [2], 'D': [3], 'Q': [4]},
                                 {'CLK': 'input', 'D': 'input', 'Q': 'output'}, CLK_POLARITY='1'),
                       'b': cell('$dff', {'CLK': [2], 'D': [4], 'Q': [5]},
                                 {'CLK': 'input', 'D': 'input', 'Q': 'output'}, CLK_POLARITY=edge)})


def test_edge_aware_and_dp():
    assert Analyzer(synthetic(pipeline())).analyze('top')['pairs']['u->y']['delays'] == [2]
    pair = Analyzer(synthetic(pipeline('0'))).analyze('top')['pairs']['u->y']
    assert pair['kind'] == 'unknown' and pair['reason'] == 'CDC'
    assert pair['structural_delays'] == [2] and pair['modeled_delays'] == []
    assert [s['delays'] for s in pair['segments']] == [[1], [1]]


def test_combinational_loop_rejected():
    spec = pipeline()
    spec['cells'] = {'loop': cell('$not', {'A': [4], 'Y': [4]}, {'A': 'input', 'Y': 'output'})}
    with pytest.raises(ValueError, match='combinational loop'):
        Analyzer(synthetic(spec)).analyze('top')


def test_wire_edges_retain_actual_bits():
    design = synthetic(pipeline())
    graph = build_graph(design['modules']['top'])
    evidence = {tuple(data['bits']) for _, _, data in graph.graph.edges(data=True) if 'bits' in data}
    assert evidence == {(3,), (4,), (5,)}
    assert all(data['width'] == len(data['bits']) for _, _, data in graph.graph.edges(data=True)
               if 'bits' in data)


def test_timeout_is_failure_not_partial_exact():
    with pytest.raises(TimeoutError):
        Analyzer(synthetic(pipeline()), timeout=0).analyze('top')


@pytest.mark.parametrize('frontend', ['slang', 'verilog'])
def test_shared_clock_binding(tmp_path, frontend):
    result = elaborate([ROOT / 'examples/tiny/two_clock_bindings.sv'],
                       top='two_clock_bindings', cache_dir=tmp_path / 'cache', frontend=frontend)
    analyzer = Analyzer(load_design(result, top='two_clock_bindings'))
    analysis = analyzer.analyze('two_clock_bindings')
    assert analysis['pairs']['u->y_a']['delays'] == [2]
    assert analysis['pairs']['u->y_b']['reason'] == 'CDC'
    children = analysis['instances']
    assert children['inst_a']['pairs']['u->y']['delays'] == [2]
    assert children['inst_b']['pairs']['u->y']['delays'] is None
    assert children['inst_a']['label'] == 'parent context not applied'
    assert analyzer.analysis_runs[children['inst_a']['module']] == 1
    before = dict(analyzer.analysis_runs)
    analyzer.analyze('two_clock_bindings')
    assert analyzer.analysis_runs == before
    child = children['inst_a']['module']
    parent = analyzer.modules['two_clock_bindings']
    clocks = {p['name']: p['bits'] for p in parent['ports']}
    one = analyzer.bind_instance_clocks(child, parent='two_clock_bindings', instance_name='again',
        connections={'clk1': clocks['clk_a'], 'clk2': clocks['clk_b']})
    two = analyzer.bind_instance_clocks(child, parent='two_clock_bindings', instance_name='again',
        connections={'clk1': clocks['clk_a'], 'clk2': clocks['clk_a']})
    assert one['pairs']['u->y']['reason'] == 'CDC'
    assert two['pairs']['u->y']['delays'] == [2]
    assert analyzer.analysis_runs == before


def test_multidepth_and_no_alias_pruning():
    spec = pipeline()
    spec['ports']['sel'] = dict(direction='input', bits=[6])
    spec['cells']['m'] = cell('$mux', {'A': [3], 'B': [4], 'S': [6], 'Y': [7]},
                             {'A': 'input', 'B': 'input', 'S': 'input', 'Y': 'output'})
    spec['cells']['b']['connections']['D'] = [7]
    pair = Analyzer(synthetic(spec)).analyze()['pairs']['u->y']
    assert pair['delays'] == [1, 2] and pair['kind'] == 'multi'
    assert pair['gates'] == ['sel']


def test_v1_does_not_prune_opposite_unindexed_literals():
    # PLAN 8.3 / D5: even same-stage aliases are not a v1 contradiction proof.
    spec = pipeline()
    spec['ports']['sel'] = dict(direction='input', bits=[6])
    directions = {'A': 'input', 'B': 'input', 'S': 'input', 'Y': 'output'}
    spec['cells']['m1'] = cell('$mux', {'A': ['0'], 'B': [3], 'S': [6], 'Y': [7]}, directions)
    spec['cells']['m2'] = cell('$mux', {'A': [7], 'B': ['0'], 'S': [6], 'Y': [8]}, directions)
    spec['cells']['a']['connections']['D'] = [8]
    pair = Analyzer(synthetic(spec)).analyze()['pairs']['u->y']
    assert pair['delays'] == [2] and pair['kind'] == 'exact'
    assert pair['gates'] == ['sel']


def test_unmodeled_cut_preserves_alternative_prefix_depths():
    # PLAN 8.3 D18: no single arbitrarily chosen prefix to an opaque cut.
    spec = pipeline()
    spec['cells']['mix'] = cell('$or', {'A': [3], 'B': [4], 'Y': [7]},
                               {'A': 'input', 'B': 'input', 'Y': 'output'})
    spec['cells']['opaque'] = cell('vendor', {'A': [7], 'Y': [8]}, {'A': 'input', 'Y': 'output'})
    spec['cells']['b']['connections']['D'] = [8]
    pair = Analyzer(synthetic(spec)).analyze()['pairs']['u->y']
    assert pair['kind'] == 'unknown' and pair['modeled_delays'] == []
    assert {r['entry_depth'] for r in pair['unmodeled_routes']} == {0, 1}
    assert pair['first_influence'] is None


def test_inverted_clock_equivalent_edges():
    spec = pipeline('0')
    spec['cells']['inv'] = cell('$not', {'A': [2], 'Y': [6]}, {'A': 'input', 'Y': 'output'})
    spec['cells']['b']['connections']['CLK'] = [6]
    pair = Analyzer(synthetic(spec)).analyze()['pairs']['u->y']
    assert pair['kind'] == 'exact' and pair['delays'] == [2]


def test_local_constant_prunes_retained_memory_route():
    # PLAN 8.3 D19 and 13.5 ram_bypass_local retained-route fixture.
    spec = dict(ports={'clk': dict(direction='input', bits=[2]),
                      'u': dict(direction='input', bits=[3]),
                      'y': dict(direction='output', bits=[8])},
                netnames={'USE_RAM': dict(bits=['0'], attributes={'src': 'ram_bypass_local.sv:12.1-12.9'})},
                cells={
                    'ff': cell('$dff', {'D': [3], 'Q': [4], 'CLK': [2]},
                               {'D': 'input', 'Q': 'output', 'CLK': 'input'}, CLK_POLARITY='1'),
                    'rd': cell('$memrd_v2', {'ADDR': [9], 'DATA': [7], 'CLK': ['0'], 'EN': ['1']},
                               {'ADDR': 'input', 'DATA': 'output'}, MEMID='ram', WIDTH='1', ABITS='1', CLK_ENABLE='0'),
                    'wr': cell('$memwr_v2', {'ADDR': [9], 'DATA': [3], 'EN': ['1'], 'CLK': [2]},
                               {'ADDR': 'input', 'DATA': 'input', 'EN': 'input'}, MEMID='ram', WIDTH='1', ABITS='1', CLK_ENABLE='1', CLK_POLARITY='1'),
                    'mux': cell('$mux', {'A': [4], 'B': [7], 'S': ['0'], 'Y': [8]},
                                {'A': 'input', 'B': 'input', 'S': 'input', 'Y': 'output'})})
    pair = Analyzer(synthetic(spec)).analyze()['pairs']['u->y']
    assert pair['kind'] == 'exact' and pair['delays'] == [1]
    assert pair['unmodeled_routes'] == []
    expected = yaml.safe_load((GOLDEN / 'ram_bypass_local.yaml').read_text())['local_constant']['retained_route_fixture']['excluded_routes'][0]
    exclusion = pair['excluded_routes'][0]
    assert_subset(exclusion, {k: v for k, v in expected.items() if k != 'evidence_contains'})
    assert all(t in ' '.join(exclusion['evidence']) for t in expected['evidence_contains'])


@pytest.mark.parametrize('collected', [False, True])
def test_memory_read_port_weight_counted_once(collected):
    spec = pipeline()
    spec['cells'].pop('a')
    if collected:
        spec['cells']['mem'] = cell('$mem_v2',
            {'RD_ADDR': [3], 'RD_DATA': [4], 'RD_CLK': [2], 'RD_EN': ['1'],
             'WR_ADDR': [3], 'WR_DATA': [3], 'WR_EN': ['1'], 'WR_CLK': [2]}, {},
            WIDTH='1', SIZE='10', ABITS='1', RD_PORTS='1', WR_PORTS='1',
            RD_CLK_ENABLE='1', RD_CLK_POLARITY='1', WR_CLK_ENABLE='1', WR_CLK_POLARITY='1')
    else:
        spec['cells']['rd'] = cell('$memrd_v2',
            {'ADDR': [3], 'DATA': [4], 'CLK': [2], 'EN': ['1']}, {},
            MEMID='mem', WIDTH='1', ABITS='1', CLK_ENABLE='1', CLK_POLARITY='1')
    pair = Analyzer(synthetic(spec)).analyze()['pairs']['u->y']
    assert pair['modeled_delays'] == [2]
    if collected:
        assert pair['kind'] == 'unavailable'
        graph = build_graph(synthetic(spec)['modules']['top'])
        assert any(c['via'] == 'memory' for _, _, c in graph.cuts)
        assert all(not graph.graph.has_edge(a, b) for a, b, c in graph.cuts if c['via'] == 'memory')
    else:
        assert pair['kind'] == 'exact'


def test_reset_is_never_a_data_path():
    spec = pipeline()
    spec['ports']['rst'] = dict(direction='input', bits=[9])
    spec['cells']['a']['type'] = '$sdff'
    spec['cells']['a']['connections']['SRST'] = [9]
    spec['cells']['a']['parameters'].update(SRST_POLARITY='1', SRST_VALUE='0')
    analysis = Analyzer(synthetic(spec)).analyze()
    assert 'rst->y' not in analysis['pairs']
    assert analysis['symbolic_reset_ports'] == ['rst']


def test_hold_mux_is_an_enable_not_recurrence():
    spec = pipeline()
    spec['ports']['en'] = dict(direction='input', bits=[6])
    spec['cells']['hold'] = cell('$mux', {'A': [4], 'B': [3], 'S': [6], 'Y': [7]},
                                {'A': 'input', 'B': 'input', 'S': 'input', 'Y': 'output'})
    spec['cells']['a']['connections']['D'] = [7]
    pair = Analyzer(synthetic(spec)).analyze()['pairs']['u->y']
    assert pair['kind'] == 'conditional'
    assert pair['delays'] == [2] and pair['enables'] == ['en']
    assert not pair['recurrent'] and not pair['gated']


def test_cli_one_object_and_failure(tmp_path):
    command = [sys.executable, '-m', 'rtlviz', 'analyze',
               str(ROOT / 'examples/tiny/two_stage.sv'), '--top', 'two_stage',
               '--cache-dir', str(tmp_path / 'cache')]
    ok = subprocess.run(command, capture_output=True, text=True)
    assert ok.returncode == 0, ok.stderr
    payload = json.loads(ok.stdout)
    assert payload['analysis']['pairs']['x->b']['delays'] == [2]
    failed = subprocess.run(command + ['--analysis-timeout', '0'], capture_output=True, text=True)
    assert failed.returncode != 0
    assert json.loads(failed.stdout)['stage'] == 'analysis'
    assert failed.stderr


def test_many_reconvergent_routes_do_not_enumerate_conditions():
    # PLAN 8.3 D9: 2**20 combinational alternatives reduce to one depth set.
    spec = dict(ports={'u': dict(direction='input', bits=[2]),
                       'sel': dict(direction='input', bits=[3]),
                       'y': dict(direction='output', bits=[82])}, cells={})
    previous = 2
    for i in range(20):
        base = 4 + i * 4
        for suffix, out in [('a', base), ('b', base + 1)]:
            spec['cells'][f'{i}{suffix}'] = cell('$not', {'A': [previous], 'Y': [out]},
                                               {'A': 'input', 'Y': 'output'})
        result = base + 2
        spec['cells'][f'{i}mux'] = cell('$mux', {'A': [base], 'B': [base + 1], 'S': [3], 'Y': [result]},
                                       {'A': 'input', 'B': 'input', 'S': 'input', 'Y': 'output'})
        previous = result
    assert previous == 82
    analysis = Analyzer(synthetic(spec)).analyze()
    assert analysis['pairs']['u->y']['delays'] == [0]
    assert analysis['pairs']['u->y']['gates'] == ['sel']


def test_no_global_clock_claim_across_memory_storage():
    spec = pipeline()
    spec['ports']['other'] = dict(direction='input', bits=[10])
    spec['cells']['rd'] = cell('$memrd_v2', {'ADDR': [11], 'DATA': [12], 'CLK': ['0'], 'EN': ['1']}, {},
                               MEMID='mem', WIDTH='1', ABITS='1', CLK_ENABLE='0')
    spec['cells']['wr'] = cell('$memwr_v2', {'ADDR': [11], 'DATA': [4], 'CLK': [2], 'EN': ['1']}, {},
                               MEMID='mem', WIDTH='1', ABITS='1', CLK_ENABLE='1', CLK_POLARITY='1')
    spec['cells']['b']['connections'].update(D=[12], CLK=[10])
    pair = Analyzer(synthetic(spec)).analyze()['pairs']['u->y']
    assert pair['kind'] == 'unavailable'
    assert pair['reasons'] == ['memory']
    assert pair['first_influence'] is None and pair['modeled_delays'] == []


def test_memory_blackbox_and_bypass_keep_all_reasons():
    # Existing synthetic memory shape plus a parallel opaque route.
    spec = pipeline()
    spec['cells']['opaque'] = cell('vendor', {'A': [3], 'Y': [8]}, {'A': 'input', 'Y': 'output'})
    spec['cells']['rd'] = cell('$memrd_v2', {'ADDR': [11], 'DATA': [13], 'CLK': ['0'], 'EN': ['1']}, {},
                               MEMID='mem', WIDTH='1', ABITS='1', CLK_ENABLE='0')
    spec['cells']['wr'] = cell('$memwr_v2', {'ADDR': [11], 'DATA': [3], 'CLK': [2], 'EN': ['1']}, {},
                               MEMID='mem', WIDTH='1', ABITS='1', CLK_ENABLE='1', CLK_POLARITY='1')
    spec['cells']['cuts'] = cell('$or', {'A': [13], 'B': [8], 'Y': [14]},
                                {'A': 'input', 'B': 'input', 'Y': 'output'})
    spec['cells']['mix'] = cell('$or', {'A': [4], 'B': [14], 'Y': [9]},
                               {'A': 'input', 'B': 'input', 'Y': 'output'})
    spec['cells']['b']['connections']['D'] = [9]
    pair = Analyzer(synthetic(spec)).analyze()['pairs']['u->y']
    assert pair['kind'] == 'unavailable' and pair['reasons'] == ['blackbox', 'memory']
    assert pair['modeled_delays'] == [2] and pair['delays'] is None
    assert pair['unmodeled_routes'][0]['entry_depth'] == 0


@pytest.mark.parametrize('frontend', ['slang', 'verilog'])
def test_gate_terms_are_named_and_exclude_reset(tmp_path, frontend):
    """D3 v1 gate terms: named RTL signals only; reset sources excluded (reset deasserted)."""
    rtl = tmp_path / 'gate_names.sv'
    rtl.write_text(
        'module gate_names(input logic clk, rstn, input logic [1:0] mode,\n'
        '                  input logic [7:0] a, b, output logic [7:0] y);\n'
        '  always_ff @(posedge clk)\n'
        '    if (rstn == 1\'b0) y <= 0;\n'
        '    else if (mode == 2\'d3) y <= a;\n'
        '    else y <= b;\n'
        'endmodule\n')
    result = elaborate([rtl], top='gate_names', cache_dir=tmp_path / 'cache', frontend=frontend)
    analysis = Analyzer(load_design(result, top='gate_names')).analyze('gate_names')
    for key in ('a->y', 'b->y'):
        gates = analysis['pairs'][key]['gates']
        assert 'mode' in gates, (key, gates)
        assert 'rstn' not in gates, (key, gates)
        assert not any(g.startswith('$') for g in gates), (key, gates)
