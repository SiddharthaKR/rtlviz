"""P12 lint loop helper; needs verilator/iverilog from the OSS CAD Suite."""
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from rtlviz.lint import LintError, lint, parse

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).parent / 'fixtures/phase12'
DUT = ROOT / 'examples/tiny/two_stage.sv'
needs = lambda tool: pytest.mark.skipif(shutil.which(tool) is None, reason=f'{tool} not on PATH')


def marked(item):
    return [c['text'] for c in item['context'] if c['marker']]


@needs('verilator')
def test_injected_width_mismatch_located_with_context():
    report = lint([FIXTURES / 'tb_width_mismatch.sv', DUT], top='tb_width_mismatch')
    assert report['tool'] == 'verilator' and not report['clean']
    [item] = report['diagnostics']
    assert (Path(item['file']).name, item['line'], item['code'], item['severity']) == (
        'tb_width_mismatch.sv', 14, 'WIDTHEXPAND', 'warning')
    assert [c['line'] for c in item['context']] == [12, 13, 14, 15, 16]
    assert marked(item) == ['    .x(x_narrow),']


@needs('verilator')
def test_injected_undeclared_signal_located_with_context():
    report = lint([FIXTURES / 'tb_undeclared.sv', DUT], top='tb_undeclared')
    [item] = report['diagnostics']
    assert (Path(item['file']).name, item['line'], item['severity']) == ('tb_undeclared.sv', 27, 'error')
    assert 'expected_b' in item['message'] and 'expected_b' in marked(item)[0]
    assert report['notes']  # later checks are hidden behind elaboration errors


@needs('verilator')
def test_errors_first_deduplicated_and_capped():
    report = lint([FIXTURES / 'many_errors.sv'], top='many_errors')
    assert (report['shown'], report['total'], report['truncated']) == (10, report['total'], report['total'] - 10)
    severities = [d['severity'] for d in report['diagnostics']]
    assert severities == sorted(severities, key=lambda s: s != 'error')
    keys = [(d['file'], d['line'], d['code'], d['message']) for d in report['diagnostics']]
    assert len(keys) == len(set(keys))
    assert len(lint([FIXTURES / 'many_errors.sv'], top='many_errors', limit=3)['diagnostics']) == 3


@needs('verilator')
def test_clean_testbench_is_clean():
    report = lint([FIXTURES / 'tb_two_stage_clean.sv', DUT], top='tb_two_stage_clean')
    assert report['clean'] and report['diagnostics'] == []


@needs('iverilog')
def test_iverilog_fallback_reports_both_faults():
    report = lint([FIXTURES / 'tb_two_stage_bad.sv', DUT], top='tb_two_stage_bad', tool='iverilog')
    found = {(d['severity'], d['line']) for d in report['diagnostics']}
    assert ('error', 27) in found and ('warning', 12) in found
    width = next(d for d in report['diagnostics'] if d['line'] == 12)
    assert 'expects 16 bit' in width['message'] and width['notes']


def test_parsers_on_recorded_output(tmp_path):
    src = tmp_path / 'a.sv'
    src.write_text('\n'.join(f'line{i}' for i in range(1, 8)) + '\n')
    verilator = (f"%Warning-WIDTHEXPAND: {src}:4:6: Input port connection 'x' expects 16 bits\n"
                 "                                       : ... note: In instance 'tb'\n"
                 "    4 |     .x(x_narrow),\n%Error: Exiting due to 1 warning(s)\n")
    [item] = parse('verilator', verilator, tmp_path)
    assert (item['code'], item['line'], item['column'], item['notes']) == ('WIDTHEXPAND', 4, 6, ["note: In instance 'tb'"])
    iverilog = f"a.sv:3: warning: Port 3 (x) expects 16 bit(s), given 8.\na.sv:3:        : Padding 8 high bits.\na.sv:5: syntax error\n"
    items = parse('iverilog', iverilog, tmp_path)
    assert [(i['severity'], i['line']) for i in items] == [('warning', 3), ('error', 5)]
    assert items[0]['notes'] == ['Padding 8 high bits.'] and items[0]['file'] == str(src.resolve())


def test_missing_source_and_bad_limit_are_located_errors(tmp_path):
    with pytest.raises(LintError, match='nope.sv:0'):
        lint([tmp_path / 'nope.sv'])
    with pytest.raises(LintError, match='--max'):
        lint([FIXTURES / 'many_errors.sv'], limit=0)


@needs('verilator')
def test_cli_single_json_object_and_exit_codes(tmp_path):
    ok = subprocess.run([sys.executable, '-m', 'rtlviz', 'lint', str(FIXTURES / 'tb_width_mismatch.sv'), str(DUT),
                         '--top', 'tb_width_mismatch', '--max', '5'], capture_output=True, text=True, cwd=tmp_path)
    assert ok.returncode == 0
    body = json.loads(ok.stdout)
    assert body['status'] == 'ok' and body['diagnostics'][0]['line'] == 14
    bad = subprocess.run([sys.executable, '-m', 'rtlviz', 'lint', str(tmp_path / 'nope.sv')],
                         capture_output=True, text=True, cwd=tmp_path)
    assert bad.returncode == 1 and json.loads(bad.stdout)['stage'] == 'lint' and 'nope.sv:0' in bad.stderr
