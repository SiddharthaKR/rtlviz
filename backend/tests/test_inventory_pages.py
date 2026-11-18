"""Page selection follows hierarchy and explicit independent split roots."""

import json
from pathlib import Path

from rtlviz.frontend import elaborate
from rtlviz.loader import load_design
from rtlviz.render import filename, render_design


TINY = Path(__file__).resolve().parents[2] / 'examples/tiny'


def test_unused_library_declarations_get_no_page_but_used_blackboxes_do(tmp_path):
    source, library = tmp_path / 'top.v', tmp_path / 'library.v'
    source.write_text('module top(input d, output q); used_box u(d,q); endmodule\n')
    library.write_text(
        'module used_box(input d, output q); endmodule\n'
        'module unused_box(input d, output q); endmodule\n')
    result = elaborate([source], top='top', frontend='verilog', stubs=[library],
                       cache_dir=tmp_path / 'cache')
    assert 'unused_box' in json.loads(result.netlist.read_text())['modules']
    design = load_design(result, top='top').to_dict()
    assert design['modules']['unused_box']['reachable'] is False
    assert design['modules']['used_box']['reachable'] is True
    out = tmp_path / 'pages'
    pages = render_design(design, out)
    assert set(pages) == {'top', 'used_box'}
    assert not (out / filename('unused_box')).exists()
    assert filename('unused_box') not in (out / 'index.md').read_text()
    assert filename('used_box') in Path(pages['top']).read_text()
    assert 'Blackbox interface' in Path(pages['used_box']).read_text()
    assert 'implementation unavailable' in Path(pages['top']).read_text()
    assert json.loads((out / 'design_ir.json').read_text()) == design


def test_split_fixture_has_one_page_per_child_parameter_set(tmp_path):
    result = elaborate([TINY / 'split_top.v', TINY / 'split_child.sv'],
                       top='split_top', frontend='verilog', cache_dir=tmp_path / 'cache',
                       split_modules={'split_child': {'frontend': 'slang'}})
    design = load_design(result, top='split_top').to_dict()
    out = tmp_path / 'pages'
    pages = render_design(design, out)
    children = {record['child_key'] for record in design['split_results']}
    signatures = {record['parent_type'] for record in design['split_results']}
    assert len(children) == 2
    assert set(pages) == {'split_top'} | children
    assert len(list(out.glob('*.md'))) == 4  # Parent, two child parameterizations, index.
    assert design['modules']['split_child']['reachable'] is False
    body = Path(pages['split_top']).read_text()
    for record in design['split_results']:
        signature = record['parent_type']
        assert design['modules'][signature]['reachable'] is True
        assert design['modules'][signature]['blackbox']
        assert design['modules'][signature]['registers'] == []
        assert not (out / filename(signature)).exists()
        assert Path(pages[record['child_key']]).name in body
    assert all(i['module'] in signatures and i['blackbox']
               for i in design['modules']['split_top']['instances'])
    assert 'blackbox' in body and 'design elaborated in parts' in body
    assert all(signature not in pages for signature in signatures)


def test_retired_pages_preserve_notes_and_are_restored_if_reachable_again(tmp_path):
    design = {'top': 'top', 'modules': {
        'top': {'name': 'top', 'instances': [{'name': 'u', 'module': 'old'}]},
        'old': {'name': 'old', 'instances': []}},
        'based_on_revision': 'rev', 'current_revision': 'rev'}
    out = tmp_path / 'pages'
    pages = render_design(design, out)
    old = Path(pages['old'])
    notes = b'<!-- MANUAL:BEGIN summary -->\r\nKeep these notes.  \r\n<!-- MANUAL:END -->'
    old.write_bytes(old.read_bytes().replace(
        b'<!-- MANUAL:BEGIN summary -->\n<!-- MANUAL:END -->', notes))
    old_bytes = old.read_bytes()
    design['modules']['top']['instances'] = []
    pages = render_design(design, out)
    assert set(pages) == {'top'}
    assert not old.exists()
    assert (out / '.retired' / old.name).read_bytes() == old_bytes
    assert json.loads((out / 'design_ir.json').read_text())['modules']['old']['reachable'] is False
    design['modules']['top']['instances'] = [{'name': 'u', 'module': 'old'}]
    pages = render_design(design, out)
    assert notes in Path(pages['old']).read_bytes()
