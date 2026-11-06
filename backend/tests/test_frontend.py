import json
import subprocess
import sys
from pathlib import Path

import pytest

from rtlviz.frontend import FrontendError, elaborate

ROOT = Path(__file__).resolve().parents[2]


def test_verilog_library_whitebox_is_explicitly_blackboxed(tmp_path):
    lib = tmp_path / 'lib.v'
    lib.write_text('(* lib_whitebox *) module vendor(input c,d, output reg q); always @(posedge c) q<=d; endmodule\n')
    rtl = tmp_path / 'top.v'
    rtl.write_text('module top(input c,d, output q); vendor u(c,d,q); endmodule\n')
    result = elaborate([rtl], top='top', frontend='verilog', stubs=[lib], cache_dir=tmp_path / 'cache')
    vendor = json.loads(result.netlist.read_text())['modules']['vendor']
    assert int(vendor['attributes']['blackbox'], 2)
    assert not vendor.get('cells')


def test_real_elaboration_preserves_hierarchy_and_cache(tmp_path):
    result = elaborate([ROOT / 'examples/tiny/two_filters.sv'], top='top', cache_dir=tmp_path)
    design = json.loads(result.netlist.read_text())
    assert len(design['modules']) >= 3
    assert {'f_a', 'f_b'} <= set(design['modules']['top']['cells'])
    assert result.cache_hit is False
    again = elaborate([ROOT / 'examples/tiny/two_filters.sv'], top='top', cache_dir=tmp_path)
    assert again.cache_hit is True
    assert again.revision == result.revision


def test_include_and_parameter_changes_invalidate(tmp_path):
    inc = tmp_path / 'width.svh'
    inc.write_text('`define WIDTH 8\n')
    rtl = tmp_path / 'dut.sv'
    rtl.write_text('`include "width.svh"\nmodule dut #(parameter W=`WIDTH)(input [W-1:0] a, output [W-1:0] y); assign y=a; endmodule\n')
    args = dict(top='dut', cache_dir=tmp_path / 'cache', include_dirs=[tmp_path])
    one = elaborate([rtl], **args)
    inc.write_text('`define WIDTH 16\n')
    two = elaborate([rtl], **args)
    assert two.revision != one.revision
    assert not two.cache_hit
    assert json.loads(two.netlist.read_text())['modules']['dut']['ports']['y']['bits'].__len__() == 16
    three = elaborate([rtl], params={'W': '4'}, **args)
    assert three.revision != two.revision
    assert len(json.loads(three.netlist.read_text())['modules']['dut']['ports']['y']['bits']) == 4


def test_error_does_not_replace_previous_cache(tmp_path):
    rtl = tmp_path / 'dut.sv'
    rtl.write_text('module dut(input a, output y); assign y=a; endmodule\n')
    good = elaborate([rtl], top='dut', cache_dir=tmp_path / 'cache')
    content = good.netlist.read_bytes()
    rtl.write_text('module dut(input a, output y); INVALID SYNTAX\n')
    with pytest.raises(FrontendError) as exc:
        elaborate([rtl], top='dut', cache_dir=tmp_path / 'cache')
    assert 'dut.sv' in str(exc.value)
    assert good.netlist.read_bytes() == content


@pytest.mark.parametrize('frontend', ['verilog', 'slang'])
def test_fallback_and_safe_paths(tmp_path, frontend):
    rtl = tmp_path / 'space in path.v'
    rtl.write_text('module dut(input clk, a, output reg q); always @(posedge clk) q<=a; endmodule\n')
    result = elaborate([rtl], top='dut', cache_dir=tmp_path / 'cache', frontend=frontend)
    design = json.loads(result.netlist.read_text())
    assert any(c['type'] == '$dff' for c in design['modules']['dut']['cells'].values())


def test_cli_stdout_contract(tmp_path):
    cmd = [sys.executable, '-m', 'rtlviz', 'elaborate', str(ROOT / 'examples/tiny/two_stage.sv'), '--top', 'two_stage', '--cache-dir', str(tmp_path)]
    run = subprocess.run(cmd, capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    assert json.loads(run.stdout)['status'] == 'ok'


def test_cli_invalid_arguments_are_json():
    run = subprocess.run([sys.executable, '-m', 'rtlviz', 'elaborate'], capture_output=True, text=True)
    assert run.returncode != 0
    assert json.loads(run.stdout)['status'] == 'error'


def test_v1_golden_discovery_excludes_deferred():
    assert not any('v2' in p.parts for p in (ROOT / 'tests/golden').glob('*.yaml'))


def test_include_outside_search_root_is_tracked(tmp_path):
    source_dir = tmp_path / 'rtl'
    source_dir.mkdir()
    header = tmp_path / 'definition.inc'
    header.write_text('`define WIDTH 3\n')
    rtl = source_dir / 'dut.sv'
    rtl.write_text('`include "../definition.inc"\nmodule dut(input [`WIDTH-1:0] a, output [`WIDTH-1:0] y); assign y=a; endmodule\n')
    one = elaborate([rtl], top='dut', cache_dir=tmp_path / 'cache')
    header.write_text('`define WIDTH 7\n')
    two = elaborate([rtl], top='dut', cache_dir=tmp_path / 'cache')
    assert one.revision != two.revision
    assert len(json.loads(two.netlist.read_text())['modules']['dut']['ports']['y']['bits']) == 7


def test_parameterized_blackbox_retains_ports(tmp_path):
    lib = tmp_path / 'primitive.v'
    lib.write_text('module primitive_box #(parameter W=4)(input [W-1:0] a, output [W-1:0] y); missing_vendor_ip internals(); endmodule\n')
    rtl = tmp_path / 'dut.sv'
    rtl.write_text('module dut(input [7:0] a, output [7:0] y); primitive_box #(.W(8)) p(.a(a),.y(y)); endmodule\n')
    result = elaborate([rtl], top='dut', stubs=[lib], cache_dir=tmp_path / 'cache')
    modules = json.loads(result.netlist.read_text())['modules']
    cell = modules['dut']['cells']['p']
    assert len(cell['connections']['y']) == 8
    assert int(modules[cell['type']]['attributes']['blackbox'], 2) == 1


def test_auto_falls_back_whole_design_and_records_reason(tmp_path):
    files = [ROOT / 'examples/tiny/mixed_assign.v']
    with pytest.raises(FrontendError, match='non-blocking assignment'):
        elaborate(files, top='mixed_assign', frontend='slang', cache_dir=tmp_path)
    result = elaborate(files, top='mixed_assign', frontend='auto', cache_dir=tmp_path)
    assert result.frontend == 'verilog'
    assert result.requested_frontend == 'auto'
    assert 'mixed_assign.v:8' in result.fallback_reason
    assert 'non-blocking assignment' in result.fallback_reason
    assert result.warnings[0].startswith('elaborated with read_verilog (slang failed:')
    assert 'SLANG frontend' not in result.log.read_text()
    metadata = json.loads(result.netlist.with_suffix('.metadata.json').read_text())
    assert metadata['frontend'] == 'verilog'
    assert metadata['fallback_reason'] == result.fallback_reason
    again = elaborate(files, top='mixed_assign', frontend='auto', cache_dir=tmp_path)
    assert again.cache_hit
    assert again.warnings == result.warnings
    explicit = elaborate(files, top='mixed_assign', frontend='verilog', cache_dir=tmp_path)
    assert not explicit.warnings
    assert explicit.revision != result.revision


def test_auto_preserves_both_errors_when_both_fail(tmp_path):
    file = tmp_path / 'bad.v'
    file.write_text('module bad( INVALID SYNTAX')
    with pytest.raises(FrontendError) as exc:
        elaborate([file], top='bad', frontend='auto', cache_dir=tmp_path / 'cache')
    assert 'slang failed:' in str(exc.value)
    assert 'read_verilog failed:' in str(exc.value)
