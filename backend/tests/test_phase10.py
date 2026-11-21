"""P10: real frontend fixtures plus tool-independent normalized-IR cases."""
from copy import deepcopy
from pathlib import Path
import json
import subprocess
import sys

import pytest

from rtlviz.cdc import warnings_report
from rtlviz.config import ConfigError, load_config
from rtlviz.fixedpt import fixed_point_warnings
from rtlviz.frontend import elaborate
from rtlviz.loader import load_design, load_modules

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).parent / 'fixtures/phase10'


def cell(kind, connections, line=7, **parameters):
    return dict(type=kind, connections=connections, parameters=parameters,
                directions={p: 'output' if p in {'Y', 'Q'} else 'input' for p in connections},
                src=dict(file='case.sv', line=line))


def ir():
    # a:pos -> q -> b:pos -> meta -> b:pos -> y
    cells = {name: cell('$dff', dict(CLK=[clk], D=[d], Q=[q]), CLK_POLARITY=1)
             for name, clk, d, q in [('r0', 2, 4, 5), ('r1', 3, 5, 6), ('r2', 3, 6, 7)]}
    raw = dict(ports={name: dict(direction='input', bits=[bit])
                      for name, bit in [('a', 2), ('b', 3), ('d', 4)]},
               cells={name: dict(type=c['type'], connections=c['connections'],
                                parameters=c['parameters'], port_directions=c['directions'],
                                attributes=dict(src='case.sv:7.1-7.20')) for name, c in cells.items()},
               netnames={name: dict(bits=[bit], attributes=dict(src='case.sv:2'))
                         for name, bit in [('a', 2), ('b', 3), ('q', 5), ('meta', 6), ('y', 7)]})
    modules = load_modules({'m': raw}, frontend='verilog', revision='r')
    return dict(top='m', modules=modules, current_revision='r', split_results=[])


def test_cdc_pattern_and_single_flop_and_opposite_edges():
    design = ir()
    report = warnings_report(design)
    cdc = [w for w in report['warnings'] if w['kind'] == 'cdc']
    assert len(cdc) == 1 and cdc[0]['severity'] == 'info'
    assert cdc[0]['synchronizer'] == ['r1', 'r2']
    del design['modules']['m'].cells['r2']
    design['modules']['m'].registers.pop()
    report = warnings_report(design)
    assert [w['severity'] for w in report['warnings'] if w['kind'] == 'cdc'] == ['warning']
    m = design['modules']['m']
    m.cells['r1']['connections']['CLK'] = [2]
    m.registers[1].edge = 'neg'
    crossing = next(w for w in warnings_report(design)['warnings'] if w['kind'] == 'cdc')
    assert crossing['source_domain']['edge'] == 'pos'
    assert crossing['destination_domain']['edge'] == 'neg'


def test_groups_validate_and_disclose_without_mutating_v1_ir():
    design = ir()
    before = deepcopy(design)
    report = warnings_report(design, clock_groups={'sys': ['a:pos', 'b:pos']})
    ungrouped = warnings_report(design)
    assert report['based_on_revision'] == ungrouped['based_on_revision'] == 'r'
    assert report['assumptions_hash'] != ungrouped['assumptions_hash']
    assert report == warnings_report(design, clock_groups={'sys': ['b:pos', 'a:pos']})
    assert not any(w['kind'] == 'cdc' for w in report['warnings'])
    assert any('assumed (clock_groups: sys)' in w['message'] for w in report['warnings'])
    assert design == before
    for groups in ({'g': ['missing:pos']}, {'g': ['a:positive']}, {'g': 'a:pos'},
                   {'g': ['a:pos'], 'h': ['a:pos']}, []):
        with pytest.raises(ConfigError, match=r'groups.yaml:4'):
            warnings_report(design, clock_groups=groups, config_location='groups.yaml:4')


def test_v1_still_rejects_groups(tmp_path):
    config = tmp_path / 'groups.yaml'
    config.write_text('clock_groups: {g: ["a:pos", "b:pos"]}\n')
    with pytest.raises(ConfigError, match='unavailable in v1'):
        load_config(config)
    assert load_config(config, allow_warnings=True)['clock_groups']['g'] == ['a:pos', 'b:pos']
    config.write_text('# header\nclock_groups: {g: ["a:rising"]}\n')
    with pytest.raises(ConfigError, match=r'groups.yaml:2:.*pos\|neg'):
        load_config(config, allow_warnings=True)


def test_fixedpt_shift_rounding_and_unknown_location():
    m = dict(ports=[], registers=[], instances=[], nets={}, cells={
        'seed': cell('$mul', dict(A=list(range(60, 68)), B=list(range(70, 78)), Y=list(range(10, 27)))),
        'shift': cell('$sshr', dict(A=list(range(10, 27)), B=['0', '0', '1'], Y=list(range(40, 56))))})
    warning = next(w for w in fixed_point_warnings(m) if w['kind'] == 'truncation')
    assert (warning['file'], warning['line'], warning['scale']) == ('case.sv', 7, 'x2^-4')
    m['cells']['add'] = cell('$add', dict(A=list(range(60, 76)), B=['0', '0', '0', '1'], Y=list(range(10, 27))))
    del m['cells']['seed']
    assert not any(w['kind'] == 'truncation' for w in fixed_point_warnings(m))
    assert any(w.get('rounding') == 'half_lsb_constant' for w in fixed_point_warnings(m))
    m['cells']['shift']['src'] = None
    assert any(w['file'] is None and w['line'] is None for w in fixed_point_warnings(m))


def test_signed_negative_constant_is_not_rounding_and_extensions_are_not_slices():
    m = dict(ports=[], registers=[], instances=[],
             nets={'x': dict(bits=list(range(10, 26)), signed=True, src=None)}, cells={
                 'add': cell('$add', dict(A=list(range(10, 26)) + [25, 25],
                                         B=['0', '0', '0', '1'], Y=list(range(40, 58))), A_SIGNED=1, B_SIGNED=1),
                 'shift': cell('$sshr', dict(A=list(range(40, 58)), B=['0', '0', '1'], Y=list(range(70, 88))))})
    warnings = fixed_point_warnings(m)
    assert any(w['kind'] == 'truncation' and w.get('shift') == 4 for w in warnings)
    assert not any(w.get('input_net') == 'x' for w in warnings)


def test_sign_gaps_port_widths_and_implicit_arithmetic_loss():
    m = dict(ports=[dict(name='y', direction='output', width=6, signed=False, bits=[2, 3, 4, 5, '0', '0'],
                        src=dict(file='case.sv', line=30))], registers=[], instances=[dict(name='u', module='child',
        connections={'p': [2, 3]}, src=dict(file='case.sv', line=20))],
        nets={'x': dict(bits=[2, 3, 4, 5], signed=True, src=None)}, cells={
            'zero': cell('$pos', dict(A=[2, 3, 4, 5, '0', '0'], Y=list(range(30, 36)))),
            'multiply': cell('$mul', dict(A=[2, 3, 4, 5], B=[6, 7, 8, 9], Y=[40, 41, 42, 43]))})
    child = dict(ports=[dict(name='p', direction='input', bits=[2, 3, 4, 5], width=4)],
                 cells={}, nets={}, registers=[], instances=[])
    warnings = fixed_point_warnings(m, {'child': child})
    assert any(w['kind'] == 'sign_extension' and w['line'] == 7 for w in warnings)
    assert any(w['kind'] == 'sign_extension' and w['line'] == 30 for w in warnings)
    assert any(w['kind'] == 'port_width' and w['connected_width'] == 2 and w['declared_width'] == 4
               and w['line'] == 20 for w in warnings)
    assert any(w['kind'] == 'msb_drop' and w.get('natural_width') == 8 and w['output_width'] == 4 for w in warnings)


def test_synchronizer_rejects_logic_enable_and_exposed_first_stage():
    design = ir()
    module = design['modules']['m']
    module.registers[1].enabled = True
    assert next(w for w in warnings_report(design)['warnings'] if w['kind'] == 'cdc')['severity'] == 'warning'
    design = ir()
    from rtlviz.ir import Port
    design['modules']['m'].ports.append(Port('exposed', 'output', 1, False, None, [6], 0, 0))
    assert next(w for w in warnings_report(design)['warnings'] if w['kind'] == 'cdc')['severity'] == 'warning'


def test_hierarchical_register_crossing_binds_parent_clocks():
    design = ir()
    module = design['modules']['m']
    from rtlviz.ir import Instance, Module, Port
    parent = Module('top', 'top', connectivity_available=True)
    parent.ports = [Port(n, 'input', 1, False, None, [b], 0, 0) for n, b in [('a', 20), ('b', 21), ('d', 22)]]
    parent.nets = {p.name: dict(bits=p.bits, src=None) for p in parent.ports}
    parent.cells = {'u': cell('m', dict(a=[20], b=[21], d=[22]))}
    parent.instances = [Instance('u', 'm', {}, dict(a=[20], b=[21], d=[22]), None, False, None)]
    design.update(top='top', modules={'top': parent, 'm': module})
    crossing = next(w for w in warnings_report(design)['warnings'] if w['kind'] == 'cdc')
    assert crossing['source_register'] == 'u.r0'
    assert crossing['source_domain']['source'] == 'a'
    assert crossing['destination_domain']['source'] == 'b'


def test_grouped_destination_flops_and_unknown_edges():
    design = ir()
    module = design['modules']['m']
    module.cells['r2']['connections']['CLK'] = [2]
    report = warnings_report(design, clock_groups={'dst': ['b:pos', 'a:neg']})
    # r2 is still a:pos, so it cannot complete a b:pos destination pattern.
    assert next(w for w in report['warnings'] if w.get('destination_register') == 'r1')['severity'] == 'warning'
    module.registers[2].edge = 'neg'
    report = warnings_report(design, clock_groups={'dst': ['b:pos', 'a:neg']})
    crossing = next(w for w in report['warnings'] if w['kind'] == 'cdc')
    assert crossing['synchronizer'] == ['r1', 'r2']
    assert 'assumed (clock_groups: dst)' in crossing['message']
    module.registers[1].edge = None
    assert next(w for w in warnings_report(design)['warnings'] if w.get('destination_register') == 'r1')['severity'] == 'warning'


def test_hierarchy_preserves_disjoint_bus_bits(tmp_path):
    result = elaborate([FIXTURES / 'disjoint_bus.sv'], top='disjoint_bus', frontend='verilog', cache_dir=tmp_path / 'cache')
    crossings = [w for w in warnings_report(load_design(result, top='disjoint_bus'))['warnings'] if w['kind'] == 'cdc']
    assert len(crossings) == 1
    assert 'z' in crossings[0]['message'] and 'y' not in crossings[0]['message']
    result = elaborate([FIXTURES / 'disjoint_feedback.sv'], top='disjoint_feedback', frontend='verilog', cache_dir=tmp_path / 'feedback')
    assert not any(w['kind'] == 'comb_loop' for w in warnings_report(load_design(result, top='disjoint_feedback'))['warnings'])


def test_cdc_acc_single_flop_is_flagged(tmp_path):
    result = elaborate([ROOT / 'examples/tiny/cdc_acc.sv'], top='cdc_acc', frontend='verilog', cache_dir=tmp_path / 'cache')
    crossings = [w for w in warnings_report(load_design(result, top='cdc_acc'))['warnings'] if w['kind'] == 'cdc']
    assert any(w['severity'] == 'warning' and 'acc' in w['message'] and 'y' in w['message'] for w in crossings)


def test_exported_clock_has_one_physical_source(tmp_path):
    result = elaborate([FIXTURES / 'exported_clock.sv'], top='exported_clock', frontend='verilog', cache_dir=tmp_path / 'cache')
    report = warnings_report(load_design(result, top='exported_clock'))
    assert not any(w['kind'] == 'cdc' for w in report['warnings'])
    x = next(r for r in report['registers'] if r['q_net'] == 'x')
    y = next(r for r in report['registers'] if r['q_net'] == 'y')
    assert x['source_domain'] == y['source_domain']


@pytest.mark.parametrize('name,kind,severity', [
    ('unsynchronized', 'cdc', 'warning'), ('synchronizer', 'cdc', 'info'),
    ('comb_loop', 'comb_loop', 'error'), ('truncation', 'truncation', 'warning'),
    ('rounding', 'fixed_point', 'info')])
@pytest.mark.parametrize('frontend', ['verilog', 'slang'])
def test_frontend_fixtures(tmp_path, name, kind, severity, frontend):
    result = elaborate([FIXTURES / (name + '.sv')], top=name, frontend=frontend, cache_dir=tmp_path / 'cache')
    report = warnings_report(load_design(result, top=name))
    matches = [w for w in report['warnings'] if w['kind'] == kind and w['severity'] == severity]
    assert matches and all(w['file'] and w['line'] > 0 for w in matches)
    if name == 'rounding':
        assert not any(w['kind'] == 'truncation' and w.get('shift') == 4 for w in report['warnings'])
        assert any(w['kind'] == 'fixed_point' and w.get('scale') == 'x2^-4' for w in matches)


@pytest.mark.parametrize('frontend', ['verilog', 'slang'])
def test_numeric_classification_and_assignment_locations(tmp_path, frontend):
    result = elaborate([FIXTURES / 'datapath.sv'], top='datapath', frontend=frontend, cache_dir=tmp_path / 'cache')
    warnings = warnings_report(load_design(result, top='datapath'))['warnings']
    assert any(w['kind'] == 'fixed_point' and w['line'] == 6 and w['scale'] == 'x2^-4'
               and w['location'] == 'exact' for w in warnings)
    assert any(w['kind'] == 'truncation' and w['line'] == 6 for w in warnings)
    assert any(w['kind'] == 'msb_drop' and w['line'] == 10 and w['severity'] == 'info'
               and w['location'] == 'exact' and w['guard_cells'] for w in warnings)
    assert not any(w['kind'] in {'truncation', 'msb_drop', 'fixed_point'} and
                   (w.get('input_net') == 'wdata' or w['line'] in {8, 9, 14, 15}) for w in warnings)


@pytest.mark.parametrize('frontend', ['verilog', 'slang'])
def test_ambiguous_assignment_location_is_explicitly_approximate(tmp_path, frontend):
    result = elaborate([FIXTURES / 'ambiguous.sv'], top='ambiguous', frontend=frontend, cache_dir=tmp_path / 'cache')
    warnings = warnings_report(load_design(result, top='ambiguous'))['warnings']
    drops = [w for w in warnings if w['kind'] == 'truncation']
    assert drops and all(w['location'].startswith('approximate (') for w in drops)


def test_folded_rounding_slice_with_repeated_sign_bits():
    # Hand-reduced from the reviewer's rounding-ir.txt (both frontends).
    m = dict(ports=[dict(name='y', direction='output', signed=True, bits=list(range(18, 31)) + [30, 30, 30], src=None)],
             registers=[], instances=[], nets={
        'rounded': dict(bits=list(range(31, 35)) + list(range(18, 31)), src=None),
        'y': dict(bits=list(range(18, 31)) + [30, 30, 30], src=None)}, cells={
        'add': cell('$add', dict(A=list(range(2, 18)), B=['0', '0', '0', '1'] + ['0'] * 13,
                                Y=list(range(31, 35)) + list(range(18, 31))), B_SIGNED=1)})
    warnings = fixed_point_warnings(m)
    assert any(w['kind'] == 'fixed_point' and w['shift'] == 4 and w['rounding'] == 'half_lsb_constant' for w in warnings)
    assert not any(w['kind'] == 'truncation' and w.get('shift') == 4 for w in warnings)


@pytest.mark.parametrize('frontend', ['verilog', 'slang'])
def test_overflow_guard_requires_a_representability_test_and_correct_branch(tmp_path, frontend):
    result = elaborate([FIXTURES / 'guard_polarity.sv'], top='guard_polarity', frontend=frontend, cache_dir=tmp_path / 'cache')
    drops = [w for w in warnings_report(load_design(result, top='guard_polarity'))['warnings'] if w['kind'] == 'msb_drop']
    for line in (4, 5):
        assert any(w['line'] == line and w['severity'] == 'warning' for w in drops)
    assert any(w['line'] == 6 and w['severity'] == 'info' for w in drops)
    result = elaborate([FIXTURES / 'unsigned_guard.sv'], top='unsigned_guard', frontend=frontend, cache_dir=tmp_path / 'unsigned')
    drops = [w for w in warnings_report(load_design(result, top='unsigned_guard'))['warnings'] if w['kind'] == 'msb_drop']
    assert any(w['line'] == 3 and w['severity'] == 'warning' for w in drops)


@pytest.mark.parametrize('frontend', ['verilog', 'slang'])
def test_parallel_aliases_have_one_canonical_slice_annotation(tmp_path, frontend):
    result = elaborate([FIXTURES / 'aliased_cut.sv'], top='aliased_cut', frontend=frontend, cache_dir=tmp_path / 'cache')
    warnings = warnings_report(load_design(result, top='aliased_cut'))['warnings']
    assert any(w['kind'] == 'fixed_point' and w['line'] == 3 and w['scale'] == 'x2^-4'
               and w['location'] == 'exact' for w in warnings)
    assert not any(w['kind'] == 'truncation' and w['line'] == 4 for w in warnings)


def test_definition_location_aggregation_preserves_findings_and_instances():
    from rtlviz.warning_report import group_warnings, warning_totals
    modules = {'p1': dict(base_name='filter', src=dict(file='filter.sv')),
               'p2': dict(base_name='filter', src=dict(file='filter.sv'))}
    values = [dict(kind='truncation', severity='warning', file='filter.sv', line=12,
                   message='LSB drop', module=mod, instance_path=path, shift=shift,
                   location='exact') for mod, path, shift in [('p1', 'a', 4), ('p1', 'b', 4), ('p2', 'c', 8)]]
    grouped = group_warnings(values, modules)
    assert len(grouped) == 1 and grouped[0]['instance_paths'] == ['a', 'b', 'c']
    assert grouped[0]['module_variants'] == ['p1', 'p2']
    assert {f['shift'] for f in grouped[0]['findings']} == {4, 8}
    assert warning_totals(grouped)['by_kind'] == {'truncation': 1}
    assert warning_totals(grouped)['warning_error'] == 1


def test_source_location_include_changes_invalidate_cached_syntax(tmp_path):
    from hashlib import sha256
    from rtlviz.fixedpt_source import AssignmentLocations
    main = tmp_path / 'source_only.sv'
    include = tmp_path / 'drop.svh'
    main.write_text('module source_only(input [16:0] sum, output [7:0] y);\n`include "drop.svh"\nendmodule\n')
    include.write_text('assign y = sum[11:4];\n')
    module = dict(base_name='source_only', src=dict(file=str(main)), elaboration_inputs=[str(main)])
    index = AssignmentLocations(module)
    import pyslang
    assert index.assignments, f'pyslang {getattr(pyslang, "__version__", "unknown")}: no include assignment nodes recovered'
    first = index.find({'y'}, 'sum')
    assert first['file'] == str(include.resolve()) and first['line'] == 1
    assert first['source_hash'] == sha256(include.read_bytes()).hexdigest()
    include.write_text('// moved assignment\nassign y = sum[11:4];\n')
    second = AssignmentLocations(module).find({'y'}, 'sum')
    assert second['line'] == 2 and second['source_hash'] != first['source_hash']
    assert AssignmentLocations(module).find({'other.y'}, 'other.sum') is None


def test_pyslang_assignment_node_protocol_is_exercised_directly():
    import pyslang
    from rtlviz.fixedpt_source import AssignmentLocations
    index = AssignmentLocations(dict(base_name='datapath', src=dict(file=str(FIXTURES / 'datapath.sv'))))
    version = getattr(pyslang, '__version__', 'unknown')
    assert index.assignments, f'pyslang {version}: assignment traversal returned no nodes'
    assert 'sum' in index.signed_names, f'pyslang {version}: signed declaration traversal failed'
    for target, line in [('scaled', 6), ('clipped', 10)]:
        found = index.find({target}, 'sum')
        assert found is not None, (version, target, index.assignments)
        assert found['line'] == line
    alias = AssignmentLocations(dict(base_name='aliased_cut', src=dict(file=str(FIXTURES / 'aliased_cut.sv'))))
    assert alias.find({'cut'}, 'sum')['line'] == 3


def test_retained_slice_folded_into_synchronous_reset_has_ir_witness():
    # SDFF D bypasses a retained arithmetic/zero mux; SRST ORs its select
    # with reset. This is the real slang P-path shape, with reduced widths.
    from rtlviz.ir import Register
    m = dict(ports=[], instances=[], src=None, nets={
        'product': dict(bits=list(range(20, 28)), signed=True, src=None),
        'q': dict(bits=list(range(40, 44)), signed=True, src=None)}, cells={
        'mul': cell('$mul', dict(A=[2, 3, 4, 5], B=[6, 7, 8, 9], Y=list(range(10, 18)))),
        'zero_mux': cell('$mux', dict(A=list(range(10, 18)), B=['0'] * 8, S=[50], Y=list(range(20, 28)))),
        'retained_proc': cell('$mux', dict(A=['0'] * 4, B=list(range(24, 28)), S=[51], Y=list(range(30, 34)))),
        'reset_not': cell('$not', dict(A=[51], Y=[55])),
        'reset_or': cell('$reduce_or', dict(A=[50, 55], Y=[52])),
        'r': cell('$sdff', dict(CLK=[53], D=list(range(14, 18)), Q=list(range(40, 44)), SRST=[52]),
                  SRST_VALUE=0, SRST_POLARITY=1)}, registers=[
        Register('r', 'q', 4, 'clk', 'pos', 'sync', 'reset', "4'b0000", 1, None, None, None, list(range(40, 44)), enabled=False)])
    drops = [w for w in fixed_point_warnings(m) if w['kind'] == 'fixed_point' and w.get('input_net') == 'product']
    assert any(w['shift'] == 4 and w['folded_capture_witness']['register'] == 'r' for w in drops)
    m['cells']['reset_or']['connections']['A'] = [55, 54]
    assert not any(w['kind'] == 'fixed_point' and w.get('input_net') == 'product' for w in fixed_point_warnings(m))
    # One bit of a vector NOT cannot constrain a different input bit.
    m['cells']['reset_or'].update(type='$not', connections=dict(A=[54, 50], Y=[52, 56]))
    m['cells']['retained_proc']['connections']['S'] = [52]
    m['registers'][0].reset_active = 0
    m['cells']['r']['parameters']['SRST_POLARITY'] = 0
    assert not any(w['kind'] == 'fixed_point' and w.get('input_net') == 'product' for w in fixed_point_warnings(m))


def test_significant_arithmetic_width_uses_operand_ranges_and_unknowns():
    m = dict(ports=[], registers=[], instances=[], nets={}, cells={
        'inner': cell('$add', dict(A=[2, 3, 4, 5, 5, 5, 5, 5], B=[6, 7, 8, 9, 9, 9, 9, 9], Y=list(range(20, 28))), A_SIGNED=1, B_SIGNED=1),
        'outer': cell('$add', dict(A=list(range(20, 28)), B=['1'] + ['0'] * 7, Y=list(range(30, 38))), A_SIGNED=1, B_SIGNED=1)})
    assert not any(w['kind'] == 'msb_drop' for w in fixed_point_warnings(m))
    m['cells']['outer']['connections']['B'] = ['x'] * 8
    warnings = fixed_point_warnings(m)
    assert not any(w['kind'] == 'msb_drop' for w in warnings)
    assert any(w['kind'] == 'arithmetic_unknown' for w in warnings)


def test_blackbox_definitions_and_primitive_inputs_are_not_arithmetic_findings():
    m = dict(ports=[], registers=[], instances=[], nets={}, blackbox=True,
             cells={'op': cell('$mul', dict(A=[2, 3, 4, 5], B=[6, 7, 8, 9], Y=[10, 11]))})
    assert fixed_point_warnings(m) == []
    m['blackbox'] = False
    m['cells']['op']['type'] = 'ODDR'
    assert fixed_point_warnings(m) == []


def test_cli_json_and_out(tmp_path):
    out = tmp_path / 'warnings.json'
    run = subprocess.run([sys.executable, '-m', 'rtlviz', 'warnings', str(FIXTURES / 'unsynchronized.sv'),
                          '--top', 'unsynchronized', '--out', str(out), '--cache-dir', str(tmp_path / 'cache')],
                         capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    report = json.loads(run.stdout)
    assert report == json.loads(out.read_text())
    assert any(w['kind'] == 'cdc' and w['severity'] == 'warning' for w in report['warnings'])
    failed = subprocess.run([sys.executable, '-m', 'rtlviz', 'warnings', str(FIXTURES / 'comb_loop.sv'),
                             '--top', 'comb_loop', '--cache-dir', str(tmp_path / 'cache')],
                            capture_output=True, text=True)
    error = json.loads(failed.stdout)
    assert failed.returncode != 0 and error['status'] == 'error'
    assert any(w['kind'] == 'comb_loop' and w['severity'] == 'error' for w in error['warnings'])


@pytest.mark.parametrize('frontend', ['verilog', 'slang'])
def test_real_pyrpl_pid(tmp_path, frontend):
    rtl = ROOT / 'examples/pyrpl_src/pyrpl/fpga/rtl'
    if not (rtl / 'red_pitaya_pid_block.v').is_file():
        pytest.skip('real PyRPL checkout absent')
    files = [rtl / name for name in ('red_pitaya_pid_block.v', 'red_pitaya_filter_block.v', 'red_pitaya_lpf_block.v')]
    result = elaborate(files, top='red_pitaya_pid_block', frontend=frontend, cache_dir=tmp_path / 'cache')
    design = load_design(result, top='red_pitaya_pid_block')
    report = warnings_report(design)
    warnings = report['warnings']
    # Exact assignment lines independently checked by the reviewer in pinned RTL.
    for signal, shift, line in [('kp_mult', 12, 223), ('int_reg', 32, 261)]:
        matches = [w for w in warnings if w.get('input_net') == signal and w.get('shift') == shift
                   and w['kind'] == 'fixed_point' and w['line'] == line and w['location'] == 'exact']
        assert matches, signal
        assert all(w['file'].endswith('red_pitaya_pid_block.v') and w['scale'] == f'x2^-{shift}' for w in matches)
    for signal, line in [('int_sum', 256), ('pid_sum', 321)]:
        assert any(w['kind'] == 'msb_drop' and w.get('input_net') == signal and w['line'] == line
                   and w['severity'] == 'info' and w['location'] == 'exact' for w in warnings), signal
    # Reviewer correction: module-level kd_reg_s is [39-DSR:0] (30 bits) and
    # pid_sum is MAXBW=28, so line 325 is a real structural MSB drop of an
    # undriven operand. read_verilog reports msb_drop (no guard); slang sees
    # the undriven operand as X and reports arithmetic_unknown. Never a
    # fixed-point LSB claim.
    at_325 = {w['kind'] for w in warnings if w['line'] == 325}
    assert at_325 and at_325 <= {'msb_drop', 'arithmetic_unknown'}, at_325
    assert not any(w['kind'] == 'truncation' and w.get('shift') == 0 for w in warnings)


def test_real_pyrpl_warning_volume_and_preserved_cdc(tmp_path):
    if not (ROOT / 'examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_top.v').is_file():
        pytest.skip('real PyRPL checkout absent')
    run = subprocess.run([sys.executable, '-m', 'rtlviz', 'warnings', '--config', str(ROOT / 'examples/pyrpl.yaml'),
                          '--cache-dir', str(tmp_path / 'cache')], capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    report = json.loads(run.stdout)
    # Baseline: 1576 entries, 443 module/location/kind groups. A 300-actionable
    # bound leaves room for real arithmetic sites after removing field/control
    # selects and grouping instances, without imposing a cap on production code.
    assert report['totals']['warning_error'] < 300
    assert sum(report['totals']['by_kind'].values()) == len(report['warnings'])
    cdc = [w for w in report['warnings'] if w['kind'] == 'cdc' and w['line'] == 375]
    assert any('sum1 -> dac_dat_a' in w['message'] for w in cdc)
    assert any('sum2 -> dac_dat_b' in w['message'] for w in cdc)
