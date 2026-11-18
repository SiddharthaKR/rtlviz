"""Parser checks run without Yosys; integration checks require the WSL suite."""

import json
from pathlib import Path
import subprocess
import sys

import pytest
import yaml

from rtlviz.fsm import parse_fsm_info, parse_kiss2, render_fsm, analyze_fsm
from rtlviz.frontend import FrontendError, elaborate
from rtlviz.fsm import _enrich
from rtlviz.fsm_netlist import ControlNetlist

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).with_name('fixtures')
CAPTURES = ROOT / 'docs/verification/phase13'


@pytest.mark.parametrize('frontend', ['verilog', 'slang'])
def test_real_frontend_capture_control_cones(frontend):
    """Regression evidence supplied by the WSL reviewer, no Yosys needed."""
    paths = [p for p in (CAPTURES / f'raw-{frontend}').glob('*.json')
             if not p.name.endswith(('.metadata.json', '.index.json'))]
    assert len(paths) == 1
    raw = json.loads(paths[0].read_text())['modules']['fsm_counter']
    netlist = ControlNetlist(raw)
    for state, expected in ((0, {'start'}), (1, set()), (2, {'cnt'}), (3, {'ready'})):
        env = {'state': state, 'rst': 0}
        enable = netlist.registers['state']['connections']['EN']
        dependencies = netlist.dependencies(enable, env=env)
        assert dependencies == expected
        if state == 1:
            assert netlist.value(enable, env) == 1
            assert netlist.next_value('cnt', env) == 9
    assert netlist.next_value('cnt', {'state': 2, 'rst': 0, 'cnt': 9}) == 8


@pytest.mark.parametrize('frontend', ['verilog', 'slang'])
def test_real_captured_transition_table_dwell(frontend):
    from rtlviz.fsm_source import enum_labels
    path = next(p for p in (CAPTURES / f'raw-{frontend}').glob('*.json')
                if not p.name.endswith(('.metadata.json', '.index.json')))
    raw = json.loads(path.read_text())['modules']['fsm_counter']
    netlist = ControlNetlist(raw)
    # Real transition cubes in the reviewer's extracted FSM JSON. These bits
    # are bound explicitly by function to THIS original netlist's namespace.
    machine = json.loads((CAPTURES / f'fsm-{frontend}.json').read_text())['modules']['fsm_counter']['machines'][0]
    machine['states'] = {key: {'encoding': facts['encoding']} for key, facts in machine['states'].items()}
    zero = next(c['connections']['Y'][0] for c in raw['cells'].values()
                if c['type'] == '$logic_not' and c['connections']['A'] == raw['netnames']['cnt']['bits'])
    controls = [3, 4, 5, netlist.registers['state']['connections']['EN'][0], zero]
    enums = enum_labels([ROOT / 'examples/tiny/fsm_counter.sv'], top='fsm_counter')
    machine = _enrich(machine, {'connections': {'CTRL_IN': controls, 'CLK': [2]}}, raw,
                      enum_records=enums)
    assert machine['states']['IDLE']['on'] == 'start'
    assert machine['states']['WAIT_RDY']['on'] == 'ready'
    assert machine['states']['LOAD']['dwell'] == 1
    assert machine['states']['CALC']['dwell'] == 10
    assert machine['states']['CALC']['inferred']
    assert machine['timing'][0]['clocks'] == '12 + w'
    assert all('{' not in text for text in machine['inputs'].values())
    assert {(edge['source'], edge['target'], edge['condition'])
            for edge in machine['display_transitions']} == {
        ('IDLE', 'IDLE', '!start'), ('IDLE', 'LOAD', 'start'),
        ('LOAD', 'CALC', 'always'), ('CALC', 'CALC', 'cnt != 0'),
        ('CALC', 'WAIT_RDY', 'cnt == 0'), ('WAIT_RDY', 'IDLE', 'ready'),
        ('WAIT_RDY', 'WAIT_RDY', '!ready')}
    assert len(machine['display_transitions']) == 7
    assert len(machine['transitions']) == 15  # Keep exact extraction evidence.
    page = render_fsm({'machines': [machine]})
    assert '1 clock' in page and '1 clocks' not in page
    assert '10 clocks*' in page and 'rst returns to IDLE' in page
    assert page.count('[*] -->') == 1
    assert 'concat(' not in page and 'rst=1' not in page
    assert page.count(' --> ') == 8


def test_display_merges_parallel_edges_and_bounds_unmodeled_labels():
    from rtlviz.fsm_conditions import display_transitions
    raw = counter_worker()
    raw['cells']['opaque'] = dict(type='$unsupported', parameters={},
        connections={'A': [4], 'Y': [99]}, port_directions={'A': 'input', 'Y': 'output'})
    machine = dict(states={'0': {'encoding': '00'}}, transitions=[
        dict(source='0', target='0', pattern='-0'),
        dict(source='0', target='0', pattern='-1')])
    edges = display_transitions(machine, [4, 99], ControlNetlist(raw), 'state', {'rst': 0})
    assert edges == [dict(source='0', target='0', condition='always')]
    machine['transitions'] = [dict(source='0', target='0', pattern='1-')]
    edges = display_transitions(machine, [4, 99], ControlNetlist(raw), 'state', {'rst': 0})
    assert edges[0]['condition'] == 'derived logic (ctrl1)'


@pytest.mark.parametrize('frontend', ['verilog', 'slang'])
def test_reviewer_real_fsm_info_capture(frontend):
    path = CAPTURES / f'fsm_info-{frontend}.txt'
    if not path.exists():
        pytest.skip('reviewer will supply raw fsm_info capture after persistence is enabled')
    machines = parse_fsm_info(path.read_text())
    assert len(machines) == 1 and len(machines[0]['states']) == 4
    assert len(machines[0]['transitions']) == 15


def test_snapshot_bits_are_remapped_by_wire_identity():
    from rtlviz.fsm import remap_fsm_controls
    before = {'netnames': {'start': {'bits': [4]}, 'zero': {'bits': [14]}}}
    after = {'netnames': {'start': {'bits': [4]}, 'zero': {'bits': [99]}}}
    cell = {'connections': {'CTRL_IN': [4, 99], 'CLK': [4]}, 'parameters': {}}
    assert remap_fsm_controls(cell, before, after)['connections']['CTRL_IN'] == [4, 14]
    after['netnames'].pop('zero')
    with pytest.raises(ValueError, match='identity'):
        remap_fsm_controls(cell, before, after)


def test_control_expression_never_exposes_raw_bit_lists():
    raw = counter_worker()
    netlist = ControlNetlist(raw)
    assert netlist.describe([20, 21, 22, 23] + ['0'] * 28) == 'zext(cnt, 32)'
    assert netlist.describe([999]) == 'derived logic (source unavailable)'
    assert netlist.describe([30]) == '(cnt == 0)'


def test_real_source_enum_fallback_and_default():
    from rtlviz.fsm_source import enum_labels, case_defaults
    files = [ROOT / 'examples/tiny/fsm_counter.sv']
    record = enum_labels(files, top='fsm_counter')
    assert record['state']['labels'] == {0: 'IDLE', 1: 'LOAD', 2: 'CALC', 3: 'WAIT_RDY'}
    assert record['state']['provenance'] == 'pyslang elaboration: enum type of state'
    assert ('fsm_counter', 'state', True) in case_defaults(files)


def test_info_parser_encodings_reset_and_conditions():
    machines = parse_fsm_info((FIXTURES / 'fsm_info.txt').read_text())
    assert len(machines) == 1
    fsm = machines[0]
    assert fsm['module'] == 'fsm_counter'
    assert fsm['reset_state'] == '0'
    assert fsm['states']['2']['encoding'] == '10'
    assert fsm['inputs'] == {0: 'start', 1: 'ready', 2: '$eq$cnt_zero'}
    assert fsm['transitions'][1] == dict(source='0', target='1',
                                        pattern='--1', output='0', condition='start=1')
    assert fsm['transitions'][2]['condition'] == 'always'
    assert fsm['transitions'][4]['condition'] == '$eq$cnt_zero=1'


def test_kiss_parser_preserves_wildcards_and_reset():
    fsm = parse_kiss2((FIXTURES / 'fsm.kiss2').read_text(), ['zero', 'ready', 'start'])
    assert fsm['reset_state'] == 's0'
    assert len(fsm['states']) == 4
    assert len(fsm['transitions']) == 7
    assert fsm['transitions'][1]['condition'] == 'start=1'
    assert fsm['transitions'][2]['condition'] == 'always'


@pytest.mark.parametrize('text', ['.i 2\n.o 1\n.s 1\n.p 1\n0 s0 s0 0',
                                       '.i 1\n.o 1\n.p 2\n.s 1\n- s0 s0 0'])
def test_kiss_rejects_truncated_or_malformed_tables(text):
    with pytest.raises(ValueError):
        parse_kiss2(text)


def test_info_rejects_invalid_state_reference():
    text = (FIXTURES / 'fsm_info.txt').read_text().replace("-> 3 1'0", "-> 9 1'0")
    with pytest.raises(ValueError):
        parse_fsm_info(text)


def test_render_is_optional_and_distinguishes_waits_and_inference():
    assert render_fsm({'machines': []}) == ''
    result = {'machines': [dict(name='state', reset_state='IDLE', transitions=[
        dict(source='IDLE', target='CALC', condition='start=1')],
        states={'IDLE': dict(dwell='waits', on='start'),
                'CALC': dict(dwell=10, inferred=True)}, timing=[
        dict(source='start', target='done', clocks='12 + w', inferred=True)],
        outputs={}, warnings=[])]}
    text = render_fsm(result)
    assert 'stateDiagram-v2' in text and '10 clocks*' in text
    assert 'class s0 waiting' in text and 'class s1 fixed' in text
    assert '12 + w' in text


def counter_worker(symbolic=False):
    """Explicit worker-netlist fixture, not a claim of a captured tool run."""
    cells = {}

    def cell(name, kind, connections, outputs=('Y',), params=None):
        cells[name] = dict(type=kind, connections=connections, parameters=params or {},
                           port_directions={p: 'output' if p in outputs else 'input' for p in connections})

    state, cnt = [10, 11], [20, 21, 22, 23]
    cell('state_reg', '$sdff', {'Q': state, 'D': ['x', 'x'], 'CLK': [2], 'SRST': [3]},
         ('Q',), {'SRST_POLARITY': '1', 'SRST_VALUE': '00'})
    cell('cnt_reg', '$dff', {'Q': cnt, 'D': [40, 41, 42, 43], 'CLK': [2]}, ('Q',))
    cell('zero', '$logic_not', {'A': cnt, 'Y': [30]})
    cell('is_load', '$eq', {'A': state, 'B': ['1', '0'], 'Y': [31]})
    cell('is_calc', '$eq', {'A': state, 'B': ['0', '1'], 'Y': [32]})
    cell('is_wait', '$eq', {'A': state, 'B': ['1', '1'], 'Y': [33]})
    cell('decrement', '$sub', {'A': cnt, 'B': ['1'], 'Y': [50, 51, 52, 53]})
    cell('calc_update', '$mux', {'A': cnt, 'B': [50, 51, 52, 53], 'S': [32], 'Y': [60, 61, 62, 63]})
    cell('load', '$mux', {'A': [60, 61, 62, 63],
         'B': [70, 71, 72, 73] if symbolic else ['1', '0', '0', '1'],
         'S': [31], 'Y': [40, 41, 42, 43]})
    cell('done_logic', '$logic_and', {'A': [33], 'B': [5], 'Y': [6]})
    ports = {name: dict(bits=bits, direction='input') for name, bits in
             [('clk', [2]), ('rst', [3]), ('start', [4]), ('ready', [5])]}
    if symbolic:
        ports['length'] = dict(bits=[70, 71, 72, 73], direction='input')
    ports['done'] = dict(bits=[6], direction='output')
    names = {name: dict(bits=bits, attributes={}) for name, bits in [('state', state), ('cnt', cnt)]}
    names['state']['attributes'] = {'enum_value_00': '\\IDLE', 'enum_value_01': '\\LOAD',
                                    'enum_value_10': '\\CALC', 'enum_value_11': '\\WAIT_RDY'}
    return dict(cells=cells, netnames=names, ports=ports)


def worker_machine(raw):
    machine = parse_fsm_info((FIXTURES / 'fsm_info.txt').read_text())[0]
    return _enrich(machine, {'connections': {'CTRL_IN': [4, 5, 30], 'CLK': [2]}}, raw)


def test_counter_timing_without_yosys():
    machine = worker_machine(counter_worker())
    assert machine['reset_state'] == 'IDLE'
    assert machine['states']['LOAD']['dwell'] == 1
    assert machine['states']['CALC']['dwell'] == 10
    assert machine['states']['CALC']['inferred'] is True
    assert machine['states']['IDLE']['on'] == 'start'
    assert machine['states']['WAIT_RDY']['on'] == 'ready'
    assert machine['timing'][0]['clocks'] == '12 + w'
    assert machine['timing'][0]['inferred'] is True
    assert machine['timing'][0]['symbolic_terms'] == {'w': 'clocks waiting for ready'}
    assert machine['outputs']['done']['depends_on'] == ['ready', 'state']


def test_symbolic_counter_load_without_yosys():
    machine = worker_machine(counter_worker(symbolic=True))
    facts = machine['states']['CALC']
    assert facts['dwell'] == 'N + 1' and facts['inferred']
    assert facts['symbolic_terms'] == {'N': 'length'}
    assert machine['timing'][0]['clocks'] == '3 + N + w'


def test_symbolic_count_is_not_inferred_from_a_few_sample_values():
    raw = counter_worker(symbolic=True)
    raw['cells']['special_case'] = dict(type='$gt', parameters={},
        connections={'A': [20, 21, 22, 23], 'B': ['0', '1'], 'Y': [90]},
        port_directions={'A': 'input', 'B': 'input', 'Y': 'output'})
    raw['cells']['value_dependent_update'] = dict(type='$mux', parameters={},
        connections={'A': [50, 51, 52, 53], 'B': [20, 21, 22, 23], 'S': [90], 'Y': [91, 92, 93, 94]},
        port_directions={'A': 'input', 'B': 'input', 'S': 'input', 'Y': 'output'})
    raw['cells']['calc_update']['connections']['B'] = [91, 92, 93, 94]
    machine = worker_machine(raw)
    assert machine['states']['CALC']['dwell'] == 'unknown'
    assert machine['timing'][0]['clocks'] is None


def test_unknown_arithmetic_cell_never_gets_invented_dwell():
    raw = counter_worker()
    raw['cells']['decrement']['type'] = '$unsupported'
    machine = worker_machine(raw)
    assert machine['states']['CALC']['dwell'] == 'unknown'
    assert machine['timing'][0]['clocks'] is None


def test_arithmetic_state_is_a_counter_not_a_fabricated_fsm():
    netlist = ControlNetlist(counter_worker())
    assert netlist.arithmetic_update('cnt')
    assert not netlist.arithmetic_update('state')
    raw = counter_worker()
    raw['cells']['state_reg']['connections']['D'] = [90, 91]
    raw['cells']['arithmetic_state'] = dict(type='$add', parameters={},
        connections={'A': [10, 11], 'B': ['1'], 'Y': [90, 91]},
        port_directions={'A': 'input', 'B': 'input', 'Y': 'output'})
    assert ControlNetlist(raw).arithmetic_update('state')


def test_registered_done_adds_one_clock():
    raw = counter_worker()
    raw['cells']['done_logic']['connections']['Y'] = [80]
    raw['cells']['done_reg'] = dict(type='$dff', parameters={'CLK_POLARITY': '1'},
        connections={'CLK': [2], 'D': [80], 'Q': [6]},
        port_directions={'CLK': 'input', 'D': 'input', 'Q': 'output'})
    machine = worker_machine(raw)
    assert machine['outputs']['done']['type'] == 'registered'
    assert machine['outputs']['done']['clocks'] == 1
    assert machine['timing'][0]['clocks'] == '13 + w'


def test_registered_done_across_clock_boundary_withholds_timing():
    raw = counter_worker()
    raw['cells']['done_logic']['connections']['Y'] = [80]
    raw['ports']['other_clk'] = dict(direction='input', bits=[81])
    raw['cells']['done_reg'] = dict(type='$dff', parameters={},
        connections={'CLK': [81], 'D': [80], 'Q': [6]},
        port_directions={'CLK': 'input', 'D': 'input', 'Q': 'output'})
    machine = worker_machine(raw)
    assert machine['outputs']['done']['clocks'] is None
    assert machine['timing'] == []


def test_unreachable_extracted_state_warning():
    machine = parse_fsm_info((FIXTURES / 'fsm_info.txt').read_text())[0]
    machine['states']['4'] = {'encoding': '100'}
    result = _enrich(machine, {'connections': {'CTRL_IN': [4, 5, 30]}}, counter_worker())
    assert 'unreachable state: 4' in result['warnings']


def test_missing_default_syntax_uses_parser(tmp_path):
    from rtlviz.fsm_source import case_defaults
    source = tmp_path / 'cases.sv'
    source.write_text('module cases(input clk, input [1:0] state, output reg q);\n'
                      'always @(posedge clk) case(state) 0: q<=0; 1: q<=1; endcase\n'
                      'always @* case(state) 0: q=0; default: q=1; endcase\nendmodule\n')
    records = case_defaults([source])
    assert records == [('cases', 'state', False), ('cases', 'state', True)]


@pytest.mark.parametrize('frontend', ['verilog', 'slang'])
def test_fsm_counter_golden_and_immutable_netlist(tmp_path, frontend):
    result = elaborate([ROOT / 'examples/tiny/fsm_counter.sv'], top='fsm_counter',
                       frontend=frontend, cache_dir=tmp_path / 'cache')
    before = result.netlist.read_bytes()
    report = analyze_fsm(result, work_dir=tmp_path / 'fsm')
    artifact = Path(report['artifacts']['fsm_info.stdout.log'])
    assert artifact.exists()
    assert len(parse_fsm_info(artifact.read_text())) == 1
    assert Path(report['artifacts']['controls.json']).exists()
    assert Path(report['artifacts']['fsm.json']).exists()
    assert Path(report['artifacts']['analysis.json']).exists()
    assert result.netlist.read_bytes() == before
    expected = yaml.safe_load((ROOT / 'tests/golden/fsm_counter.yaml').read_text())['fsm']
    machines = report['modules']['fsm_counter']['machines']
    assert len(machines) == 1, report
    machine = machines[0]
    assert machine['reset_state'] == expected['reset_state']
    for name, facts in expected['states'].items():
        for key, value in facts.items():
            assert machine['states'][name][key] == value
    assert machine['timing'][0]['clocks'] == '12 + w'
    assert machine['outputs']['done']['type'] == 'mealy'
    assert set(machine['outputs']['done']['depends_on']) == {'state', 'ready'}
    assert report['frontend'] == frontend
    assert not any('missing default' in warning for warning in machine['warnings'])
    assert 'unavailable' not in machine['state_names_provenance']


def test_fsm_cli_one_json_object(tmp_path):
    process = subprocess.run([sys.executable, '-m', 'rtlviz', 'fsm',
        str(ROOT / 'examples/tiny/fsm_counter.sv'), '--top', 'fsm_counter',
        '--cache-dir', str(tmp_path / 'cache')], capture_output=True, text=True)
    assert process.returncode == 0, process.stderr
    result = json.loads(process.stdout)
    assert result['status'] == 'ok'
    assert result['modules']['fsm_counter']['machines'][0]['timing'][0]['clocks'] == '12 + w'


def test_optional_page_is_deterministic_and_preserves_manual_notes(tmp_path):
    from rtlviz.generate import generate
    files = [ROOT / 'examples/tiny/fsm_counter.sv']
    options = dict(top='fsm_counter', out_dir=tmp_path / 'pages',
                   cache_dir=tmp_path / 'cache', frontend='verilog', include_fsm=True)
    response, error = generate(files, **options)
    assert error is None
    page = Path(response['primary'])
    body = page.read_bytes().replace(b'<!-- MANUAL:END -->', b'my notes\n<!-- MANUAL:END -->')
    page.write_bytes(body)
    response, error = generate(files, **options)
    assert error is None and page.read_bytes() == body
    assert b'stateDiagram-v2' in body and b'12 + w' in body
    options['include_fsm'] = False
    response, error = generate(files, **options)
    assert error is None
    assert b'stateDiagram-v2' not in page.read_bytes()
    assert b'my notes' in page.read_bytes()
