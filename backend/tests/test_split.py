import json
from pathlib import Path

import pytest

from rtlviz.frontend import elaborate, FrontendError, file_hash
from rtlviz.config import load_config, ConfigError

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize('primary', ['verilog', 'slang', 'auto'])
def test_split_preserves_source_parameters_blackboxes_and_provenance(tmp_path, primary):
    files = [ROOT / 'examples/tiny/split_top.v', ROOT / 'examples/tiny/split_child.sv']
    before = [file_hash(p) for p in files]
    args = dict(top='split_top', frontend=primary, cache_dir=tmp_path,
                split_modules={'split_child': {'frontend': 'slang'}})
    result = elaborate(files, **args)
    design = json.loads(result.netlist.read_text())
    cells = design['modules']['split_top']['cells']
    assert len(cells['child_a']['connections']['q']) == 12
    assert len(cells['child_default']['connections']['q']) == 8
    assert all(int(design['modules'][c['type']]['attributes']['blackbox'], 2) for c in cells.values())
    assert len(design['modules'][cells['child_a']['type']]['ports']['q']['bits']) == 12
    assert len(result.split_results) == 2  # 12-bit analysis is shared by two instances
    assert sorted(len(json.loads(Path(r['netlist']).read_text())['modules']['split_child']['ports']['q']['bits'])
                  for r in result.split_results) == [8, 12]
    assert all(r['frontend'] == 'slang' and r['via'] == 'split' for r in result.split_results)
    assert all(r['kind'] == 'unknown' and 'analyzed separately' in r['reason'] for r in result.split_results)
    assert any('design elaborated in parts' in w for w in result.warnings)
    assert [file_hash(p) for p in files] == before
    again = elaborate(files, **args)
    assert again.cache_hit and again.revision == result.revision
    assert again.split_results == result.split_results
    metadata = json.loads(result.netlist.with_suffix('.metadata.json').read_text())
    assert metadata['split_results'] == list(result.split_results)


def test_split_config_is_semantic_and_validated(tmp_path):
    path = tmp_path / 'rtlviz.yaml'
    path.write_text('split_modules:\n  split_child: {frontend: slang}\n')
    assert load_config(path)['split_modules']['split_child']['frontend'] == 'slang'
    for invalid in ('auto', 'typo'):
        path.write_text(f'split_modules:\n  split_child: {{frontend: {invalid}}}\n')
        with pytest.raises(ConfigError, match='split_modules'):
            load_config(path)


def test_missing_split_module_is_an_error(tmp_path):
    with pytest.raises(FrontendError, match='missing'):
        elaborate([ROOT / 'examples/tiny/split_top.v'], top='split_top', frontend='verilog',
                  cache_dir=tmp_path, split_modules={'missing': {'frontend': 'slang'}})


def test_dependent_defaults_and_child_body_invalidation(tmp_path):
    child = tmp_path / 'child.sv'
    child.write_text('module child #(int unsigned W=8, int unsigned N=W+1)(input logic [N-1:0] d, output logic [N-1:0] q); assign q=d; endmodule\n')
    parent = tmp_path / 'top.v'
    parent.write_text('module top(input [12:0] d, output [12:0] q); child #(.W(12)) u(d,q); endmodule\n')
    args = dict(top='top', frontend='verilog', cache_dir=tmp_path / 'cache',
                split_modules={'child': {'frontend': 'slang'}})
    first = elaborate([parent, child], **args)
    assert int(first.split_results[0]['parameters']['N'], 2) == 13
    child.write_text(child.read_text().replace('assign q=d', 'assign q=~d'))
    second = elaborate([parent, child], **args)
    assert second.revision != first.revision and not second.cache_hit
    assert second.split_results[0]['revision'] != first.split_results[0]['revision']


def test_split_width_guard_rejects_disagreement(tmp_path, monkeypatch):
    from dataclasses import replace
    from rtlviz import split
    real_elaborate = split.elaborate

    def corrupt_child(files, **kwargs):
        result = real_elaborate(files, **kwargs)
        if kwargs['top'] == 'split_child':
            data = json.loads(result.netlist.read_text())
            data['modules']['split_child']['ports']['d']['bits'].append(9999)
            bad = tmp_path / 'bad-child.json'
            bad.write_text(json.dumps(data))
            return replace(result, netlist=bad)
        return result

    monkeypatch.setattr(split, 'elaborate', corrupt_child)
    with pytest.raises(FrontendError, match='split interface width disagrees'):
        elaborate([ROOT / 'examples/tiny/split_top.v', ROOT / 'examples/tiny/split_child.sv'],
                  top='split_top', frontend='slang', cache_dir=tmp_path / 'cache',
                  split_modules={'split_child': {'frontend': 'slang'}})
