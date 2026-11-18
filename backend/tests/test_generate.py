import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def run_gen(files, top, out, cache, *extra):
    return subprocess.run([sys.executable, '-m', 'rtlviz', 'gen', *map(str, files),
                           '--top', top, '--out', str(out), '--cache-dir', str(cache), *extra],
                          capture_output=True, text=True)


def test_gen_two_stage_deterministic_and_json(tmp_path):
    out, cache = tmp_path / 'pages', tmp_path / 'cache'
    files = [ROOT / 'examples/tiny/two_stage.sv']
    first = run_gen(files, 'two_stage', out, cache)
    assert first.returncode == 0, first.stderr
    data = json.loads(first.stdout)
    assert data['status'] == 'ok' and not data['stale']
    page = Path(data['pages']['two_stage'])
    assert page.exists()
    body = page.read_bytes()
    assert b'Ports' in body and b'Registers' in body
    second = run_gen(files, 'two_stage', out, cache)
    assert second.returncode == 0, second.stderr
    assert page.read_bytes() == body
    design = json.loads((out / 'design_ir.json').read_text())
    module = design['modules']['two_stage']
    assert {p['name']: p['width'] for p in module['ports']}['b'] == 33
    assert sorted(r['width'] for r in module['registers']) == [17, 33]


def test_failed_child_keeps_old_pages_and_unrelated_sibling_fresh(tmp_path):
    files = [tmp_path / name for name in ('top.v', 'child.v', 'sibling.v')]
    files[0].write_text('module top(input clk,d, output q,r); child c(clk,d,q); sibling s(clk,d,r); endmodule\n')
    files[1].write_text('module child(input clk,d, output reg q); always @(posedge clk) q<=d; endmodule\n')
    files[2].write_text('module sibling(input clk,d, output reg q); always @(posedge clk) q<=~d; endmodule\n')
    out, cache = tmp_path / 'pages', tmp_path / 'cache'
    first = run_gen(files, 'top', out, cache, '--frontend', 'verilog')
    assert first.returncode == 0, first.stderr
    old = json.loads(first.stdout)
    files[1].write_text('module child(input clk,d, output reg q); INVALID SYNTAX\n')
    failed = run_gen(files, 'top', out, cache, '--frontend', 'verilog')
    assert failed.returncode != 0
    response = json.loads(failed.stdout)
    assert response['stale'] and response['based_on_revision'] == old['based_on_revision']
    design = json.loads((out / 'design_ir.json').read_text())
    assert design['modules']['child']['status'] == 'stale'
    assert design['modules']['top']['status'] == 'stale'
    assert design['modules']['sibling']['status'] == 'fresh'
    assert 'Stale' in Path(response['pages']['child']).read_text()
    assert 'Registers' in Path(response['pages']['child']).read_text()
    required = run_gen(files, 'top', out, cache, '--frontend', 'verilog', '--require-fresh', '--fresh-timeout', '0')
    assert required.returncode != 0 and json.loads(required.stdout)['stale']


def test_first_failure_has_error_page_without_previous_facts(tmp_path):
    rtl = tmp_path / 'bad.sv'
    rtl.write_text('module bad(input a;')
    out = tmp_path / 'pages'
    run = run_gen([rtl], 'bad', out, tmp_path / 'cache')
    assert run.returncode != 0
    data = json.loads(run.stdout)
    assert data['based_on_revision'] is None
    body = Path(data['pages']['bad']).read_text()
    assert 'failed' in body.lower()
    assert not json.loads((out / 'design_ir.json').read_text())['modules']['bad']['ports']


def test_presentation_reuses_ir_even_at_new_output_without_yosys(tmp_path, monkeypatch):
    from rtlviz.generate import generate
    files = [ROOT / 'examples/tiny/two_stage.sv']
    cache = tmp_path / 'cache'
    first, failure = generate(files, top='two_stage', out_dir=tmp_path / 'first', cache_dir=cache,
                              config_snapshot={'display_depth': 1})
    assert failure is None
    def forbidden(*args, **kwargs):
        raise AssertionError('presentation-only generation must not invoke elaboration')
    monkeypatch.setattr('rtlviz.generate.elaborate', forbidden)
    second, failure = generate(files, top='two_stage', out_dir=tmp_path / 'second', cache_dir=cache,
                               timeout=5, config_snapshot={'display_depth': 3, 'blocks': {}})
    assert failure is None and second['status'] == 'ok'
    assert first['based_on_revision'] == second['based_on_revision']
    assert Path(second['primary']).exists()
