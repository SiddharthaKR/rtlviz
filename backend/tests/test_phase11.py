"""Phase 11: instance templates and testbench skeletons from the elaborated IR."""

import ast
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from rtlviz.frontend import elaborate
from rtlviz.loader import load_design
from rtlviz.skeleton import interface, parameter_literal
from rtlviz.tb import timing_facts

ROOT = Path(__file__).resolve().parents[2]
PYRPL = Path('/home/siddhartha/rtlviz/examples/pyrpl_src/pyrpl/fpga/rtl')

PIPE = '''module pipe #(parameter int W = 8) (
  input  logic clk, input logic rst_n,
  input  logic signed [W-1:0] a, b,
  output logic signed [W:0] y);
  logic signed [W:0] s;
  always_ff @(posedge clk or negedge rst_n)
    if (!rst_n) begin s <= '0; y <= '0; end
    else begin s <= a + b; y <= s; end
endmodule
'''


def rtlviz(cwd, *args):
    env = dict(os.environ)
    env['PYTHONPATH'] = os.pathsep.join(filter(None, [str(ROOT / 'backend'), env.get('PYTHONPATH')]))
    run = subprocess.run([sys.executable, '-m', 'rtlviz', *map(str, args)], cwd=cwd,
                         capture_output=True, text=True, env=env)
    # CLI stdout is exactly one JSON object.
    return run, json.loads(run.stdout)


def copy_fsm(tmp_path):
    target = tmp_path / 'fsm_counter.sv'
    shutil.copy(ROOT / 'examples/tiny/fsm_counter.sv', target)
    return target


def ir_module(files, top, **options):
    result = elaborate(list(files), top=top, cache_dir=files[0].parent / '.ircache', **options)
    return load_design(result, top=top).to_dict()['modules'][top]


def test_inst_fsm_counter_matches_ir(tmp_path):
    rtl = copy_fsm(tmp_path)
    run, data = rtlviz(tmp_path, 'inst', rtl, '--module', 'fsm_counter')
    assert run.returncode == 0, run.stderr
    assert data['status'] == 'ok' and data['stale'] is False and data['based_on_revision']
    module = ir_module([rtl], 'fsm_counter')
    assert [(p['name'], p['width'], p['signed']) for p in data['ports']] == \
        [(p['name'], p['width'], p['signed']) for p in module['ports']]
    text = data['text']
    assert 'fsm_counter u_fsm_counter (' in text and '#(' not in text
    for port in module['ports']:
        assert f'.{port["name"]}' in text and f'logic {port["name"]};' in text


def test_inst_parameters_widths_and_signedness(tmp_path):
    (tmp_path / 'pipe.sv').write_text(PIPE)
    run, data = rtlviz(tmp_path, 'inst', 'pipe.sv', '--module', 'pipe', '-G', 'W=12',
                       '--instance', 'u0', '--net-type', 'wire', '--out', 'inst.svh')
    assert run.returncode == 0, run.stderr
    text = data['text']
    assert '.W (12)' in text and ') u0 (' in text
    assert 'wire signed [11:0] a;' in text and 'wire signed [12:0] y;' in text
    assert Path(data['written']).read_text() == text
    assert data['parameters'] == [dict(name='W', value='12', literal='12')]
    assert 'parameter overrides: W=12' in data['label']


def test_inst_verilog_frontend_parameters(tmp_path):
    (tmp_path / 'v.v').write_text('module v #(parameter N = 3, parameter [7:0] M = 8\'h2a)\n'
                                  '(input [N-1:0] a, output reg [N:0] q, input clk);\n'
                                  'always @(posedge clk) q <= a + M;\nendmodule\n')
    run, data = rtlviz(tmp_path, 'inst', 'v.v', '--module', 'v', '--frontend', 'verilog')
    assert run.returncode == 0, run.stderr
    assert {p['name']: p['literal'] for p in data['parameters']} == {'N': '3', 'M': '42'}
    assert 'logic [2:0] a;' in data['text'] and 'logic [3:0] q;' in data['text']


def test_interface_refuses_unknown_facts():
    design = dict(modules=dict(m=dict(
        base_name='m', blackbox=False, warnings=[], parameter_source='elaborated', parameters={'P': '5'},
        ports=[dict(name='a', direction='input', width=4, signed=None, left=3, right=0, bits=[2, 3, 4, 5]),
               dict(name='y', direction='output', width=1, signed=False, left=0, right=0, bits=[6])])))
    assert interface(design, 'm')['problems'] == ['a: signedness unknown']
    design['modules']['m'].update(parameter_source='unavailable', ports=[],
                                  warnings=['Missing module: port widths and directions unknown; no interface declarations available'])
    problems = interface(design, 'm')['problems']
    assert any('interface unavailable' in p for p in problems)
    assert any('parameter values unavailable' in p for p in problems)


def test_parameter_literals_are_exact_or_refused():
    assert parameter_literal('12', 'elaborated') == '12'
    assert parameter_literal("4'b10x1", 'elaborated') == "4'b10x1"
    assert parameter_literal('1.5', 'elaborated') == '1.5'
    assert parameter_literal('abc', 'elaborated') == '"abc"'
    assert parameter_literal('0101 ', 'elaborated') == '"0101"'
    assert parameter_literal('weird value', 'pyslang elaboration provenance') is None


def test_tb_sv_fsm_counter_skeleton_and_stimulus_once(tmp_path):
    # The frontend revision conservatively hashes every header below an RTL
    # directory, so keep the generated .svh outside the RTL tree.
    (tmp_path / 'rtl').mkdir()
    rtl = copy_fsm(tmp_path / 'rtl')
    run, data = rtlviz(tmp_path, 'tb', rtl, '--module', 'fsm_counter', '--style', 'sv', '--out', 'tb')
    assert run.returncode == 0, run.stderr
    skeleton = Path(data['files']['skeleton']).read_text()
    stimulus = Path(data['files']['stimulus'])
    assert data['stimulus_created'] == [str(stimulus)]
    assert '`timescale 1ns/1ps' in skeleton and 'module tb_fsm_counter;' in skeleton
    assert 'localparam real PERIOD_NS_clk = 10.0;' in skeleton
    assert "forever #(PERIOD_NS_clk / 2.0) clk = ~clk;" in skeleton
    # rst is a synchronous active-high reset in register analysis.
    assert data['resets'][0]['bits'][0]['active'] == 1
    assert "rst = 1'b1;" in skeleton and "rst = 1'b0;" in skeleton
    assert '$dumpfile("tb_fsm_counter.vcd");' in skeleton
    assert '`include "tb_fsm_counter_stimulus.svh"' in skeleton
    assert 'fsm_counter dut (' in skeleton
    # Recurrent, gated output: LATENCY withheld with a per-input delay table.
    assert data['latency'] == {'done': None}
    assert 'LATENCY' not in skeleton.split('// Timing facts')[0]
    assert 'Output done: LATENCY withheld because:' in skeleton
    assert 'start -> done: recurrent' in skeleton
    assert data['register_helpers'].startswith('unavailable')
    stimulus.write_text('// hand-written stimulus\ninitial $finish;\n')
    run, again = rtlviz(tmp_path, 'tb', rtl, '--module', 'fsm_counter', '--style', 'sv', '--out', 'tb')
    assert run.returncode == 0 and again['stimulus_created'] == []
    assert stimulus.read_text() == '// hand-written stimulus\ninitial $finish;\n'
    assert Path(again['files']['skeleton']).read_text() == skeleton


def test_tb_latency_only_for_aligned_exact_ungated(tmp_path):
    (tmp_path / 'pipe.sv').write_text(PIPE)
    run, data = rtlviz(tmp_path, 'tb', 'pipe.sv', '--module', 'pipe', '--style', 'sv', '--out', 'tb')
    assert run.returncode == 0, run.stderr
    assert data['latency'] == {'y': 2}
    skeleton = Path(data['files']['skeleton']).read_text()
    assert 'localparam int LATENCY = 2;' in skeleton
    assert 'Path conditions that must hold during the check: none' in skeleton
    assert data['resets'][0]['bits'][0]['active'] == 0  # async active-low
    shutil.copy(ROOT / 'examples/tiny/two_stage.sv', tmp_path / 'two_stage.sv')
    run, data = rtlviz(tmp_path, 'tb', 'two_stage.sv', '--module', 'two_stage', '--style', 'sv', '--out', 'tb')
    assert run.returncode == 0, run.stderr
    assert data['latency'] == {'b': None}
    assert any('misaligned' in r for r in data['latency_withheld']['b'])


def test_tb_withholds_latency_for_unmodeled_routes(tmp_path):
    shutil.copy(ROOT / 'examples/tiny/cdc_acc.sv', tmp_path / 'cdc_acc.sv')
    run, data = rtlviz(tmp_path, 'tb', 'cdc_acc.sv', '--style', 'sv', '--out', 'tb', '--module', 'cdc_acc')
    assert run.returncode == 0, run.stderr
    assert all(v is None for v in data['latency'].values())
    reasons = [r for rs in data['latency_withheld'].values() for r in rs]
    assert any('unmodeled routes (cdc)' in r and 'known bypass does not justify' in r for r in reasons)
    assert len(data['clocks']) == 2


def pair(**overrides):
    base = dict(kind='exact', delays=[1], unmodeled_routes=[], modeled_delays=[1], gated=False, gates=[],
                enables=[], domains=[dict(source='clk', edge='pos', group=None)], overall_clock_claim=True,
                required_text=[], excluded_routes=[], local_exclusions=[])
    return {**base, **overrides}


def facts_for(outputs):
    return dict(ports=[dict(name='a', direction='input')] + [dict(name=o, direction='output') for o in outputs])


@pytest.mark.parametrize('change, expected', [
    (dict(delays_provisional=True), 'provisional'),
    (dict(gated=True, gates=['sel']), 'stage-indexed path conditions are not computed'),
    (dict(kind='conditional', enables=['en']), 'kind conditional'),
    (dict(kind='unknown', delays=None, unmodeled_routes=[dict(via='memory', element='ram')], modeled_delays=[1]),
     'unmodeled routes (memory); modeled routes: {1} clk'),
])
def test_latency_rules(change, expected):
    analysis = dict(pairs={'a->y': pair(**change)}, outputs={'y': dict(alignment='aligned')})
    [entry] = timing_facts(analysis, None, facts_for(['y']), stale=False)
    assert entry['latency'] is None and any(expected in r for r in entry['withheld_reasons'])
    [entry] = timing_facts(dict(pairs={'a->y': pair()}, outputs={'y': dict(alignment='aligned')}),
                           None, facts_for(['y']), stale=False)
    assert entry['latency'] == 1 and entry['constant'] == 'LATENCY'
    [entry] = timing_facts(dict(pairs={'a->y': pair()}, outputs={'y': dict(alignment='aligned')}),
                           None, facts_for(['y']), stale=True)
    assert entry['latency'] is None and 'stale' in entry['withheld_reasons'][0]
    entries = timing_facts(None, 'module analysis timeout', facts_for(['y', 'z']), stale=False)
    assert [e['constant'] for e in entries] == ['LATENCY_y', 'LATENCY_z']
    assert all(e['latency'] is None for e in entries)


def test_reset_polarity_through_child_instance_and_inverter(tmp_path):
    (tmp_path / 'wrap.sv').write_text(
        'module child(input logic clk, rst, d, output logic q);\n'
        '  always_ff @(posedge clk) if (rst) q <= 0; else q <= d;\nendmodule\n'
        'module wrap(input logic clk, rst_n, d, output logic q);\n'
        '  child c(.clk(clk), .rst(~rst_n), .d(d), .q(q));\nendmodule\n')
    run, data = rtlviz(tmp_path, 'tb', 'wrap.sv', '--module', 'wrap', '--style', 'sv', '--out', 'tb')
    assert run.returncode == 0, run.stderr
    assert [c['name'] for c in data['clocks']] == ['clk']
    [reset] = data['resets']
    assert reset['name'] == 'rst_n' and reset['bits'][0]['active'] == 0
    assert reset['bits'][0]['examples'] == ['c.q (sync)']


def test_tb_cocotb_constants_makefile_and_preserved_section(tmp_path):
    (tmp_path / 'pipe.sv').write_text(PIPE)
    (tmp_path / 'rtlviz.yaml').write_text('clocks: {clk: {period_ns: 8}}\n')
    args = ('tb', 'pipe.sv', '--module', 'pipe', '-G', 'W=6', '--style', 'cocotb', '--out', 'cocotb',
            '--simulator', 'verilator')
    run, data = rtlviz(tmp_path, *args)
    assert run.returncode == 0, run.stderr
    test = Path(data['files']['test'])
    source = test.read_text()
    tree = ast.parse(source)
    values = {n.targets[0].id: ast.literal_eval(n.value) for n in tree.body
              if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
              and n.targets[0].id in {'A_WIDTH', 'Y_WIDTH', 'LATENCY', 'PARAMETERS', 'CLOCK_PERIODS_NS'}}
    assert values == dict(A_WIDTH=6, Y_WIDTH=7, LATENCY=2, PARAMETERS={'W': 6}, CLOCK_PERIODS_NS={'clk': 8.0})
    assert 'dut.rst_n.value = 0' in source and 'Clock(dut.clk' in source
    makefile = Path(data['files']['makefile']).read_text()
    assert 'SIM ?= verilator' in makefile and 'TOPLEVEL = pipe' in makefile
    assert 'COMPILE_ARGS += -Ppipe.W=6' in makefile and 'EXTRA_ARGS += -GW=6' in makefile
    assert 'MODULE = test_pipe' in makefile
    edited = source.replace('    await reset_dut(dut)\n', '    await reset_dut(dut)\n    assert True  # mine\n')
    test.write_text(edited)
    run, again = rtlviz(tmp_path, *args)
    assert run.returncode == 0 and again['stimulus_created'] == []
    assert '    assert True  # mine\n' in test.read_text()
    compile(test.read_text(), str(test), 'exec')
    test.write_text('# no markers\n')
    run, refused = rtlviz(tmp_path, *args)
    assert run.returncode == 1 and refused['code'] == 'stimulus_markers_missing'
    assert test.read_text() == '# no markers\n'


def test_clock_config_validation(tmp_path):
    (tmp_path / 'pipe.sv').write_text(PIPE)
    (tmp_path / 'rtlviz.yaml').write_text('clocks: {clk: {period: 8}}\n')
    run, data = rtlviz(tmp_path, 'tb', 'pipe.sv', '--module', 'pipe', '--style', 'sv')
    assert run.returncode == 1 and data['stage'] == 'config' and 'period_ns' in data['message']


def test_stale_refusal_and_allow_stale_header(tmp_path):
    (tmp_path / 'pipe.sv').write_text(PIPE)
    run, fresh = rtlviz(tmp_path, 'inst', 'pipe.sv', '--module', 'pipe')
    assert run.returncode == 0 and not fresh['stale']
    (tmp_path / 'pipe.sv').write_text(PIPE.replace('y <= s;', 'y <= s +;'))
    run, refused = rtlviz(tmp_path, 'inst', 'pipe.sv', '--module', 'pipe')
    assert run.returncode == 1 and refused['code'] == 'stale_result' and refused['stale']
    assert refused['based_on_revision'] == fresh['based_on_revision']
    assert refused['current_revision'] != fresh['based_on_revision']
    assert any(p.endswith('pipe.sv') for p in refused['changed_files'])
    run, stale = rtlviz(tmp_path, 'inst', 'pipe.sv', '--module', 'pipe', '--allow-stale')
    assert run.returncode == 0 and stale['stale']
    assert 'WARNING: STALE RESULT' in stale['text']
    assert f'based_on_revision: {fresh["based_on_revision"]}' in stale['text']
    assert f'current_revision: {stale["current_revision"]}' in stale['text']
    run, tb = rtlviz(tmp_path, 'tb', 'pipe.sv', '--module', 'pipe', '--style', 'sv', '--allow-stale', '--out', 'tb')
    assert run.returncode == 0 and tb['stale'] and tb['latency'] == {'y': None}
    assert any('stale' in r for r in tb['latency_withheld']['y'])
    assert 'LATENCY =' not in Path(tb['files']['skeleton']).read_text()


def test_missing_module_argument_is_json_config_error(tmp_path):
    (tmp_path / 'pipe.sv').write_text(PIPE)
    run, data = rtlviz(tmp_path, 'inst', 'pipe.sv')
    assert run.returncode == 1 and data['stage'] == 'config'


def compile_checks(tmp_path, data, sources):
    """Generated SV skeletons compile without hand edits (when tools are present)."""
    if not (shutil.which('verilator') and shutil.which('iverilog')):
        pytest.skip('verilator/iverilog unavailable')
    verilator = subprocess.run(data['commands']['verilator'] + ['-Wno-fatal'], capture_output=True, text=True,
                               cwd=tmp_path)
    assert verilator.returncode == 0, verilator.stderr
    assert '%Error' not in verilator.stderr
    # Any remaining warnings are located in the DUT sources, never the generated TB.
    generated = (data['files']['skeleton'], data['files']['stimulus'])
    assert not [l for l in verilator.stderr.splitlines()
                if l.startswith('%Warning') and any(g in l for g in generated)]
    assert all(any(str(s) in l for s in sources) for l in verilator.stderr.splitlines() if l.startswith('%Warning'))
    iverilog = subprocess.run(data['commands']['iverilog'], capture_output=True, text=True, cwd=tmp_path)
    assert iverilog.returncode == 0, iverilog.stderr


def test_generated_tiny_skeletons_compile(tmp_path):
    rtl = copy_fsm(tmp_path)
    (tmp_path / 'pipe.sv').write_text(PIPE)
    for top, source in (('fsm_counter', rtl), ('pipe', tmp_path / 'pipe.sv')):
        run, data = rtlviz(tmp_path, 'tb', source, '--module', top, '--style', 'sv', '--out', 'tb')
        assert run.returncode == 0, run.stderr
        compile_checks(tmp_path, data, [source])


@pytest.mark.skipif(not (PYRPL / 'red_pitaya_pid_block.v').is_file(), reason='PyRPL sources unavailable')
def test_pid_block_inst_and_tb_match_ir(tmp_path):
    files = [PYRPL / f'red_pitaya_{n}_block.v' for n in ('pid', 'filter', 'lpf')]
    run, inst = rtlviz(tmp_path, 'inst', *files, '--module', 'red_pitaya_pid_block')
    assert run.returncode == 0, run.stderr
    result = elaborate(files, top='red_pitaya_pid_block', cache_dir=tmp_path / 'ircache')
    module = load_design(result, top='red_pitaya_pid_block').to_dict()['modules']['red_pitaya_pid_block']
    assert {p['name']: p['literal'] for p in inst['parameters']} == module['parameters']
    assert [(p['name'], p['width'], p['signed']) for p in inst['ports']] == \
        [(p['name'], p['width'], p['signed']) for p in module['ports']]
    assert 'logic signed [13:0] dat_i;' in inst['text']
    run, tb = rtlviz(tmp_path, 'tb', *files, '--module', 'red_pitaya_pid_block', '--style', 'sv', '--out', 'tb')
    assert run.returncode == 0, run.stderr
    assert [c['name'] for c in tb['clocks']] == ['clk_i']
    assert tb['resets'][0]['name'] == 'rstn_i' and tb['resets'][0]['bits'][0]['active'] == 0
    assert all(v is None for v in tb['latency'].values())
    compile_checks(tmp_path, tb, files)
