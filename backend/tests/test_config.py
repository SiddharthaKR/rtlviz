import json
from pathlib import Path
import subprocess
import sys

import pytest

from rtlviz.config import ConfigError, load_config

ROOT = Path(__file__).resolve().parents[2]


def test_frontend_is_validated_and_defaults_auto(tmp_path):
    path = tmp_path / 'rtlviz.yaml'
    path.write_text('top: dut\n')
    assert load_config(path)['frontend'] == 'auto'
    path.write_text('frontend: invalid\n')
    with pytest.raises(ConfigError, match='frontend'):
        load_config(path)
    path.write_text('fronted: slang\n')
    with pytest.raises(ConfigError, match='fronted'):
        load_config(path)


def test_cli_config_frontend_and_metadata(tmp_path):
    path = tmp_path / 'rtlviz.yaml'
    path.write_text(f'frontend: auto\ntop: mixed_assign\nfiles:\n  - {ROOT / "examples/tiny/mixed_assign.v"}\n')
    cmd = [sys.executable, '-m', 'rtlviz', 'elaborate', '--config', str(path), '--cache-dir', str(tmp_path / 'cache')]
    run = subprocess.run(cmd, capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    output = json.loads(run.stdout)
    assert output['frontend'] == 'verilog'
    assert 'mixed_assign.v:8' in output['fallback_reason']
    assert output['warnings']
    path.write_text(path.read_text().replace('frontend: auto', 'frontend: verilog') + 'display_depth: 3\n')
    explicit = subprocess.run(cmd, capture_output=True, text=True)
    assert explicit.returncode == 0, explicit.stderr
    output2 = json.loads(explicit.stdout)
    assert output2['frontend'] == 'verilog' and not output2['warnings']
    path.write_text(path.read_text().replace('display_depth: 3', 'display_depth: 1'))
    rerender = subprocess.run(cmd, capture_output=True, text=True)
    assert json.loads(rerender.stdout)['based_on_revision'] == output2['based_on_revision']
    forced = subprocess.run(cmd + ['--frontend', 'slang'], capture_output=True, text=True)
    assert forced.returncode != 0
    assert json.loads(forced.stdout)['frontend'] == 'slang'
