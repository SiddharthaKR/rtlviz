import json
from pathlib import Path

import pytest

from rtlviz.frontend import Elaboration, elaborate

ROOT = Path(__file__).resolve().parents[2]
TINY = ROOT / 'examples/tiny'


def inventory(result, top):
    from rtlviz import loader

    assert hasattr(loader, 'load_design'), 'Phase 2 loader API is missing'
    return json.loads(json.dumps(loader.load_design(result, top=top).to_dict()))


def test_two_stage_inventory(tmp_path):
    source = TINY / 'two_stage.sv'
    result = elaborate([source], top='two_stage', cache_dir=tmp_path)
    design = inventory(result, 'two_stage')
    module = design['modules']['two_stage']
    assert module['parameters'] == {'W': '16'}
    assert [p['name'] for p in module['ports']] == ['clk', 'rst', 'x', 'y', 'z', 'b']
    assert {p['name']: p['width'] for p in module['ports']} == {
        'clk': 1, 'rst': 1, 'x': 16, 'y': 16, 'z': 16, 'b': 33,
    }
    assert {p['src']['file'] for p in module['ports']} == {str(source)}
    assert {(r['q'], r['width'], r['clock'], r['edge'], r['reset_kind'],
             r['reset_net'], r['reset_active'], r['src']['line'])
            for r in module['registers']} == {
                ('a', 17, 'clk', 'pos', 'sync', 'rst', 1, 7),
                ('b', 33, 'clk', 'pos', 'sync', 'rst', 1, 7),
            }
    assert design['based_on_revision'] == design['current_revision'] == result.revision


def test_pid_preserves_all_elaborated_register_bits(tmp_path):
    rtl = ROOT / 'examples/pyrpl_src/pyrpl/fpga/rtl'
    files = [rtl / f'red_pitaya_{block}_block.v' for block in ('pid', 'filter', 'lpf')]
    if not all(file.is_file() for file in files):
        pytest.skip('stock PyRPL checkout is unavailable')
    top = 'red_pitaya_pid_block'
    result = elaborate(files, top=top, cache_dir=tmp_path)
    module = inventory(result, top)['modules'][top]
    assert len(module['ports']) == 13  # Hand-checked against the pinned PyRPL RTL (lines 82-96).
    ports = {p['name']: p for p in module['ports']}
    assert all(ports[name]['signed'] is True for name in ('dat_i', 'dat_o', 'diff_dat_i', 'diff_dat_o'))
    assert {'PSR', 'ISR', 'DSR', 'GAINBITS', 'DERIVATIVE', 'FILTERSTAGES',
            'FILTERSHIFTBITS', 'FILTERMINBW'} <= module['parameters'].keys()
    raw = json.loads(result.netlist.read_text())['modules'][top]['cells']
    actual = {r['id']: r['q_bits'] for r in module['registers']}
    assert actual == {k: c['connections']['Q'] for k, c in raw.items() if 'dff' in c['type']}
    assert all(r['src']['file'] == str(files[0]) for r in module['registers'])
    assert module['instances'][0]['src']['file'] == str(files[0])


@pytest.mark.parametrize('kind,reset,enabled', [
    ('$dff', None, False), ('$dffe', None, True),
    ('$adff', 'ARST', False), ('$adffe', 'ARST', True),
    ('$sdff', 'SRST', False), ('$sdffe', 'SRST', True),
])
def test_register_variants_and_q_slices(tmp_path, kind, reset, enabled):
    source = tmp_path / 'test rtl.sv'
    source.write_text('module top; endmodule\n')
    src = {'src': f'{source}:1.2-1.9'}
    nets = {'word': {'bits': [2, 3, 4], 'offset': 4, 'upto': 1, 'attributes': src},
            'tail': {'bits': [5], 'attributes': src},
            'clock': {'bits': [6]}, 'rst': {'bits': [7]}, 'en': {'bits': [8]}}
    ports = {'word': {'bits': [2, 3, 4], 'offset': 4, 'upto': 1,
                      'signed': 1, 'direction': 'output'}}
    connections = {'Q': [3, 4, 5], 'CLK': [6], 'D': [9, 10, 11]}
    params = {'CLK_POLARITY': '0'}
    if reset:
        connections[reset] = [7]
        params.update({f'{reset}_VALUE': '1x0', f'{reset}_POLARITY': '0'})
    if enabled:
        connections['EN'] = [8]
        params['EN_POLARITY'] = '0'
    path = tmp_path / 'raw.json'
    derived = '$paramod\\fifo\\DEPTH=s32\'00000100'
    path.write_text(json.dumps({'modules': {
        'top': {'ports': ports, 'netnames': nets, 'attributes': src, 'cells': {
            'ff': {'type': kind, 'parameters': params, 'connections': connections},
            'latch': {'type': '$dlatch', 'connections': {}},
            'u': {'type': derived, 'connections': {}, 'attributes': src},
        }},
        derived: {},
    }}))
    design = inventory(Elaboration(path, 'rev', False, 'verilog', path, 'verilog'), 'top')
    module = design['modules']['top']
    reg, = module['registers']
    assert (reg['q'], reg['width'], reg['clock'], reg['edge']) == ('{tail, word[4:5]}', 3, 'clock', 'neg')
    assert reg['reset_kind'] == {None: 'none', 'ARST': 'async', 'SRST': 'sync'}[reset]
    assert (reg['reset_net'], reg['reset_active'], reg['reset_value']) == (
        ('rst', 0, "3'b1x0") if reset else (None, None, None))
    assert (reg['enable'], reg['enable_active']) == (('en', 0) if enabled else (None, None))
    port, = module['ports']
    assert port['signed'] and (port['left'], port['right']) == (4, 6)
    assert port['src'] == {'file': str(source), 'line': 1, 'col': 2}
    assert any('$dlatch' in warning for warning in module['warnings'])
    assert module['instances'][0]['module'] == derived
    assert design['modules'][derived]['base_name'] == 'fifo'


def test_split_child_inventory_is_separate(tmp_path):
    result = elaborate([TINY / 'split_top.v', TINY / 'split_child.sv'],
                       top='split_top', frontend='verilog', cache_dir=tmp_path,
                       split_modules={'split_child': {'frontend': 'slang'}})
    design = inventory(result, 'split_top')
    records = design['split_results']
    assert len({r['child_key'] for r in records}) == 2
    for record in records:
        stub = design['modules'][record['parent_type']]
        child = design['modules'][record['child_key']]
        assert stub['reachable'] and child['reachable']
        assert stub['blackbox'] and stub['registers'] == []
        assert not child['blackbox'] and child['frontend'] == 'slang'
        assert child['registers'] and child['parent_type'] == record['parent_type']
        assert {p['name']: p['width'] for p in stub['ports']} == {
            p['name']: p['width'] for p in child['ports']}
        assert all(p['src']['file'] == str(TINY / 'split_child.sv') for p in stub['ports'])
    assert all(i['blackbox'] for i in design['modules']['split_top']['instances'])
    generic = design['modules']['split_child']
    assert generic['reachable'] is False
    assert generic['src']['file'] == str(TINY / 'split_child.sv')
    assert all(p['src']['file'] == str(TINY / 'split_child.sv') for p in generic['ports'])
