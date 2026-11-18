"""Slang parameter inventory comes from elaboration, never inferred port widths."""

import json

from rtlviz.frontend import elaborate
from rtlviz.loader import load_design


def test_slang_parameter_defaults_overrides_and_cache(tmp_path):
    source = tmp_path / 'parameters.sv'
    include = tmp_path / 'defaults.svh'
    include.write_text('`define DEFAULT_W 7\n')
    source.write_text(
        '`include "defaults.svh"\n'
        'module dut #(parameter int W=`DEFAULT_W, parameter int N=W+3) '
        '(input logic [W-1:0] d, output wire [W-1:0] q); '
        'localparam int INTERNAL=99; assign q=d; endmodule\n')
    options = dict(top='dut', frontend='slang', include_dirs=[tmp_path],
                   cache_dir=tmp_path / 'cache')
    default = elaborate([source], **options)
    module = load_design(default, top='dut').to_dict()['modules']['dut']
    assert module['parameters'] == {'W': '7', 'N': '10'}
    assert module['parameter_source'] in {'elaborated', 'pyslang elaboration provenance'}
    assert all(p['signed'] is False for p in module['ports'])

    overridden = elaborate([source], params={'W': '11'}, **options)
    actual = load_design(overridden, top='dut').to_dict()['modules']['dut']
    assert actual['parameters'] == {'W': '11', 'N': '14'}
    cached = elaborate([source], params={'W': '11'}, **options)
    assert cached.cache_hit and cached.revision == overridden.revision
    assert load_design(cached, top='dut').to_dict()['modules']['dut']['parameters'] == actual['parameters']


def test_loader_accepts_revision_matched_parameter_provenance(tmp_path):
    from rtlviz.frontend import Elaboration

    path = tmp_path / 'netlist.json'
    path.write_text(json.dumps({'modules': {'dut': {}}}))
    metadata = path.with_suffix('.metadata.json')
    metadata.write_text(json.dumps({
        'revision': 'rev', 'module_parameters': {
            'dut': {'values': {'UNUSED': '23'}, 'source': 'pyslang elaboration provenance'}}}))
    result = Elaboration(path, 'rev', False, 'slang', path, 'auto')
    module = load_design(result, top='dut').to_dict()['modules']['dut']
    assert module['parameters'] == {'UNUSED': '23'}
    assert module['parameter_source'] == 'pyslang elaboration provenance'
    metadata.write_text(metadata.read_text().replace('"rev"', '"different-revision"'))
    assert load_design(result, top='dut').to_dict()['modules']['dut']['parameters'] == {}


def test_legacy_declarations_and_signed_top_ports(tmp_path):
    source = tmp_path / 'legacy.v'
    source.write_text(
        'module legacy #(parameter int W=9)(clk, d, q);\n'
        'input clk; input signed [W-1:0] d; output signed [W-1:0] q;\n'
        'assign q = later;\n'
        'wire signed [W-1:0] later = d;\n'
        'endmodule\n')
    result = elaborate([source], top='legacy', frontend='slang', cache_dir=tmp_path / 'cache')
    module = load_design(result, top='legacy').to_dict()['modules']['legacy']
    assert module['parameters'] == {'W': '9'}
    ports = {p['name']: p for p in module['ports']}
    assert ports['d']['signed'] is ports['q']['signed'] is True
    assert ports['clk']['signed'] is False
    assert not any('parameter inventory unavailable' in warning for warning in result.warnings)


def test_supplemental_failure_retains_located_diagnostic(tmp_path):
    from rtlviz.parameters import top_parameters

    source = tmp_path / 'bad.sv'
    source.write_text('module bad(output logic q); assign q = missing_function(); endmodule\n')
    records, warnings = top_parameters([source], top='bad', include_dirs=[], defines={}, params={})
    assert records['bad']['source'] == 'unavailable'
    assert records['bad']['values'] == {}
    assert warnings and 'bad.sv:1' in warnings[0]


def test_missing_signedness_is_unknown_and_explicit_values_survive(tmp_path):
    from rtlviz.frontend import Elaboration

    path = tmp_path / 'raw.json'
    path.write_text(json.dumps({'modules': {'top': {'ports': {
        'unsigned': {'direction': 'input', 'bits': [2], 'signed': 0},
        'unknown': {'direction': 'input', 'bits': [3]},
        'signed': {'direction': 'input', 'bits': [4], 'signed': 1},
    }}}}))
    module = load_design(Elaboration(path, 'rev', False, 'slang', path, 'slang'), top='top').to_dict()['modules']['top']
    assert {p['name']: p['signed'] for p in module['ports']} == {
        'unsigned': False, 'unknown': None, 'signed': True}


def test_stock_verilog_json_omits_unsigned_flag(tmp_path):
    """Pin observable write_json behavior before interpreting an omitted flag."""
    rtl = tmp_path / 'signs.v'
    rtl.write_text('module signs(input [3:0] u, input signed [3:0] s, '
                   'output [3:0] y); assign y=u+s; endmodule\n')
    result = elaborate([rtl], top='signs', frontend='verilog', cache_dir=tmp_path / 'cache')
    raw = json.loads(result.netlist.read_text())['modules']['signs']
    assert 'signed' not in raw['ports']['u'] and 'signed' not in raw['netnames']['u']
    assert raw['ports']['s'].get('signed', raw['netnames']['s'].get('signed')) == 1
    ports = {p['name']: p for p in load_design(result, top='signs').to_dict()['modules']['signs']['ports']}
    assert ports['u']['signed'] is False and ports['y']['signed'] is False
    assert ports['s']['signed'] is True
    assert ports['u']['signed_source'] == 'read_verilog write_json default'


def test_split_signedness_comes_from_separate_child(tmp_path):
    parent, child = tmp_path / 'parent.v', tmp_path / 'child.sv'
    parent.write_text('module parent(input [5:0] d, output [5:0] q); child u(d,q); endmodule\n')
    child.write_text('module child(input signed [5:0] d, output signed [5:0] q); assign q=d; endmodule\n')
    result = elaborate([parent, child], top='parent', frontend='verilog',
                       split_modules={'child': {'frontend': 'slang'}}, cache_dir=tmp_path / 'cache')
    design = load_design(result, top='parent').to_dict()
    record, = design['split_results']
    assert all(p['signed'] is True for p in design['modules'][record['child_key']]['ports'])
    assert all(p['signed'] is True for p in design['modules'][record['parent_type']]['ports'])


def test_mixed_timescale_files_retain_parameters_and_signedness(tmp_path):
    top, leaf = tmp_path / 'top.sv', tmp_path / 'leaf.sv'
    top.write_text(
        'module top #(parameter int W=9) '
        '(input logic signed [W-1:0] d, output wire signed [W-1:0] q);\n'
        'leaf #(.W(W)) u(d,q); endmodule\n')
    leaf.write_text(
        '`timescale 10ns/1ns\n'
        'module leaf #(parameter int W=9) '
        '(input logic signed [W-1:0] d, output wire signed [W-1:0] q);\n'
        'assign q=d; endmodule\n')
    result = elaborate([top, leaf], top='top', frontend='slang', cache_dir=tmp_path / 'cache')
    module = load_design(result, top='top').to_dict()['modules']['top']
    assert module['parameters'] == {'W': '9'}
    assert all(p['signed'] is True for p in module['ports'])
    assert not any('parameter inventory unavailable' in warning for warning in result.warnings)


def test_supplemental_failure_reports_only_errors_with_a_count_cap(tmp_path):
    from rtlviz.parameters import MAX_ERROR_DIAGNOSTICS, top_parameters

    source = tmp_path / 'errors_and_warnings.sv'
    source.write_text(
        'module bad(input logic [31:0] d, output wire [3:0] q);\n'
        'assign q=d;\n'  # Deliberate width-truncation warning alongside errors.
        + ''.join(f'wire e{i} = missing_function_{i}();\n'
                  for i in range(MAX_ERROR_DIAGNOSTICS + 3))
        + 'endmodule\n')
    records, warnings = top_parameters([source], top='bad', include_dirs=[], defines={}, params={})
    assert records['bad']['source'] == 'unavailable'
    warning, = warnings
    assert 'errors_and_warnings.sv:' in warning
    assert warning.count('error:') == MAX_ERROR_DIAGNOSTICS
    assert 'warning:' not in warning
    assert 'additional error diagnostics omitted' in warning
