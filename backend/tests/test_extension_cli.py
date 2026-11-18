"""The thin extension's presentation override must not become semantic input."""

import json
import sys

from rtlviz import __main__ as cli
from rtlviz import generate as generation


def test_extension_diagram_limit_is_presentation_only(monkeypatch, tmp_path, capsys):
    monkeypatch.chdir(tmp_path)
    # Phase 3 indexes inputs before generation, so the file must exist.
    (tmp_path / 'simple.v').write_text('module simple(input a, output y); assign y = a; endmodule\n')
    calls = []

    def fake_generate(files, **kwargs):
        calls.append(kwargs)
        return {'status': 'ok', 'primary': 'simple.md', 'pages': {'simple': 'simple.md'}}, None

    monkeypatch.setattr(generation, 'generate', fake_generate)
    for limit in (30, 7):
        monkeypatch.setattr(sys, 'argv', ['rtlviz', 'gen', '--module', 'simple',
                                        '--max-diagram-nodes', str(limit), '--', 'simple.v'])
        assert cli.main() == 0
        assert json.loads(capsys.readouterr().out)['status'] == 'ok'
    assert [call['config_snapshot']['maxDiagramNodes'] for call in calls] == [30, 7]
    # config_snapshot is passed to rendering, not semantic_request/elaboration.
    semantic_options = [{k: v for k, v in call.items() if k != 'config_snapshot'} for call in calls]
    assert semantic_options[0] == semantic_options[1]


def test_extension_diagram_limit_rejects_zero_as_json(monkeypatch, tmp_path, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, 'argv', ['rtlviz', 'gen', '--max-diagram-nodes', '0'])
    assert cli.main() == 1
    response = json.loads(capsys.readouterr().out)
    assert response['status'] == 'error'
    assert response['stage'] == 'config'
    assert 'positive' in response['message']
