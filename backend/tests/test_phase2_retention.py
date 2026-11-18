"""Additional inventory boundary regressions; the original acceptance tests stay intact."""

from rtlviz.frontend import FrontendError
from rtlviz.generate import failed_design
from rtlviz.loader import parse_source
from rtlviz.regs import Names, extract_registers


def test_generated_q_alias_does_not_hide_declared_slices():
    names = Names({'netnames': {
        '$auto_q': {'bits': [3, 4, 5]},
        'word': {'bits': [2, 3, 4], 'offset': 4, 'upto': 1},
        'tail': {'bits': [5]},
    }})
    assert names.text([3, 4, 5]) == '{tail, word[4:5]}'


def test_sync_reset_enable_priority_variant_retains_polarities():
    spec = {'netnames': {name: {'bits': [bit]} for name, bit in
                         [('q', 2), ('clk', 3), ('rst', 4), ('en', 5)]},
            'cells': {'ff': {'type': '$sdffce',
                             'connections': {'Q': [2], 'CLK': [3], 'SRST': [4], 'EN': [5]},
                             'parameters': {'SRST_VALUE': '1', 'SRST_POLARITY': '0',
                                            'EN_POLARITY': '0', 'CLK_POLARITY': '0'}}}}
    regs, warnings = extract_registers(spec, parse_source)
    reg, = regs
    assert not warnings
    assert (reg.q, reg.width, reg.edge, reg.reset_kind, reg.reset_active,
            reg.enable_active, reg.q_bits) == ('q', 1, 'neg', 'sync', 0, 0, [2])


def test_source_without_location_is_unavailable():
    assert parse_source('no-line-number.sv') is None


def test_missing_polarities_do_not_default_to_active_high():
    regs, warnings = extract_registers({'cells': {'ff': {
        'type': '$adffe', 'connections': {'Q': [2], 'CLK': [3], 'ARST': [4], 'EN': [5]},
    }}}, parse_source)
    reg, = regs
    assert reg.edge is reg.reset_active is reg.enable_active is None
    assert reg.reset_value is None and reg.enabled is True
    assert warnings


def test_shared_include_failure_invalidates_all_modules(tmp_path):
    include = tmp_path / 'shared.svh'
    include.write_text('changed\n')
    previous = {
        'top': 'top', 'scope': 'full', 'based_on_revision': 'old', 'current_revision': 'old',
        'modules': {name: dict(elaboration_inputs=[], instances=[], based_on_revision='old',
                               status='fresh') for name in ('top', 'sibling')},
        'semantic_request': {'files': [], 'stubs': []},
        'input_manifest': {str(include): 'previous-hash'},
    }
    result = failed_design(previous, top='top', request=previous['semantic_request'],
                           error=FrontendError('include parse failure'))
    assert all(m['status'] == 'stale' for m in result['modules'].values())
    assert result['input_manifest'] == previous['input_manifest']
    assert previous['modules']['top']['status'] == 'fresh'
