"""P8 behavioral tests; execution requires the existing WSL environment."""
import json
from pathlib import Path
import subprocess
import sys

import pytest
import yaml

from rtlviz.frontend import elaborate
from rtlviz.loader import load_design
from rtlviz.regmap import local_map, register_map
from rtlviz.regmap_driver import parse_drivers, driver_diff

FIXTURES = Path(__file__).parent / 'fixtures/phase8'
ROOT = Path(__file__).resolve().parents[2]


def design(tmp_path, top='register_bus', file='register_bus.v'):
    result = elaborate([FIXTURES / file], top=top, frontend='verilog', cache_dir=tmp_path / 'cache')
    return load_design(result, top=top).to_dict()


def test_local_decode_and_readonly(tmp_path):
    ir = design(tmp_path)
    report = local_map(ir['modules']['register_bus'])
    gain = next(e for e in report['entries'] if e['name'] == 'gain')
    expected = yaml.safe_load((ROOT / 'tests/golden/v2/register_bus.yaml').read_text())['gain']
    assert {k: gain[k] for k in expected} == expected
    assert (gain['offset'], gain['width'], gain['access']) == (0x10, 8, 'R/W')
    assert gain['fields'] == [{'lsb': 0, 'msb': 7}]
    assert gain['src'] and gain['evidence']
    assert any(e['offset'] == 0x14 and e['access'] == 'RO' for e in report['entries'])
    assert gain['reset'] is not None


def test_composes_bit_wiring_and_region(tmp_path):
    report = register_map(design(tmp_path, 'register_top'))
    gain = next(e for e in report['entries'] if e['name'] == 'gain')
    assert gain['instance'] == 'register_top.child'
    assert gain['address'] == 0x4010
    assert gain['address_mask'] == 0xffff
    assert gain['address_status'] == 'resolved'


def test_axi_slice_has_byte_offset_and_alias_disclosure(tmp_path):
    report = local_map(design(tmp_path, 'axi_lite', 'axi_lite.v')['modules']['axi_lite'])
    entry = next(e for e in report['entries'] if 'slv_reg0' in e['name'])
    assert entry['offset'] == 0
    assert entry['address_mask'] == 0xc
    assert entry['access'] == 'R/W'
    assert report['disclosures']  # upper/low address bits are not decoded


def test_axi_byte_enables_preserve_fields_and_driver_word_match(tmp_path):
    ir = design(tmp_path, 'axi_wstrb', 'axi_wstrb.v')
    local = local_map(ir['modules']['axi_wstrb'])
    writes = [e for e in local['entries'] if e['access'] == 'R/W']
    assert {i for e in writes for f in e['fields'] for i in range(f['lsb'], f['msb']+1)} == set(range(32))
    (tmp_path / 'driver.py').write_text('class Axi:\n    addr_base=0\n    word=IntRegister(0,bits=32)\n')
    report = register_map(ir, driver_dir=tmp_path)
    assert report['driver_diff']['matches']


def test_driver_ast_never_executes_and_reports_conflicts(tmp_path):
    (tmp_path / 'pid.py').write_text('''raise RuntimeError("must not execute")
class Base:
    addr_base = 0x4000
class Pid(Base):
    gain = IntRegister(0x10, bits=8)
    flag = BoolRegister(address=0x14, bit=3)
    other = FloatRegister(0x18, bits=16)
    unknown = IntRegister(dynamic(), bits=4)
''')
    parsed = parse_drivers(tmp_path)
    gain = next(e for e in parsed['entries'] if e['name'] == 'gain')
    assert (gain['address'], gain['width'], gain['fields']) == (0x4010, 8, [{'lsb': 0, 'msb': 7}])
    assert any('unknown' in d for d in parsed['disclosures'])
    rtl = [dict(address=0x4010, address_mask=0xffff, address_status='resolved', width=8,
                fields=[dict(lsb=0, msb=7)], name='gain', instance='top.pid'),
           dict(address=0x4014, address_mask=0xffff, address_status='resolved', width=1,
                fields=[dict(lsb=0, msb=0)], name='flag', instance='top.pid')]
    diff = driver_diff(rtl, parsed)
    assert len(diff['matches']) == 1
    assert diff['conflicts'] and diff['driver_only']


def test_dsp_address_helper_is_interpreted_from_literal_table_without_execution(tmp_path):
    (tmp_path / 'dsp.py').write_text('''raise RuntimeError("never execute drivers")
NAMES = ('pid0', 'pid1', 'pid2', 'trigger', 'iir', 'iq0', 'iq1', 'iq2')
def dsp_addr_base(name):
    try:
        index = NAMES.index(name)
    except ValueError:
        raise ValueError('not a DSP module')
    return 0x40300000 + (index << 16)
class DspModule:
    @property
    def _addr_base(self):
        return dsp_addr_base(self.name)
    set_sp = IntRegister(0x104, bits=14)
class Pid0(DspModule):
    name = 'pid0'
class Pid2(DspModule):
    name = 'pid2'
class UnknownModule(DspModule):
    name = 'not_a_module'
''')
    parsed = parse_drivers(tmp_path)
    regions = {r['name']: r['addr_base'] for r in parsed['address_functions']['dsp_addr_base']['regions']}
    assert regions['pid0'] == 0x40300000 and regions['iq2'] == 0x40370000
    entries = {e['module']: e for e in parsed['entries']}
    assert entries['Pid0']['address'] == 0x40300104
    assert entries['Pid2']['address'] == 0x40320104
    assert entries['DspModule']['address'] is None  # No invented runtime self.name.
    assert entries['UnknownModule']['address'] is None


@pytest.mark.parametrize('constructor', ['OrderedDict', 'dict'])
def test_actual_dsp_literal_table_and_intermediate_local_assignment(tmp_path, constructor):
    content = (FIXTURES / 'dsp_driver_table.py').read_text()
    if constructor == 'dict':
        content = content.replace('DSP_INPUTS = OrderedDict(', 'DSP_INPUTS = dict(')
    (tmp_path / 'dsp.py').write_text(content)
    parsed = parse_drivers(tmp_path)
    helper = parsed['address_functions']['dsp_addr_base']
    assert helper['parsed_from_ast'] and helper['verified_from_ast']
    expected = dict(pid0=0, pid1=1, pid2=2, trig=3, iir=4, iq0=5, iq1=6, iq2=7,
                    asg0=8, asg1=9, in1=10, in2=11, out1=12, out2=13, iq2_2=14, off=15)
    assert {r['name']: r['addr_base'] for r in helper['regions']} == {
        name: 0x40300000+index*0x10000 for name, index in expected.items()}
    # __init__(..., name) is a parameterized base, not 16 class instances.
    assert len(parsed['entries']) == 1
    assert parsed['entries'][0]['address'] is None
    diff = driver_diff([], parsed, bus_base=0x40000000)
    assert diff['driver_only'] == []
    assert len(diff['unverified']) == 1  # The real declaration, never routing codes.


@pytest.mark.parametrize('bus_base', [None, 0x40000000])
def test_dsp_routing_codes_never_become_register_slaves_or_missing_entries(tmp_path, bus_base):
    (tmp_path / 'dsp.py').write_text((FIXTURES / 'dsp_driver_table.py').read_text())
    parsed = parse_drivers(tmp_path)
    names = ['pid0', 'pid1', 'pid2', 'trig', 'iir', 'iq0', 'iq1', 'iq2']
    rtl = [dict(instance='top.dsp.'+name, name='set_sp', local_offset=0x104,
                address=(bus_base or 0)+0x300104+(index << 16), rtl_offset=0x300104+(index << 16),
                address_mask=0x7fffff, rtl_address_mask=0x7fffff, address_status='partial',
                width=14, fields=[dict(lsb=0, msb=13)], access='R/W')
           for index, name in enumerate(names)]
    # A parent indexed control array aliases all 16 routing codes. It cannot
    # establish that they each have a dedicated register-slave instance.
    rtl.append(dict(instance='top.dsp', name='input_select', local_offset=0,
                    address=(bus_base or 0)+0x300000, rtl_offset=0x300000,
                    address_mask=0x70ffff, rtl_address_mask=0x70ffff, address_status='partial',
                    width=4, fields=[dict(lsb=0, msb=3)], indexed_by=dict(lsb=16, msb=19)))
    diff = driver_diff(rtl, parsed, bus_base=bus_base, decoded_mask=0x7fffff)
    helper = diff['address_functions']['dsp_addr_base']
    assert {r['name']: r['rtl_instances'] for r in helper['regions']} == {
        name: ['top.dsp.'+name] for name in names}
    assert {r['name'] for r in helper['unbound_values']} == {
        'in1', 'in2', 'out1', 'out2', 'asg0', 'asg1', 'iq2_2', 'off'}
    assert len(helper['values']) == 16
    assert not diff['driver_only']
    assert len(diff['unverified']) == 1


@pytest.mark.parametrize('shadow', [
    'def OrderedDict(values):\n    return values\n',
    'OrderedDict = dynamic_factory\n',
    'from unknown_module import OrderedDict\n',
])
def test_ordered_dict_table_rebinding_is_not_treated_as_stdlib(tmp_path, shadow):
    content = (FIXTURES / 'dsp_driver_table.py').read_text().replace(
        'DSP_INPUTS = OrderedDict(', shadow+'\nDSP_INPUTS = OrderedDict(')
    (tmp_path / 'dsp.py').write_text(content)
    assert not parse_drivers(tmp_path)['address_functions']['dsp_addr_base']['verified_from_ast']


def test_ordered_dict_import_alias_is_recognized_without_execution(tmp_path):
    content = (FIXTURES / 'dsp_driver_table.py').read_text().replace(
        'from collections import OrderedDict', 'from collections import OrderedDict as OD').replace(
        'DSP_INPUTS = OrderedDict(', 'DSP_INPUTS = OD(')
    (tmp_path / 'dsp.py').write_text(content)
    helper = parse_drivers(tmp_path)['address_functions']['dsp_addr_base']
    assert helper['verified_from_ast'] and len(helper['regions']) == 16


@pytest.mark.parametrize('mutation', [
    "DSP_INPUTS['pid0'] = 1",
    "DSP_INPUTS.update({'pid0': 1})",
    "ALIAS = DSP_INPUTS\nALIAS['pid0'] = 1",
    "DSP_INPUTS |= {'pid0': 1}",
    "unknown_mutator(DSP_INPUTS)",
])
def test_mutated_dsp_table_cannot_verify_stale_addresses(tmp_path, mutation):
    content = (FIXTURES / 'dsp_driver_table.py').read_text().replace(
        '\ndef dsp_addr_base(name):', '\n'+mutation+'\n\ndef dsp_addr_base(name):')
    (tmp_path / 'dsp.py').write_text(content)
    assert not parse_drivers(tmp_path)['address_functions']['dsp_addr_base']['verified_from_ast']


def test_pyrpl_named_instances_inherit_registers_and_compare_declared_bits(tmp_path):
    import shutil
    root = tmp_path / 'pyrpl'
    shutil.copytree(FIXTURES / 'driver_package', root)
    parsed = parse_drivers(root / 'hardware_modules')
    bindings = {b['name']: b for b in parsed['instance_bindings']}
    assert list(bindings) == ['hk', 'iq0', 'iq1', 'iq2', 'pid0', 'pid1', 'pid2', 'trig', 'iir']
    names = ['pid0', 'pid1', 'pid2', 'trig', 'iir', 'iq0', 'iq1', 'iq2']
    rows = []
    def rtl(instance, offset, local, width, **extra):
        return dict(instance=instance, root_bus='addr', name='rtl_'+str(local), address=0x40000000+offset,
                    rtl_offset=offset, local_offset=local, address_mask=0x7fffff, rtl_address_mask=0x7fffff,
                    address_status='partial', access='R/W', width=width, fields=[dict(lsb=0, msb=width-1)], **extra)
    for j, name in enumerate(names):
        base = 0x300000+(j << 16)
        assert bindings[name]['addr_base'] == 0x40000000+base
        entries = {e['name']: e for e in parsed['entries'] if e.get('instance') == name}
        assert {'input', 'output_direct', 'inputfilter'} <= entries.keys()
        assert all(e['addr_base'] == 0x40000000+base for e in entries.values())
        assert bindings[name]['provenance'] == 'PyRPL naming convention, statically evaluated'
        registers = [(0x120, 32)]
        registers += ([(0x104, 14), (0x108, 24), (0x10C, 24), (0x124, 14), (0x128, 14)] if name.startswith('pid') else
                      [(0x114, 18)] if name.startswith('iq') else [(0x118, 14)] if name == 'trig' else [(0x100, 24)])
        # Deliberately unrelated RTL labels: only the address region binds.
        rows += [rtl('top.opaque_slot_'+str(j), base+offset, offset, width) for offset, width in registers]
    for offset, width in ((0, 4), (4, 2)):
        row = rtl('top.parent', 0x300000+offset, offset, width, indexed_by=dict(lsb=16, msb=19, count=16))
        row.update(address_mask=0x70ffff, rtl_address_mask=0x70ffff)
        rows.append(row)
    rows += [rtl('top.hk', offset, offset, 8) for offset in (0x30, 0x34, 0x38)]
    diff = driver_diff(rows, parsed, bus_base=0x40000000, decoded_mask=0x7fffff)
    matches = {(m['driver'].get('instance'), m['driver']['name']): m for m in diff['matches']}
    for j in range(3):
        for name in ('setpoint', 'p', 'i', 'min_voltage', 'max_voltage', 'input', 'output_direct', 'inputfilter'):
            assert ('pid'+str(j), name) in matches
        assert matches[('pid'+str(j), 'setpoint')]['driver']['rtl_instances'] == ['top.opaque_slot_'+str(j)]
    assert ('iq0', 'amplitude') in matches and ('trig', 'threshold') in matches
    assert ('hk', 'led') in matches and ('hk', 'encoded') in matches
    assert {c['driver']['name'] for c in diff['conflicts']} == {'wrong_bits'}
    assert {(e['instance'], e['name']) for e in diff['driver_only']} == {
        ('pid0', 'absent'), ('pid1', 'absent'), ('pid2', 'absent')}
    assert not diff['unverified']
    assert any(note['driver']['name'] == 'led' for note in diff['width_unspecified'])
    for filename in ('redpitaya.py', 'pyrpl_utils.py'):
        assert str((root / filename).resolve()) in parsed['manifest']


def driver_package_with_subpackage_and_factory(tmp_path, factory_extra=''):
    import shutil
    root = tmp_path / 'pyrpl'
    shutil.copytree(FIXTURES / 'driver_package', root)
    hw = root / 'hardware_modules'
    (hw / 'sub').mkdir()
    (hw / 'sub' / '__init__.py').write_text('from .clock import Clock\n')
    (hw / 'sub' / 'clock.py').write_text('from ...attributes import IntRegister\n\n\nclass Clock:\n'
                                         '    addr_base = 0x40500000\n    stamp = IntRegister(0x15c, bits=64)\n')
    (hw / 'chan.py').write_text(f'''from ..attributes import IntRegister


def make_chan(channel=0):
    offset = 0x20 if channel else 0

    class Chan:
        addr_base = 0x40200000
        level = IntRegister(offset, bits=14)

        def helper(self):
            return offset  # a nested scope's return is not the factory's
{factory_extra}
    return Chan


Chan0 = make_chan(0)
Chan1 = make_chan(1)
''')
    init = hw / '__init__.py'
    init.write_text(init.read_text() + 'from .sub import Clock\nfrom .chan import Chan0, Chan1\n')
    board = root / 'redpitaya.py'
    board.write_text(board.read_text().replace('[rp.Trig, rp.IIR]', '[rp.Trig, rp.IIR, rp.Clock, rp.Chan0, rp.Chan1]'))
    return parse_drivers(hw)


def test_subpackage_reexports_and_class_factories_name_instances_without_guessing(tmp_path):
    parsed = driver_package_with_subpackage_and_factory(tmp_path)
    bindings = [b['name'] for b in parsed['instance_bindings']]
    # Sub-package re-export binds; the factory class (__name__ 'Chan', twice)
    # is named chan0/chan1 but its registers are disclosed, not evaluated.
    assert bindings == ['hk', 'iq0', 'iq1', 'iq2', 'pid0', 'pid1', 'pid2', 'trig', 'iir', 'clock']
    assert any('class factory' in d and 'chan0' in d for d in parsed['disclosures'])
    assert any('class factory' in d and 'chan1' in d for d in parsed['disclosures'])
    assert not any(e.get('instance', '').startswith('chan') for e in parsed['entries'])
    stamp = next(e for e in parsed['entries'] if e.get('instance') == 'clock' and e['name'] == 'stamp')
    assert stamp['address'] == 0x4050015c and stamp['fields'] == [{'lsb': 0, 'msb': 63}]


def test_factory_that_renames_its_class_is_not_named(tmp_path):
    parsed = driver_package_with_subpackage_and_factory(tmp_path, "    Chan.__name__ = 'Other'\n")
    assert parsed['instance_bindings'] == []
    assert any('driver instance binding unavailable' in d for d in parsed['disclosures'])


@pytest.mark.parametrize('high_word', [True, False])
def test_wide_driver_value_spans_consecutive_bus_words_only_with_evidence(tmp_path, high_word):
    parsed = driver_package_with_subpackage_and_factory(tmp_path)

    def row(offset, name):
        return dict(instance='top.clock', root_bus='addr', name=name, address=offset, rtl_offset=offset,
                    address_mask=0x7fffff, rtl_address_mask=0x7fffff, address_status='resolved',
                    access='RO', width=32, fields=[dict(lsb=0, msb=31)], read_fields=None)
    rows = [row(0x10015c, 'count[31:0]')] + ([row(0x100160, 'count[63:32]')] if high_word else [])
    diff = driver_diff(rows, parsed, bus_base=0x40400000, decoded_mask=0x7fffff, word_bits=32)
    stamp = [m for m in diff['matches'] if m['driver']['name'] == 'stamp']
    conflict = [c for c in diff['conflicts'] if c['driver']['name'] == 'stamp']
    if high_word:
        assert len(stamp) == 1 and [r['name'] for r in stamp[0]['rtl']] == ['count[31:0]', 'count[63:32]']
        assert 'consecutive 32-bit bus words' in stamp[0]['field_evidence']
    else:
        assert not stamp and len(conflict) == 1
    # Without a known bus word width, a wide value is never split.
    assert not [m for m in driver_diff(rows, parsed, bus_base=0x40400000, decoded_mask=0x7fffff)['matches']
                if m['driver']['name'] == 'stamp']


@pytest.mark.parametrize('frontend', ['slang', 'verilog'])
def test_registered_default_read_arm_resolves_child_readback(tmp_path, frontend):
    # Parent read data is registered; its own registers occupy explicit case
    # arms and the default arm selects a child's read data by a region index.
    # The child's register is readable only once its exact local offset is
    # applied to the parent's case; it must compose as R/W, not WO.
    result = elaborate([FIXTURES / 'registered_default_read.v'], top='rd_top', frontend=frontend,
                       cache_dir=tmp_path / 'cache')
    report = register_map(load_design(result, top='rd_top').to_dict())
    gains = sorted((e['instance'], e['address'], e['access']) for e in report['entries'] if e['name'] == 'gain')
    assert gains == [(f'rd_top.i_hub.g[{j}].i_leaf', 0x100104 + (j << 16), 'R/W') for j in range(4)], gains
    mode = next(e for e in report['entries'] if e['name'] == 'mode')
    assert (mode['address'], mode['access']) == (0x100000, 'R/W')


@pytest.mark.parametrize('changed', ['naming', 'class_list'])
def test_pyrpl_instance_shape_changes_disclose_and_do_not_guess(tmp_path, changed):
    import shutil
    root = tmp_path / 'pyrpl'
    shutil.copytree(FIXTURES / 'driver_package', root)
    path = root / ('pyrpl_utils.py' if changed == 'naming' else 'redpitaya.py')
    content = path.read_text()
    content = (content.replace('return final_names', 'return sorted(final_names)') if changed == 'naming' else
               content.replace('[rp.Pid]*3', '[item for item in runtime_classes()]'))
    path.write_text(content)
    parsed = parse_drivers(root / 'hardware_modules')
    assert not parsed['instance_bindings']
    assert all('instance' not in entry for entry in parsed['entries'])
    assert any('driver instance binding unavailable' in item for item in parsed['disclosures'])


@pytest.mark.parametrize('constructor, resolved', [
    ('    def __init__(self, rp, name):\n        super().__init__(rp, name)\n', True),
    ('    def __init__(self, *args, **kwargs):\n        super().__init__(*args, **kwargs)\n', True),
    ('    def __init__(self, rp, name):\n        pass\n', False),
    ('    def __init__(self, rp, name):\n        return\n        super().__init__(rp, name)\n', False),
    ('    def __init__(self, rp, name):\n        self.addr_base = dsp_addr_base(rp)\n', False),
    ("    def __init__(self, *args, **kwargs):\n        kwargs['name'] = 'iq0'\n        super().__init__(*args, **kwargs)\n", False),
])
def test_pyrpl_constructor_name_flow_must_reach_inherited_base(tmp_path, constructor, resolved):
    import shutil
    root = tmp_path / 'pyrpl'
    shutil.copytree(FIXTURES / 'driver_package', root)
    path = root / 'hardware_modules/drivers.py'
    path.write_text(path.read_text().replace('class Pid(FilterModule):\n', 'class Pid(FilterModule):\n'+constructor))
    parsed = parse_drivers(root / 'hardware_modules')
    rows = [e for e in parsed['entries'] if e.get('instance') == 'pid0' and e['name'] == 'setpoint']
    assert len(rows) == 1
    assert rows[0]['address'] == (0x40300104 if resolved else None)


def test_v2_optin_config_and_cli_pages(tmp_path):
    cfg = tmp_path / 'rtlviz.yaml'
    cfg.write_text('top: register_top\nfiles: [' + str(FIXTURES / 'register_bus.v') + ']\nregmap: {}\n')
    command = [sys.executable, '-m', 'rtlviz', 'regmap', '--config', str(cfg),
               '--out', str(tmp_path / 'pages'), '--cache-dir', str(tmp_path / 'cache')]
    run = subprocess.run(command, text=True, capture_output=True)
    assert run.returncode == 0, run.stderr
    output = json.loads(run.stdout)
    assert output['status'] == 'ok' and output['regmap']['entries']
    assert Path(output['page']).is_file()
    gen = subprocess.run([sys.executable, '-m', 'rtlviz', 'gen', '--config', str(cfg),
                          '--regmap', '--bus-base', '0x40000000', '--out', str(tmp_path / 'pages'),
                          '--cache-dir', str(tmp_path / 'cache')], text=True, capture_output=True)
    assert gen.returncode == 0, gen.stderr
    pages = json.loads(gen.stdout)['pages']
    assert any('GEN:BEGIN regmap' in Path(p).read_text() for p in pages.values())
    assert json.loads(gen.stdout)['regmap']['bus_base'] == 0x40000000
    assert 'User-supplied assumption' in Path(json.loads(gen.stdout)['page']).read_text()


@pytest.mark.parametrize('frontend', ['slang', 'verilog'])
def test_real_pid_decode_when_available(tmp_path, frontend):
    rtl = ROOT / 'examples/pyrpl_src/pyrpl/fpga/rtl'
    if not (rtl / 'red_pitaya_pid_block.v').exists():
        pytest.skip('real PyRPL sources exist only in WSL')
    files = [rtl / n for n in ('red_pitaya_pid_block.v', 'red_pitaya_filter_block.v', 'red_pitaya_lpf_block.v')]
    result = elaborate(files, top='red_pitaya_pid_block', frontend=frontend, cache_dir=tmp_path / 'cache')
    ir = load_design(result, top='red_pitaya_pid_block').to_dict()
    report = local_map(ir['modules'][ir['top']])
    assert_pid_map(report)


def assert_pid_map(report):
    # Reviewer-provided upstream ground truth, default module parameters.
    expected = {
        (0x100, 'set_ival'): ('WO', 16, [(0, 15)]),
        (0x100, 'int_shr'): ('RO', 16, [(0, 15)]),
        (0x104, 'set_sp'): ('R/W', 14, [(0, 13)]),
        (0x108, 'set_kp'): ('R/W', 24, [(0, 23)]),
        (0x10c, 'set_ki'): ('R/W', 24, [(0, 23)]),
        (0x110, 'set_kd'): ('R/W', 24, [(0, 23)]),
        (0x120, 'set_filter'): ('R/W', 32, [(0, 31)]),
        (0x124, 'out_min'): ('R/W', 14, [(0, 13)]),
        (0x128, 'out_max'): ('R/W', 14, [(0, 13)]),
        (0x12c, '{enable_differential_mode, pause_pid_on_sync}'): ('R/W', 4, [(0, 2), (3, 3)]),
    }
    constants = {0x200: ('PSR', 12), 0x204: ('ISR', 32), 0x208: ('DSR', 10),
                 0x20c: ('GAINBITS', 24), 0x220: ('FILTERSTAGES', 4),
                 0x224: ('FILTERSHIFTBITS', 5), 0x228: ('FILTERMINBW', 10)}
    for offset, (name, _) in constants.items():
        expected[offset, name] = 'RO', 32, [(0, 31)]
    actual = {(e['offset'], e['name']): (e['access'], e['width'],
              [(f['lsb'], f['msb']) for f in e['fields']]) for e in report['entries']}
    assert len(report['entries']) == len(expected), report
    assert actual == expected
    for offset, (name, value) in constants.items():
        assert next(e for e in report['entries'] if e['offset'] == offset)['value'] == value
    combo = next(e for e in report['entries'] if e['offset'] == 0x12c)
    assert [f['name'] for f in combo['fields']] == ['pause_pid_on_sync', 'enable_differential_mode']
    readback = next(e for e in report['entries'] if e['name'] == 'int_shr')
    assert readback['bus_width'] == 32 and len(readback['read_copies']) == 16


@pytest.mark.parametrize('frontend', ['verilog', 'slang'])
def test_pid_map_self_contained_exact(tmp_path, frontend):
    result = elaborate([FIXTURES / 'pid_map.v'], top='pid_map', frontend=frontend, cache_dir=tmp_path / 'cache')
    ir = load_design(result, top='pid_map').to_dict()
    assert_pid_map(local_map(ir['modules']['pid_map']))


@pytest.mark.parametrize('frontend', ['slang', 'verilog'])
def test_readback_symbolic_label_with_sliced_case_and_ack_assignment(tmp_path, frontend):
    result = elaborate([FIXTURES / 'labeled_read.v'], top='labeled_read', frontend=frontend,
                       cache_dir=tmp_path / 'cache')
    ir = load_design(result, top='labeled_read').to_dict()
    entries = local_map(ir['modules']['labeled_read'])['entries']
    assert [(e['offset'], e['name'], e['value']) for e in entries] == [(2, 'PSR', 12)]


@pytest.mark.parametrize('frontend', ['slang', 'verilog'])
def test_indexed_register_array_records_index_without_inventing_entries(tmp_path, frontend):
    result = elaborate([FIXTURES / 'indexed_regs.v'], top='indexed_regs', frontend=frontend,
                       cache_dir=tmp_path / 'cache')
    m = load_design(result, top='indexed_regs').to_dict()['modules']['indexed_regs']
    report = local_map(m)
    entry = next((e for e in report['entries'] if e['name'] == 'input_select'), None)
    # Keep the acceptance strict, but export the actual representation on a
    # failure instead of losing it behind an abbreviated StopIteration local.
    assert entry is not None, dict(report=report, ports=m['ports'], registers=m['registers'],
                                  memories=m.get('memories'), cells=m['cells'])
    assert (entry['offset'], entry['width'], entry['access']) == (0, 4, 'R/W')
    assert entry['indexed_by']['signal'] == 'addr[19:16]'
    assert entry['indexed_by']['count'] == entry['indexed_by']['index_cardinality'] == 16


def test_real_pyrpl_composed_driver_report_when_available(tmp_path):
    from rtlviz.config import load_config, resolve_files
    cfg = ROOT / 'examples/pyrpl.yaml'
    driver_dir = ROOT / 'examples/pyrpl_src/pyrpl/hardware_modules'
    if not driver_dir.is_dir() or not (ROOT / 'examples/pyrpl_src/pyrpl/fpga/rtl/red_pitaya_top.v').exists():
        pytest.skip('real PyRPL sources exist only in WSL')
    config = load_config(cfg)
    result = elaborate(resolve_files(cfg, config['files']), top=config['top'],
                       frontend=config['frontend'], split_modules=config['split_modules'],
                       stubs=resolve_files(cfg, config['stubs']),
                       include_dirs=[cfg.parent / p for p in config['include_dirs']],
                       xilinx=True, timeout=config['timeout'], cache_dir=tmp_path / 'cache')
    ir = load_design(result, top=config['top']).to_dict()
    ir['config_snapshot'] = dict(config, files=list(map(str, resolve_files(cfg, config['files']))),
                                 include_dirs=[str(cfg.parent / p) for p in config['include_dirs']])
    report = register_map(ir, driver_dir=driver_dir, bus_base=0x40000000)
    assert any(e['address'] is not None for e in report['entries']), report['disclosures']
    assert any(e['name'] == 'set_sp' and e['address'] == 0x40300104 and '[0]' in e['instance'] and
               e['instance'].endswith('.i_pid') and
               ir['modules'][e['module']]['base_name'] == 'red_pitaya_pid_block' for e in report['entries']), report['disclosures']
    for module, region in (('red_pitaya_asg', 0x40200000), ('red_pitaya_scope', 0x40100000),
                           ('red_pitaya_hk', 0x40000000), ('red_pitaya_ams', 0x40400000)):
        assert any(e['address'] is not None and region <= e['address'] < region+0x100000 and
                   ir['modules'][e['module']]['base_name'] == module for e in report['entries']), (module, report['disclosures'])
    assert report['driver_diff']['matches'], report['driver_diff']
    helper = report['driver_diff']['address_functions']['dsp_addr_base']
    assert helper['verified_from_ast']
    assert any(r['name'] == 'pid0' and r['addr_base'] == 0x40300000 for r in helper['regions'])
    diff = report['driver_diff']
    for j in range(3):
        for name, offset, rtl_name in (('setpoint', 0x104, 'set_sp'), ('p', 0x108, 'set_kp'),
                                       ('i', 0x10C, 'set_ki'), ('min_voltage', 0x124, 'out_min'),
                                       ('max_voltage', 0x128, 'out_max')):
            matches = [m for m in diff['matches'] if m['driver']['module'] == 'Pid'
                       and m['driver'].get('instance') == 'pid'+str(j) and m['driver']['name'] == name]
            assert len(matches) == 1, (j, name, diff['unverified'], diff['conflicts'], diff['disclosures'])
            match = matches[0]
            assert match['driver']['address'] == 0x40300000+(j << 16)+offset
            assert any(r['name'] == rtl_name and r['address'] == match['driver']['address']
                       and '['+str(j)+']' in r['instance'] and r['instance'].endswith('.i_pid') for r in match['rtl'])
    for module in ('Iq', 'Trig'):
        assert any(m['driver']['module'] == module and m['driver']['name'] not in
                   {'input', 'output_direct', 'inputfilter', '_sync', '_paused', 'paused'} for m in diff['matches']), module
    # Reviewer ground truth (upstream RTL read by hand):
    # - PID registers are read back through the dsp default arm
    #   module_rdata[sys_addr[19:16]] and the top word select: R/W, not WO.
    for j in range(3):
        sp = [e for e in report['entries'] if e['name'] == 'set_sp' and e['instance'].endswith(f'genblk2[{j}].i_pid')]
        assert len(sp) == 1 and sp[0]['access'] == 'R/W' and sp[0]['address'] == 0x40300104 + (j << 16), sp
    # - Every class in RedPitaya.cls_modules is bound to its instance names,
    #   including the sub-package IIR; factory-produced Asg0/Asg1 are named
    #   but disclosed rather than evaluated.
    bound = {b['name'] for b in diff['instance_bindings']}
    assert {'hk', 'ams', 'scope', 'sampler', 'pwm0', 'pwm1', 'iq0', 'iq1', 'iq2',
            'pid0', 'pid1', 'pid2', 'trig', 'iir'} <= bound and not {'asg0', 'asg1'} & bound
    assert any('class factory' in d and 'asg0' in d for d in diff['disclosures'])
    # - 64-bit timestamps span two consecutive 32-bit bus words.
    stamp = [m for m in diff['matches'] if m['driver'].get('instance') == 'trig'
             and m['driver']['name'] == 'current_timestamp']
    assert len(stamp) == 1 and {r['name'] for r in stamp[0]['rtl']} == {'ctr_value[31:0]', 'ctr_value[63:32]'}
    # - scope 0x0 bit 1 (adc_rst_do) is a write-1 pulse with no stored or
    #   readable bit; the driver's readable BoolRegister there is a real conflict.
    assert any(c['driver'].get('instance') == 'scope' and c['driver']['name'] == '_reset_writestate_machine'
               for c in diff['conflicts'])
    # Unmatched evidence stays visible (RTL-only registers, unresolved PWM split).
    assert diff['rtl_only'] and any(u['driver']['module'] == 'Pwm' for u in diff['unverified'])
    assert not any(c['driver'].get('width_explicit') is False for c in diff['conflicts'])
    # Mismatches are evidence, not suppressed or an assumption of driver truth.
    assert {'matches', 'conflicts', 'rtl_only', 'driver_only', 'unverified'} <= report['driver_diff'].keys()
    assert all(r['classification'] in {'matched', 'not a register slave', 'unsupported pattern'}
               and r['reason'] for r in report['module_audit'])
    assert any(r['classification'] == 'not a register slave' and 'filter_block' in r['module']
               for r in report['module_audit'])
    assert not any('No supported address-bus convention found.' in d for d in report['disclosures'])
    (tmp_path / 'regmap-with-module-audit.json').write_text(json.dumps(report, indent=2) + '\n')


@pytest.mark.parametrize('frontend', ['slang', 'verilog'])
def test_actual_onehot_and_dsp_region_topology_with_explicit_base(tmp_path, frontend):
    result = elaborate([FIXTURES / 'pyrpl_regions.v'], top='pyrpl_regions', frontend=frontend,
                       cache_dir=tmp_path / 'cache')
    ir = load_design(result, top='pyrpl_regions').to_dict()
    relative = register_map(ir)
    pid0 = next(e for e in relative['entries'] if e['name'] == 'set_sp' and 'pids[0]' in e['instance'])
    assert pid0['rtl_offset'] == pid0['address'] == 0x300104
    assert pid0['rtl_address_mask'] == relative['rtl_decoded_mask'] == 0x7fffff
    absolute = register_map(ir, bus_base=0x40000000)
    assert len([e for e in absolute['entries'] if e['name'] == 'set_sp']) == 7
    for e in absolute['entries']:
        if e['name'] != 'set_sp':
            continue
        if 'pids[' in e['instance']:
            j = int(e['instance'].split('pids[')[1].split(']')[0])
            assert e['address'] == 0x40300104 + (j << 16)
        else:
            name = e['instance'].rsplit('.', 1)[-1]
            region = {'i_hk': 0, 'i_scope': 1, 'i_asg': 2, 'i_ams': 4}[name]
            assert e['address'] == 0x40000104 + (region << 20)
        assert e['access'] == 'R/W', e
        assert e['address_status'] == 'partial'  # Base does not remove RTL high-bit aliases.
    assert relative['semantic_hash'] != absolute['semantic_hash']
    assert absolute['assumptions'] == [dict(kind='user', setting='regmap.bus_base', value=0x40000000)]


def test_review_ir_split_response_memory_has_exact_index_and_access():
    ir = json.loads((FIXTURES / 'review-indexed_regs-verilog.ir.json').read_text())
    report = local_map(ir['modules']['indexed_regs'])
    entry = next(e for e in report['entries'] if e['name'] == 'input_select')
    assert (entry['offset'], entry['width'], entry['access'], entry['fields']) == (
        0, 4, 'R/W', [dict(lsb=0, msb=3)])
    assert entry['indexed_by']['signal'] == 'addr[19:16]'
    assert entry['indexed_by']['count'] == entry['indexed_by']['index_cardinality'] == 16
    assert len([e for e in report['entries'] if e['name'] == 'input_select']) == 1


def test_review_ir_split_responses_compose_all_seven_regions():
    ir = json.loads((FIXTURES / 'review-pyrpl_regions-verilog.ir.json').read_text())
    report = register_map(ir, bus_base=0x40000000)
    actual = {e['instance']: (e['address'], e['access'], e['local_access'])
              for e in report['entries'] if e['name'] == 'set_sp'}
    expected = {f'pyrpl_regions.i_{name}': (0x40000104+(index << 20), 'R/W', 'R/W')
                for name, index in (('hk', 0), ('scope', 1), ('asg', 2), ('ams', 4))}
    expected.update({f'pyrpl_regions.i_dsp.pids[{j}].i_pid': (
        0x40300104+(j << 16), 'R/W', 'R/W') for j in range(3)})
    assert actual == expected


@pytest.mark.parametrize('unsupported_capture', ['different_clock', 'write_capture'])
def test_split_response_never_combines_different_clocks_or_write_capture(unsupported_capture):
    ir = json.loads((FIXTURES / 'review-pyrpl_regions-verilog.ir.json').read_text())
    module = next(m for m in ir['modules'].values() if m['base_name'] == 'region_leaf')
    responses = [cell for cell in module['cells'].values() if cell['type'] in ('$sdffce', '$dffe')
                 and len(cell['connections']['Q']) == 18]
    assert len(responses) == 1  # The supplied separate zero-padding response.
    if unsupported_capture == 'different_clock':
        responses[0]['connections']['CLK'] = [100000]
    else:
        responses[0]['connections']['EN'] = next(p['bits'] for p in module['ports'] if p['name'] == 'wen')
    entry = next(e for e in local_map(module)['entries'] if e['name'] == 'set_sp')
    assert entry['access'] == 'WO'


def minimal_ir(*, gate='$and', transformed=False):
    """A small normalized IR fixture independent of Yosys and real PyRPL."""
    def port(name, bits, direction='input'):
        return dict(name=name, bits=bits, direction=direction, width=len(bits), left=len(bits)-1, right=0)
    def cell(kind, connections, outputs=('Y',), parameters=None):
        return dict(type=kind, connections=connections, parameters=parameters or {},
                    directions={p: 'output' if p in outputs else 'input' for p in connections})
    module = dict(name='tiny', base_name='tiny', connectivity_available=True,
                  ports=[port('addr', [1, 2, 3, 4]), port('wen', [5]),
                         port('wdata', [6, 7]), port('rdata', [8, 9], 'output')],
                  nets={'gain': dict(bits=[8, 9])}, instances=[],
                  registers=[dict(id='storage', q='gain', q_bits=[8, 9], width=2,
                                  reset_value="2'b00", src=None)],
                  cells={'eq': cell('$eq', dict(A=[1, 2, 3, 4], B=['0', '1', '0', '0'], Y=[10])),
                         'gate': cell(gate, dict(A=[10], B=[5], Y=[11])),
                         'storage': cell('$dffe', dict(D=[12, 13] if transformed else [6, 7],
                                                      Q=[8, 9], EN=[11], CLK=[14]),
                                         outputs=('Q',), parameters={'EN_POLARITY': '1'}),
                         'math': cell('$add', dict(A=[6, 7], B=['1', '0'], Y=[12, 13]))})
    return dict(top='tiny', modules={'tiny': module}, based_on_revision='test', current_revision='test')


def test_no_invented_write_for_or_enable_or_arithmetic():
    assert not local_map(minimal_ir(gate='$or')['modules']['tiny'])['entries']
    assert not local_map(minimal_ir(transformed=True)['modules']['tiny'])['entries']


def test_exact_slang_make_patterns_enable_and_x_default_data_chain():
    from rtlviz.regmap import Decode
    m = json.loads((FIXTURES / 'slang_make_patterns.ir.json').read_text())['modules']['slang_pid_write']
    d = Decode(m)
    # Without the reset assumption these $ne clauses are genuine disjunctions.
    assert d.condition([400], 1) is None
    assert d.reset_terms(m['cells']['$storage']) == {3: 1}
    enable = d.condition([400], 1)
    assert enable[2] == 1
    assert sum(enable[b] << i for i, b in enumerate(range(10, 26))) == 0x104
    result = local_map(m)
    assert [(e['offset'], e['name'], e['access'], e['width'], e['fields']) for e in result['entries']] == [
        (0x104, 'set_sp', 'R/W', 14, [dict(lsb=0, msb=13)])]
    assert any(c['signal'] == 'wen' and c['value'] == 1 for c in result['entries'][0]['conditions'])
    assert len([message for message in result['disclosures'] if 'branches omitted;' in message]) == 1
    assert not any('branch predicate' in message for message in result['disclosures'])


@pytest.mark.parametrize('shape', ['enable_mux', 'data_mux', 'packed_compare',
                                  'wide_logic_and', 'wide_inverted_condition', 'sign_extended_boolean',
                                  'mixed_signed_constant'])
def test_write_conjunction_survives_mux_and_packed_boolean_compare(shape):
    m = minimal_ir()['modules']['tiny']
    if shape == 'packed_compare':
        m['cells']['gate'].update(type='$eq', connections=dict(A=[10, 5], B=['1', '1'], Y=[11]))
    elif shape == 'mixed_signed_constant':
        m['cells']['eq']['connections']['B'] += ['0'] * 28
        m['cells']['eq']['parameters'].update(A_SIGNED='0', B_SIGNED='1')
    elif shape == 'wide_logic_and':
        m['cells']['gate'].update(type='$logic_and', connections=dict(A=[10]+['0']*31, B=[5]+['0']*31, Y=[11]))
    elif shape == 'sign_extended_boolean':
        m['cells']['gate'].update(type='$logic_and', connections=dict(A=[10]*32, B=[5]*32, Y=[11]))
    elif shape == 'wide_inverted_condition':
        m['cells']['wide_not'] = dict(type='$logic_not', parameters={},
            connections=dict(A=[5]+['0']*31, Y=[22]), directions=dict(A='input', Y='output'))
        m['cells']['gate'].update(type='$mux', connections=dict(A=['0'], B=[10], S=[22], Y=[11]),
                                 directions=dict(A='input', B='input', S='input', Y='output'))
        # Loading is on the false branch of !(zero_extended_wen).
        m['cells']['gate']['connections'].update(A=[10], B=['0'])
    else:
        m['cells']['gate'].update(type='$mux', connections=dict(A=['0'], B=[5], S=[10], Y=[11]),
                                 directions=dict(A='input', B='input', S='input', Y='output'))
    if shape == 'data_mux':
        m['cells']['load'] = dict(type='$mux', parameters={},
            connections=dict(A=[8, 9], B=[6, 7], S=[11], Y=[20, 21]),
            directions=dict(A='input', B='input', S='input', Y='output'))
        m['cells']['storage']['type'] = '$dff'
        m['cells']['storage']['connections'].pop('EN')
        m['cells']['storage']['connections']['D'] = [20, 21]
    entry = next(e for e in local_map(m)['entries'] if e['name'] == 'gain')
    assert (entry['offset'], entry['width'], entry['access']) == (2, 2, 'R/W')


def test_compact_sign_extended_named_wire_and_composite_fields():
    from rtlviz.regmap import Decode
    m = minimal_ir()['modules']['tiny']
    m['nets'].update(int_shr=dict(bits=[70, 71]), int_reg=dict(bits=list(range(60, 72))))
    d = Decode(m)
    assert d.signal_name([70, 71, 71, 71]) == 'int_shr'
    del m['nets']['int_shr']
    assert Decode(m).signal_name([70, 71, 71, 71]) == 'int_reg[11:10] (sign-extended)'
    m['nets'].update(pause=dict(bits=[80, 81, 82]), mode=dict(bits=[83]))
    m['registers'].extend([dict(id='pause', q='pause', q_bits=[80, 81, 82]),
                            dict(id='mode', q='mode', q_bits=[83])])
    d = Decode(m)
    assert d.signal_name([80, 81, 82, 83, '0', '0']) == '{mode, pause}'
    assert d.source_fields([80, 81, 82, 83, '0', '0'], [0, 1, 2, 3]) == [
        dict(name='pause', lsb=0, msb=2), dict(name='mode', lsb=3, msb=3)]


def test_named_read_wire_merges_frontend_storage_slices():
    from rtlviz.regmap import Decode
    m = minimal_ir()['modules']['tiny']
    m['nets'].update(int_shr=dict(bits=list(range(70, 86))),
                     int_reg=dict(bits=list(range(38, 86))))
    m['registers'].extend([dict(id='low', q_bits=list(range(38, 85))),
                           dict(id='sign', q_bits=[85])])
    bits = list(range(70, 86)) + [85]*16
    assert Decode(m).source_fields(bits, list(range(16))) == [dict(lsb=0, msb=15)]


@pytest.mark.parametrize('cell_width', [14, 32])
def test_packed_read_preserves_projection_and_last_partial_word(cell_width):
    from rtlviz.regmap import Decode
    from rtlviz.regmap_select import read_branches
    m = minimal_ir()['modules']['tiny']
    source = list(range(100, 242))  # Four full words, then 14 retained lanes.
    m['cells']['packed'] = dict(type='$shiftx', parameters={},
        connections=dict(A=source, B=['0']*5+[1, 2, 3], Y=list(range(500, 500+cell_width))),
        directions=dict(A='input', B='input', Y='output'))
    observed = list(range(500, 514)) + ['0']*18
    routes = list(read_branches(Decode(m), observed, {}))
    selected = [(data, terms) for data, terms, _ in routes if terms == {1: 0, 2: 0, 3: 1}]
    assert selected == [(source[128:142]+['0']*18, {1: 0, 2: 0, 3: 1})]
    # A missing *observed* lane cannot be filled from the padded endpoint.
    m['cells']['packed']['connections']['A'] = source[:-1]
    assert not any(terms == {1: 0, 2: 0, 3: 1} for _, terms, _ in
                   read_branches(Decode(m), observed, {}))


def test_dsp_address_helper_local_table_is_a_verified_ast_domain(tmp_path):
    (tmp_path / 'dsp.py').write_text('''raise RuntimeError("never execute drivers")
def dsp_addr_base(name):
    module_names = ['pid0', 'pid1', 'pid2', 'trigger', 'iir', 'iq0', 'iq1', 'iq2']
    return 0x40300000 + (module_names.index(name) << 16)
''')
    helper = parse_drivers(tmp_path)['address_functions']['dsp_addr_base']
    assert helper['verified_from_ast']
    assert helper['regions'] == [dict(name=name, addr_base=0x40300000+(index << 16))
                                for name, index in sorted((name, index) for index, name in enumerate(
                                    ['pid0', 'pid1', 'pid2', 'trigger', 'iir', 'iq0', 'iq1', 'iq2']))]


@pytest.mark.parametrize('kind', ['$shiftx', '$shr'])
def test_packed_read_never_reinterprets_a_negative_signed_shift(kind):
    from rtlviz.regmap import Decode
    from rtlviz.regmap_select import read_branches
    m = minimal_ir()['modules']['tiny']
    m['cells']['packed'] = dict(type=kind, parameters=dict(B_SIGNED='1'),
        connections=dict(A=list(range(100, 260)), B=['0']*5+[1, 2, 3], Y=list(range(500, 532))),
        directions=dict(A='input', B='input', Y='output'))
    routes = list(read_branches(Decode(m), list(range(500, 532)), {}))
    assert routes
    assert not any(terms.get(3) == 1 for _, terms, _ in routes)


@pytest.mark.parametrize('kind', ['$add', '$sub'])
def test_packed_index_zero_identity_keeps_width_and_signedness(kind):
    from rtlviz.regmap import Decode
    from rtlviz.regmap_select import index_terms
    m = minimal_ir()['modules']['tiny']
    cell = dict(type=kind, parameters=dict(A_SIGNED='1', B_SIGNED='1'),
        connections=dict(A=[1, 2], B=['0']*4, Y=list(range(60, 64))),
        directions=dict(A='input', B='input', Y='output'))
    m['cells']['index_identity'] = cell
    assert index_terms(Decode(m), list(range(60, 64)), 14) == {1: 0, 2: 1}
    cell['parameters']['B_SIGNED'] = '0'  # Mixed signed arithmetic zero-extends.
    assert index_terms(Decode(m), list(range(60, 64)), 14) is None
    assert index_terms(Decode(m), list(range(60, 64)), 2) == {1: 0, 2: 1}
    cell['connections']['B'][0] = '1'
    assert index_terms(Decode(m), list(range(60, 64)), 2) is None


@pytest.mark.parametrize('signed', [False, True])
def test_wide_bitwise_not_extends_operand_before_boolean_truth(signed):
    from rtlviz.regmap import Decode
    m = minimal_ir()['modules']['tiny']
    m['cells']['wide_not'] = dict(type='$not', parameters=dict(A_SIGNED=str(int(signed))),
        connections=dict(A=[5], Y=list(range(60, 92))), directions=dict(A='input', Y='output'))
    d = Decode(m)
    if signed:
        assert d.condition(list(range(60, 92)), 1) == {5: 0}
    else:
        assert d.known([91]) == 1
        assert d.condition(list(range(60, 92)), 1) == {}
        assert d.condition(list(range(60, 92)), 0) is None


@pytest.mark.parametrize('write_capture', [False, True])
def test_ps_bus_regions_use_opaque_ren_and_parent_read_mux(tmp_path, write_capture):
    child = minimal_ir()['modules']['tiny']
    child['ports'].append(dict(name='ren', bits=[34], direction='input', width=1, left=0, right=0))
    def cell(kind, connections, outputs):
        return dict(type=kind, parameters={}, connections=connections,
                    directions={p: 'output' if p in outputs else 'input' for p in connections})
    address = [1, 2, 3, 4, 20, 21, 22, 23]
    parent = dict(name='top', base_name='top', ports=[], registers=[], connectivity_available=True,
        nets=dict(sys_addr=dict(bits=address), sys_wen=dict(bits=[5]), sys_ren=dict(bits=[6]), sys_rdata=dict(bits=[50, 51])),
        cells=dict(ps=cell('ps', dict(ADDR=address, WEN=[5], REN=[6], RDATA=[50, 51]), ('ADDR', 'WEN', 'REN')),
                   select=cell('$eq', dict(A=address[4:], B=['0', '0', '1', '0'], Y=[29]), ('Y',)),
                   wen=cell('$and', dict(A=[5], B=[29], Y=[30]), ('Y',)),
                   read=cell('$mux', dict(A=['0', '0'], B=[8, 9], S=[29], Y=[50, 51]), ('Y',)),
                   slave=cell('tiny', dict(addr=address[:4], wen=[30], ren=[6], wdata=[40, 41], rdata=[8, 9]), ('rdata',))),
        instances=[dict(name='ps', module='ps', blackbox=True, connections={}),
                   dict(name='slave', module='tiny', blackbox=False,
                        connections=dict(addr=address[:4], wen=[30], ren=[6], wdata=[40, 41], rdata=[8, 9]))])
    ps = dict(name='ps', base_name='ps', ports=[], cells={}, registers=[], instances=[], nets={}, blackbox=True)
    if write_capture:
        parent['cells']['capture'] = cell('$dffe', dict(D=[50, 51], Q=[60, 61], CLK=[70], EN=[30]), ('Q',))
        parent['nets']['sys_rdata']['bits'] = [60, 61]
        parent['cells']['ps']['connections']['RDATA'] = [60, 61]
    (tmp_path / 'driver.py').write_text('class Tiny:\n    addr_base=0x40\n    gain=IntRegister(2,bits=2)\n')
    report = register_map(dict(top='top', modules=dict(top=parent, tiny=child, ps=ps)), driver_dir=tmp_path)
    entry = next(e for e in report['entries'] if e['name'] == 'gain')
    assert (entry['address'], entry['address_mask'], entry['write_address']) == (0x42, 0xff, 0x42)
    if write_capture:
        assert entry['access'] == 'WO' and entry['read_address'] is None
    else:
        assert entry['access'] == 'R/W' and entry['read_address'] == 0x42
    assert report['driver_diff']['matches']


def test_primitive_library_modules_are_summarized_once():
    ir = minimal_ir()
    for name in ('$__ABC9_LUT7', '$__ABC9_LUT8', 'BUFG'):
        ir['modules'][name] = dict(name=name, base_name=name, ports=[], cells={}, nets={}, instances=[],
            registers=[], blackbox=True, src=dict(file='/suite/share/yosys/xilinx/cells_sim.v', line=1))
    report = register_map(ir)
    assert report['primitive_types_skipped'] == 3
    assert {r['module'] for r in report['module_audit']} == {'tiny'}
    assert '3 primitive cell types skipped' in report['disclosures']
    assert not any('ABC9' in d or 'BUFG' in d for d in report['disclosures'])


def test_reset_or_write_enable_is_simplified_only_under_reset_deassertion():
    ir = minimal_ir()
    m = ir['modules']['tiny']
    m['ports'].append(dict(name='rstn_i', bits=[15], direction='input', width=1, left=0, right=0))
    m['cells']['not_reset'] = dict(type='$not', connections=dict(A=[15], Y=[16]),
                                  parameters={}, directions=dict(A='input', Y='output'))
    m['cells']['en_or_reset'] = dict(type='$reduce_or', connections=dict(A=[11, 16], Y=[17]),
                                    parameters={}, directions=dict(A='input', Y='output'))
    storage = m['cells']['storage']
    storage['type'] = '$sdffe'
    storage['connections'].update(EN=[17], SRST=[15])
    storage['parameters']['SRST_POLARITY'] = '0'
    entry = local_map(m)['entries'][0]
    assert (entry['name'], entry['offset'], entry['access']) == ('gain', 2, 'R/W')
    assert any(c['signal'] == 'rstn_i' and c['value'] == 1 for c in entry['conditions'])


def test_bus_prefix_and_non_slave_classification():
    ir = minimal_ir()
    for p in ir['modules']['tiny']['ports']:
        p['name'] = 'bus_' + p['name']
    matched = local_map(ir['modules']['tiny'])
    assert matched['classification'] == 'matched' and matched['entries']
    m = dict(ir['modules']['tiny'], ports=[])
    report = local_map(m)
    assert report['classification'] == 'not a register slave'
    assert 'No supported address-bus convention found.' not in report['disclosures']


def test_registered_read_response_alias_is_not_mistaken_for_storage():
    m = minimal_ir()['modules']['tiny']
    next(p for p in m['ports'] if p['name'] == 'rdata')['bits'] = [30, 31]
    m['nets']['response'] = dict(bits=[30, 31])
    m['cells']['read_mux'] = dict(type='$mux', parameters={},
                                connections=dict(A=['0', '0'], B=[8, 9], S=[10], Y=[32, 33]),
                                directions=dict(A='input', B='input', S='input', Y='output'))
    m['cells']['response_reg'] = dict(type='$dff', parameters={},
                                    connections=dict(D=[32, 33], Q=[30, 31], CLK=[14]),
                                    directions=dict(D='input', Q='output', CLK='input'))
    m['registers'].append(dict(id='response_reg', q='response', q_bits=[30, 31], width=2,
                               reset_value=None, src=None))
    assert next(e for e in local_map(m)['entries'] if e['name'] == 'gain')['access'] == 'R/W'


def test_conditional_read_constants_preserve_values_and_predicates():
    m = minimal_ir()['modules']['tiny']
    next(p for p in m['ports'] if p['name'] == 'rdata')['bits'] = [40, 41]
    m['ports'].append(dict(name='mode', bits=[35], direction='input', width=1, left=0, right=0))
    m['cells']['constants'] = dict(type='$mux', parameters={},
                                 connections=dict(A=['1', '0'], B=['0', '1'], S=[35], Y=[36, 37]),
                                 directions=dict(A='input', B='input', S='input', Y='output'))
    m['cells']['read_mux'] = dict(type='$mux', parameters={},
                                connections=dict(A=['0', '0'], B=[36, 37], S=[10], Y=[40, 41]),
                                directions=dict(A='input', B='input', S='input', Y='output'))
    constants = [e for e in local_map(m)['entries'] if e.get('value') is not None]
    assert {e['value'] for e in constants} == {1, 2}
    assert all(any(c['signal'] == 'mode' for c in e['conditions']) for e in constants)


@pytest.mark.parametrize('data', [['0', 6, 7], [6, '0', 7]])
def test_shifted_or_repacked_data_is_not_a_direct_write(data):
    ir = minimal_ir()
    ir['modules']['tiny']['cells']['storage']['connections']['D'] = data
    assert not local_map(ir['modules']['tiny'])['entries']


def test_unknown_parallel_selector_is_not_proof_of_exclusivity():
    ir = minimal_ir()
    module = ir['modules']['tiny']
    module['cells']['or_select'] = dict(type='$or', parameters={},
                                      directions=dict(A='input', B='input', Y='output'),
                                      connections=dict(A=[5], B=[15], Y=[16]))
    module['cells']['pmux'] = dict(type='$pmux', parameters={},
                                 directions=dict(A='input', B='input', S='input', Y='output'),
                                 connections=dict(A=[8, 9], B=[6, 7, '0', '0'], S=[10, 16], Y=[17, 18]))
    module['cells']['storage']['connections']['D'] = [17, 18]
    module['cells']['storage']['connections']['EN'] = [5]
    assert not local_map(module)['entries']


def test_direct_readback_and_semantic_hash_ignores_presentation():
    ir = minimal_ir()
    before = register_map(ir)
    assert before['entries'][0]['access'] == 'R/W'
    assert before['entries'][0]['address'] == 2
    ir['config_snapshot'] = dict(output_dir='elsewhere', display_depth=100, timeout=1)
    assert register_map(ir)['semantic_hash'] == before['semantic_hash']
    ir['modules']['tiny']['cells']['eq']['connections']['B'][0] = '1'
    assert register_map(ir)['semantic_hash'] != before['semantic_hash']


def test_bus_base_is_an_assumption_and_driver_diff_subtracts_only_supplied_base(tmp_path):
    (tmp_path / 'pid.py').write_text('class Pid:\n    addr_base=0x40300000\n    set_sp=IntRegister(0x104,bits=14)\n')
    parsed = parse_drivers(tmp_path)
    rtl = dict(address=0x300104, address_mask=0x7fffff, rtl_offset=0x300104, rtl_address_mask=0x7fffff,
               address_status='partial', name='set_sp', width=14, fields=[dict(lsb=0, msb=13)],
               access='R/W', instance='top.dsp.pid0')
    assert driver_diff([rtl], parsed, decoded_mask=0x7fffff)['matches']
    absolute = dict(rtl, address=0x40300104, address_status='resolved')
    assert driver_diff([absolute], parsed, bus_base=0x40000000, decoded_mask=0x7fffff)['matches']
    assert not driver_diff([absolute], parsed, bus_base=0x50000000, decoded_mask=0x7fffff)['matches']
    a = register_map(minimal_ir())
    b = register_map(minimal_ir(), bus_base=0x40000000)
    assert b['entries'][0]['address'] == 0x40000002
    assert a['semantic_hash'] != b['semantic_hash']


def test_driver_edit_changes_identity_without_rtl_change(tmp_path):
    path = tmp_path / 'driver.py'
    path.write_text('class Tiny:\n    addr_base=0\n    gain=IntRegister(2, bits=2)\n')
    first = register_map(minimal_ir(), driver_dir=tmp_path)
    assert first['driver_diff']['matches']
    path.write_text(path.read_text().replace('bits=2', 'bits=3'))
    second = register_map(minimal_ir(), driver_dir=tmp_path)
    assert second['semantic_hash'] != first['semantic_hash']
    assert second['driver_diff']['conflicts']


def test_unknown_subclass_base_and_syntax_errors_are_located(tmp_path):
    path = tmp_path / 'driver.py'
    path.write_text('class Base:\n    addr_base=0\nclass Child(Base):\n    addr_base=dynamic()\n    gain=IntRegister(2, bits=2)\n')
    parsed = parse_drivers(tmp_path)
    assert next(e for e in parsed['entries'] if e['name'] == 'gain')['address'] is None
    path.write_text('class Broken(:\n')
    with pytest.raises(ValueError, match=r'driver.py:1:'):
        parse_drivers(tmp_path)


def test_constructor_defaults_are_read_from_source_and_hashed(tmp_path):
    package = tmp_path / 'pyrpl'
    drivers = package / 'hardware_modules'
    drivers.mkdir(parents=True)
    attrs = package / 'attributes.py'
    attrs.write_text('class IntRegister:\n    def __init__(self, address, bits=14, shift=2): pass\n')
    (drivers / 'pid.py').write_text('class Pid:\n    addr_base=0x4000\n    gain=IntRegister(0x10)\n')
    parsed = parse_drivers(drivers)
    assert parsed['entries'][0]['fields'] is None
    assert parsed['entries'][0]['width'] is None and not parsed['entries'][0]['width_explicit']
    assert parsed['entries'][0]['descriptor_default_bits'] == 14
    assert parsed['entries'][0]['shift'] == 2
    assert parsed['entries'][0]['width_note'] == 'width unspecified in driver'
    assert str(attrs.resolve()) in parsed['manifest']


def test_inherited_descriptor_uses_declaring_scope(tmp_path):
    (tmp_path / 'pid.py').write_text('''class Base:
    addr_base=0x4000
    OFF=0x10
    gain=IntRegister(OFF, bits=8)
class Child(Base):
    addr_base=0x5000
    OFF=0x20
''')
    parsed = parse_drivers(tmp_path)
    assert next(e for e in parsed['entries'] if e['module'] == 'Child')['address'] == 0x5010


def test_diamond_inheritance_uses_python_mro(tmp_path):
    (tmp_path / 'pid.py').write_text('''class Root:
    addr_base=0
    gain=IntRegister(0x10, bits=8)
class A(Root): pass
class B(Root):
    gain=IntRegister(0x20, bits=16)
class Child(A,B): pass
''')
    parsed = parse_drivers(tmp_path)
    child = next(e for e in parsed['entries'] if e['module'] == 'Child')
    assert (child['address'], child['width']) == (0x20, 16)


def test_later_dynamic_base_override_is_unknown(tmp_path):
    (tmp_path / 'pid.py').write_text('class Tiny:\n    addr_base=0\n    addr_base=dynamic()\n    gain=IntRegister(2,bits=2)\n')
    assert parse_drivers(tmp_path)['entries'][0]['address'] is None


@pytest.mark.parametrize('declaration', ['IntRegister(2, bits=2, shift=dynamic())',
                                         'BoolRegister(2, bit=dynamic())'])
def test_dynamic_bit_layout_is_not_assigned_zero(tmp_path, declaration):
    (tmp_path / 'pid.py').write_text('class Tiny:\n    addr_base=0\n    field=' + declaration + '\n')
    parsed = parse_drivers(tmp_path)
    assert parsed['entries'][0]['fields'] is None
    assert driver_diff(register_map(minimal_ir())['entries'], parsed)['unverified']


def test_disabled_generation_invalidates_old_regmap_artifacts(tmp_path):
    from rtlviz.render import render_design
    ir = minimal_ir()
    # Minimal inventory metadata needed by the standard renderer/analysis.
    module = ir['modules']['tiny']
    module.update(parameters={}, parameter_source='elaborated', src=None,
                  based_on_revision='test', current_revision='test', warnings=[], memories=[], status='fresh')
    for p in module['ports']:
        p.update(signed=False, src=None)
    for r in module['registers']:
        r.update(clock=None, edge=None, reset_kind='none', reset_net=None, reset_active=None,
                 enable=None, enable_active=None, enabled=True)
    # Isolate publication behavior from P5a timing fixtures: a normal elaborated
    # fixture exercises the complete renderer in test_v2_optin_config_and_cli_pages.
    (tmp_path / 'design_ir.json').write_text(json.dumps(dict(ir, register_map={})))
    (tmp_path / 'regmap.md').write_text('# Registers\n<!-- MANUAL:BEGIN summary -->\nnotes\n<!-- MANUAL:END -->\n<!-- GEN:BEGIN regmap -->old claims<!-- GEN:END regmap -->\n')
    from unittest.mock import patch
    with patch('rtlviz.render.timing_sections', return_value={}):
        render_design(ir, tmp_path)
    assert json.loads((tmp_path / 'regmap.json').read_text())['status'] == 'unavailable'
    assert 'old claims' not in (tmp_path / 'regmap.md').read_text()
    assert 'notes' in (tmp_path / 'regmap.md').read_text()


def test_regmap_config_only_accepts_supported_v2_keys(tmp_path):
    from rtlviz.config import ConfigError, load_config, CATEGORIES
    path = tmp_path / 'rtlviz.yaml'
    path.write_text('regmap: {driver_dir: drivers}\n')
    assert load_config(path, allow_regmap=True)['regmap']['driver_dir'] == 'drivers'
    assert CATEGORIES['regmap'] == 'semantic'
    with pytest.raises(ConfigError, match='unavailable in v1'):
        load_config(path)
    path.write_text('regmap: {driver_dri: drivers}\n')
    with pytest.raises(ConfigError, match='regmap'):
        load_config(path, allow_regmap=True)


@pytest.mark.parametrize('base', ['-1', 'true', '1.5', '"0x40000000"', '[]'])
def test_bus_base_rejects_non_integer_or_negative_config_values(tmp_path, base):
    from rtlviz.config import ConfigError, load_config
    path = tmp_path / 'rtlviz.yaml'
    path.write_text('regmap: {bus_base: '+base+'}\n')
    with pytest.raises(ConfigError, match='bus_base'):
        load_config(path, allow_regmap=True)


def test_bus_base_config_is_v2_assumption_and_defaults_to_none(tmp_path):
    from rtlviz.config import ConfigError, load_config, REGMAP_V2_CATEGORIES
    path = tmp_path / 'rtlviz.yaml'
    path.write_text('regmap: {bus_base: 0x40000000}\n')
    assert load_config(path, allow_regmap=True)['regmap']['bus_base'] == 0x40000000
    assert REGMAP_V2_CATEGORIES['bus_base'] == 'assumptions'
    with pytest.raises(ConfigError, match='unavailable in v1'):
        load_config(path)
    path.write_text('regmap: {}\n')
    assert load_config(path, allow_regmap=True)['regmap'].get('bus_base') is None


def test_page_manual_notes_preserved_and_deterministic(tmp_path):
    from rtlviz.regmap_render import design_page
    report = register_map(minimal_ir())
    first = design_page(report, tmp_path)
    (tmp_path / 'regmap.md').write_bytes(first.replace(b'<!-- MANUAL:END -->', b'my notes\n<!-- MANUAL:END -->'))
    second = design_page(report, tmp_path)
    assert b'my notes' in second
    (tmp_path / 'regmap.md').write_bytes(second)
    assert design_page(report, tmp_path) == second


def test_unknown_hierarchy_select_withholds_full_address():
    ir = minimal_ir()
    parent = dict(name='parent', base_name='parent', connectivity_available=True,
                  ports=ir['modules']['tiny']['ports'], nets={}, registers=[], cells={},
                  instances=[dict(name='child', module='tiny', blackbox=False,
                                  connections={'addr': [1, 2, 3, 4], 'wen': [99], 'wdata': [6, 7], 'rdata': [8, 9]})])
    # The select is a scalar unknown wire, not evidenced root address decode.
    # This yields a masked local address with unproven parent selection; it
    # must not be presented as a resolved absolute address.
    ir['top'] = 'parent'
    ir['modules']['parent'] = parent
    report = register_map(ir)
    assert report['entries'][0]['address_status'] != 'resolved'
