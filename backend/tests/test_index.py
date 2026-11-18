import json
from pathlib import Path
import subprocess
import sys

import pytest

from rtlviz.config import ConfigError
from rtlviz.index import WorkspaceIndex, choose_top, resolve_design


def test_incremental_index_and_deleted_files(tmp_path, monkeypatch):
    a, b = tmp_path / 'a.sv', tmp_path / 'b.sv'
    a.write_text('module a(input x); b u(.x(x)); endmodule\n')
    b.write_text('module b(input x); endmodule\n')
    first = WorkspaceIndex.build(tmp_path)
    assert first.rebuilt == [str(a), str(b)]
    import rtlviz.index as index
    original = index.scan_file
    calls = []
    def scan(*args, **kwargs):
        calls.append(str(args[0]))
        return original(*args, **kwargs)
    monkeypatch.setattr(index, 'scan_file', scan)
    assert WorkspaceIndex.build(tmp_path).rebuilt == []
    assert calls == []
    b.write_text('module b(input x); wire y=x; endmodule\n')
    assert WorkspaceIndex.build(tmp_path).rebuilt == [str(b)]
    assert calls == [str(b)]
    b.unlink()
    assert 'b' not in WorkspaceIndex.build(tmp_path).definitions
    assert json.loads((tmp_path / '.rtlviz/index.json').read_text())['files']


def test_top_candidates_cursor_and_testbench_skip(tmp_path):
    rtl = tmp_path / 'tops.sv'
    rtl.write_text('module first(input x); endmodule\n'
                   'module second(input x); endmodule\n'
                   'module tb; initial begin #5; end endmodule\n')
    index = WorkspaceIndex.build(tmp_path)
    assert choose_top(index, [rtl])['module'] == 'first'
    selected = choose_top(index, [rtl], f'{rtl}:2')
    assert selected['module'] == 'second' and selected['reason'] == 'cursor'
    assert selected['candidates'] == ['first', 'second']


def test_cross_folder_resolution_and_unknown_descriptor(tmp_path):
    (tmp_path / 'rtl').mkdir()
    (tmp_path / 'lib').mkdir()
    top, leaf = tmp_path / 'rtl/top.sv', tmp_path / 'lib/leaf.sv'
    top.write_text('module top(input [7:0] x, output [7:0] y); leaf u(.x(x), .y(y)); endmodule\n')
    leaf.write_text('module leaf(input [7:0] x, output [7:0] y); absent u(.a(x), .z(y)); endmodule\n')
    index = WorkspaceIndex.build(tmp_path)
    files, missing = resolve_design(index, [top], top='top')
    assert files == [top, leaf]
    assert missing['absent']['ports'] == {
        'a': {'width': 'unknown', 'direction': 'unknown'},
        'z': {'width': 'unknown', 'direction': 'unknown'}}


def test_missing_positional_interface_is_explicit_error(tmp_path):
    top = tmp_path / 'top.sv'
    top.write_text('module top(input x); absent u(x); endmodule\n')
    with pytest.raises(ConfigError, match='named'):
        resolve_design(WorkspaceIndex.build(tmp_path), [top], top='top')


def test_missing_wildcard_interface_is_explicit_error(tmp_path):
    top = tmp_path / 'top.sv'
    top.write_text('module top(input x); absent u(.*); endmodule\n')
    with pytest.raises(ConfigError, match='named'):
        resolve_design(WorkspaceIndex.build(tmp_path), [top], top='top')


def cli_gen(tmp_path, target, *extra):
    return subprocess.run([sys.executable, '-m', 'rtlviz', 'gen', str(target),
                           '--out', str(tmp_path / 'pages'), '--cache-dir', str(tmp_path / 'cache'),
                           *extra], cwd=tmp_path, text=True, capture_output=True)


def test_no_config_gen_and_cross_folder(tmp_path):
    # Mark tmp_path as the workspace root; otherwise root discovery walks up to any
    # enclosing repository (e.g. when pytest's basetemp lives inside the checkout).
    (tmp_path / '.git').mkdir()
    (tmp_path / 'rtl').mkdir()
    (tmp_path / 'lib').mkdir()
    top = tmp_path / 'rtl/top.sv'
    top.write_text('module top(input [3:0] x, output [3:0] y); leaf u(.x(x),.y(y)); endmodule\n')
    (tmp_path / 'lib/leaf.sv').write_text('module leaf(input [3:0] x, output [3:0] y); assign y=~x; endmodule\n')
    run = cli_gen(tmp_path, top)
    assert run.returncode == 0, run.stderr
    data = json.loads(run.stdout)
    assert data['top_selection']['module'] == 'top'
    assert data['scope'] == 'full'
    assert len(data['pages']) == 2
    ir = json.loads((tmp_path / 'pages/design_ir.json').read_text())
    assert ir['scope'] == 'full'
    for page in data['pages'].values():
        body = Path(page).read_text()
        assert 'scope: "full"' in body
        assert 'standalone (defaults)' not in body
    assert (tmp_path / '.rtlviz/index.json').exists()


@pytest.mark.parametrize('frontend', ['slang', 'verilog'])
def test_missing_module_preserves_connections_without_port_claims(tmp_path, frontend):
    top = tmp_path / 'top.sv'
    top.write_text('module top(input [7:0] x, output [7:0] y); missing u(.a(x),.z(y)); endmodule\n')
    run = cli_gen(tmp_path, top, '--frontend', frontend)
    assert run.returncode == 0, run.stderr
    data = json.loads(run.stdout)
    assert any('missing' in w and 'unknown' in w for w in data['warnings'])
    ir = json.loads((tmp_path / 'pages/design_ir.json').read_text())
    instance = ir['modules']['top']['instances'][0]
    assert instance['blackbox'] and instance['module'] == 'missing'
    if frontend == 'verilog':
        assert len(instance['connections']['a']) == len(instance['connections']['z']) == 8
    else:
        # Slang requires declared placeholder ports. Their conversions cannot
        # establish real missing-interface connectivity, so withhold that cut.
        assert instance['connections'] == {}
        assert 'placeholder boundary connections withheld' in instance['reason']
    assert ir['modules']['missing']['ports'] == []
    assert data['unresolved_modules']['missing']['ports']['a']['width'] == 'unknown'
    body = Path(data['pages']['missing']).read_text()
    assert '| a | unknown | unknown | unknown |' in body


def test_slang_missing_signature_handles_expressions_and_different_widths(tmp_path):
    top = tmp_path / 'top.sv'
    top.write_text('module top(input [7:0] x, input [2:0] s);\n'
                   'missing u(.a(x), .z({x[3:0], 4\'b0101}));\n'
                   'missing v(.a(s), .z(8\'hff));\n'
                   'endmodule\n')
    run = cli_gen(tmp_path, top, '--frontend', 'slang')
    assert run.returncode == 0, run.stderr
    data = json.loads(run.stdout)
    assert data['frontend'] == 'slang' and data['fallback_reason'] is None
    ir = json.loads((tmp_path / 'pages/design_ir.json').read_text())
    instances = ir['modules']['top']['instances']
    assert {i['name'] for i in instances} == {'u', 'v'}
    assert all(i['blackbox'] and i['connections'] == {} for i in instances)
    assert ir['modules']['missing']['ports'] == []
    assert ir['modules']['missing']['registers'] == []
    # The placeholder library must not prevent native top port facts.
    assert {p['name']: p['width'] for p in ir['modules']['top']['ports']} == {'x': 8, 's': 3}
    assert any('placeholder boundary connections withheld' in w for w in data['warnings'])
    # The sidecar retains diagnostic-only emitted vectors, separately from IR.
    metadata = json.loads((tmp_path / 'cache' / (ir['based_on_revision'] + '.metadata.json')).read_text())
    assert set(metadata['placeholder_connections']['top']) == {'u', 'v'}


def test_scalar_placeholder_width_conversions_are_warnings_in_pyslang():
    import pyslang
    from rtlviz.frontend import missing_interface_signature
    descriptor = {'ports': {'a': {'width': 'unknown', 'direction': 'unknown'}}}
    options = pyslang.ast.CompilationOptions()
    options.topModules = {'top'}
    manager = pyslang.SourceManager()
    compilation = pyslang.ast.Compilation(pyslang.Bag([options]))
    for source in (missing_interface_signature('missing', descriptor),
                   'module top(input [7:0] x); missing u(.a(x)); endmodule'):
        compilation.addSyntaxTree(pyslang.syntax.SyntaxTree.fromText(source, manager))
    compilation.getRoot()
    diagnostics = compilation.getAllDiagnostics()
    assert not compilation.hasIssuedErrors
    rendered = pyslang.DiagnosticEngine.reportAll(manager, diagnostics).lower()
    assert 'warning:' in rendered and 'truncat' in rendered


def test_placeholder_normalization_does_not_publish_declarations_or_conversions():
    from rtlviz.frontend import materialize_missing_interfaces
    raw = {'modules': {
        'top': {'ports': {'x': {'direction': 'input', 'bits': list(range(2, 10))}}, 'cells': {
            'u': {'type': 'missing', 'connections': {'a': [2]}, 'port_directions': {'a': 'input'}},
            'gate': {'type': '$not', 'connections': {'A': list(range(2, 10))}}}},
        'missing': {'attributes': {'blackbox': '1', 'rtlviz_unknown_interface': '1'},
                    'ports': {'a': {'direction': 'input', 'bits': [2]}},
                    'netnames': {'a': {'bits': [2], 'signed': 0}}}}}
    missing = {'missing': {'ports': {'a': {'width': 'unknown', 'direction': 'unknown'}}}}
    diagnostic = materialize_missing_interfaces(raw, missing, frontend='slang')
    assert diagnostic == {'top': {'u': {'a': [2]}}}
    assert raw['modules']['missing']['ports'] == raw['modules']['missing']['netnames'] == {}
    cell = raw['modules']['top']['cells']['u']
    assert cell['connections'] == {} and 'port_directions' not in cell
    assert raw['modules']['top']['ports']['x']['bits'] == list(range(2, 10))
    assert raw['modules']['top']['cells']['gate']['connections']['A'] == list(range(2, 10))


def test_directory_gen_and_cursor(tmp_path):
    rtl = tmp_path / 'tops.sv'
    rtl.write_text('module first(input a, output y); assign y=a; endmodule\n'
                   'module second(input a, output y); assign y=~a; endmodule\n')
    run = cli_gen(tmp_path, tmp_path, '--cursor', f'{rtl}:2')
    assert run.returncode == 0, run.stderr
    assert json.loads(run.stdout)['top_selection']['module'] == 'second'


def test_include_and_preprocessor_context_invalidate_index(tmp_path):
    header = tmp_path / 'choice.svh'
    rtl = tmp_path / 'top.sv'
    header.write_text('`define LEAF first\n')
    rtl.write_text('`include "choice.svh"\nmodule top(input x); `LEAF u(.x(x)); endmodule\n')
    index = WorkspaceIndex.build(tmp_path, include_dirs=[tmp_path])
    assert index.definitions['top'][0]['instances'][0]['module'] == 'first'
    assert WorkspaceIndex.build(tmp_path, include_dirs=[tmp_path]).rebuilt == []
    header.write_text('`define LEAF second\n')
    rebuilt = WorkspaceIndex.build(tmp_path, include_dirs=[tmp_path])
    assert rebuilt.rebuilt == [str(rtl)]
    assert rebuilt.definitions['top'][0]['instances'][0]['module'] == 'second'
    assert WorkspaceIndex.build(tmp_path, include_dirs=[tmp_path], defines={'MODE': '1'}).rebuilt == [str(rtl)]


def test_testbench_does_not_hide_design_top(tmp_path):
    rtl = tmp_path / 'design.sv'
    rtl.write_text('module dut(input x); endmodule\n'
                   'module tb; dut u(.x(1\'b0)); initial #5 $finish; endmodule\n')
    assert choose_top(WorkspaceIndex.build(tmp_path), [rtl])['module'] == 'dut'


def test_duplicate_external_definition_is_error(tmp_path):
    top = tmp_path / 'top.sv'
    top.write_text('module top(input x); leaf u(.x(x)); endmodule\n')
    for name in ('a.sv', 'b.sv'):
        (tmp_path / name).write_text('module leaf(input x); endmodule\n')
    with pytest.raises(ConfigError, match='ambiguous module leaf'):
        resolve_design(WorkspaceIndex.build(tmp_path), [top], top='top')


def test_example_single_sv_no_config(tmp_path):
    import shutil
    root = Path(__file__).resolve().parents[2]
    rtl = tmp_path / 'pipeline.sv'
    shutil.copyfile(root / 'examples/single_sv/pipeline.sv', rtl)
    run = cli_gen(tmp_path, rtl)
    assert run.returncode == 0, run.stderr
    result = json.loads(run.stdout)
    assert result['top_selection']['module'] == 'pipeline'
    assert result['scope'] == 'full'
    assert 'scope: "full"' in Path(result['primary']).read_text()
    assert 'standalone (defaults)' not in Path(result['primary']).read_text()


@pytest.mark.parametrize('selection', ['--module', '--top'])
def test_explicitly_selected_instantiated_module_is_standalone(tmp_path, selection):
    rtl = tmp_path / 'design.sv'
    rtl.write_text('module child #(parameter W=4)(input [W-1:0] x, output [W-1:0] y); '
                   'assign y=x; endmodule\n'
                   'module root(input [11:0] x, output [11:0] y); '
                   'child #(.W(12)) u(.x(x), .y(y)); endmodule\n')
    full = cli_gen(tmp_path, rtl)
    assert full.returncode == 0, full.stderr
    assert json.loads(full.stdout)['scope'] == 'full'
    explicit_root = cli_gen(tmp_path, rtl, selection, 'root')
    assert explicit_root.returncode == 0, explicit_root.stderr
    assert json.loads(explicit_root.stdout)['scope'] == 'full'
    run = cli_gen(tmp_path, rtl, selection, 'child')
    assert run.returncode == 0, run.stderr
    result = json.loads(run.stdout)
    assert result['scope'] == 'standalone'
    ir = json.loads((tmp_path / 'pages/design_ir.json').read_text())
    assert ir['scope'] == 'standalone'
    assert ir['modules']['child']['ports'][0]['width'] == 4
    body = Path(result['primary']).read_text()
    assert 'scope: "standalone"' in body and 'standalone (defaults)' in body


def test_explicit_library_stub_is_used(tmp_path):
    top, stub = tmp_path / 'top.sv', tmp_path / 'vendor.v'
    top.write_text('module top(input [3:0] x, output [3:0] y); vendor u(.x(x),.y(y)); endmodule\n')
    stub.write_text('(* blackbox *) module vendor(input [3:0] x, output [3:0] y); endmodule\n')
    run = cli_gen(tmp_path, top, '--stub', str(stub), '--frontend', 'verilog')
    assert run.returncode == 0, run.stderr
    result = json.loads(run.stdout)
    assert result['unresolved_modules'] == {}
    assert result['generated_stubs'] == {}


def test_standalone_working_top_discloses_explicit_params(tmp_path):
    rtl = tmp_path / 'dut.sv'
    rtl.write_text('module dut #(parameter W=4)(input [W-1:0] a, output [W-1:0] y); assign y=a; endmodule\n')
    (tmp_path / 'parent.sv').write_text('module parent(input [11:0] a, output [11:0] y); '
                                      'dut #(.W(12)) u(.a(a), .y(y)); endmodule\n')
    (tmp_path / 'rtlviz.yaml').write_text('working_top: dut\nstandalone_params: {W: 9}\n')
    run = cli_gen(tmp_path, rtl)
    assert run.returncode == 0, run.stderr
    result = json.loads(run.stdout)
    assert result['scope'] == 'standalone'
    ir = json.loads((tmp_path / 'pages/design_ir.json').read_text())
    assert ir['modules']['dut']['ports'][0]['width'] == 9
    assert result['config_snapshot']['standalone_params'] == {'W': '9'}
    assert result['config_snapshot']['params'] == {}
    assert 'explicit parameter overrides' in Path(result['primary']).read_text()
