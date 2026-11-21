"""Validated phase-one configuration; keys have explicit invalidation categories."""

from pathlib import Path
import glob
import math
import re

import yaml


CATEGORIES = {
    'top': 'semantic', 'files': 'semantic', 'include_dirs': 'semantic',
    'defines': 'semantic', 'params': 'semantic', 'stubs': 'semantic',
    'blackbox_primitives': 'semantic', 'frontend': 'semantic', 'split_modules': 'semantic',
    'regmap': 'semantic', 'large_designs': 'run',
    'clock_groups': 'assumptions', 'standalone_params': 'assumptions',
    'port_qformats': 'assumptions', 'clocks': 'assumptions',
    'working_top': 'scope', 'scope_mode': 'scope', 'boundary_root': 'scope',
    'timeout': 'run', 'analysis_budgets': 'run',
    'display_depth': 'presentation', 'maxDiagramNodes': 'presentation',
    'output_dir': 'presentation', 'blocks': 'presentation',
}


class ConfigError(ValueError):
    pass


# clocks (category 2) is consumed only by Phase 11 testbench generation.
DEFERRED = {'regmap', 'port_qformats', 'analysis_budgets', 'clock_groups',
            'scope_mode', 'boundary_root'}
REGMAP_V2_CATEGORIES = {'driver_dir': 'semantic', 'bus_base': 'assumptions'}


def unavailable_features(values, *, allow_regmap=False, allow_warnings=False):
    keys = sorted(DEFERRED.intersection(values))
    if allow_regmap and 'regmap' in keys:
        keys.remove('regmap')
    if (allow_warnings or values.get('large_designs')) and 'clock_groups' in keys:
        keys.remove('clock_groups')
    if isinstance(values.get('working_top'), str) and '.' in values['working_top']:
        keys.append('inherited working_top')
    return [f'{key}: unavailable in v1' for key in keys]


def effective_config(values):
    """Normalize defaults without assigning run/presentation inputs to identity."""
    return {**dict(frontend='auto', files=[], include_dirs=[], defines={}, params={},
                  standalone_params={}, stubs=[], blackbox_primitives=None, split_modules={},
                  timeout=60, display_depth=1, maxDiagramNodes=30, blocks={},
                  output_dir='docs/rtlviz'), **values}


def load_config(path: Path, *, allow_regmap=False, allow_warnings=False, allow_large_designs=False) -> dict:
    try:
        values = yaml.safe_load(path.read_text()) or {}
    except (OSError, yaml.YAMLError) as error:
        raise ConfigError(f'{path}: {error}') from error
    if not isinstance(values, dict):
        raise ConfigError(f'{path}: config must be a mapping')
    if allow_large_designs:
        values['large_designs'] = True
    if 'large_designs' in values and type(values['large_designs']) is not bool:
        raise ConfigError(f'{path}: large_designs [v2] must be a boolean')
    unknown = set(values) - CATEGORIES.keys()
    if unknown:
        # PyYAML marks identify the actual key instead of an unlocated message.
        document = yaml.compose(path.read_text())
        key = next(k for k, _ in document.value if k.value in unknown)
        raise ConfigError(f'{path}:{key.start_mark.line + 1}: unknown config keys: {", ".join(map(str, sorted(unknown, key=str)))}')
    values.setdefault('frontend', 'auto')
    if values['frontend'] not in ('auto', 'slang', 'verilog'):
        raise ConfigError(f'{path}: frontend must be auto, slang, or verilog')
    validate_splits(values.get('split_modules', {}))
    if 'top' in values and not isinstance(values['top'], str):
        raise ConfigError(f'{path}: top must be a module name')
    if 'timeout' in values and (isinstance(values['timeout'], bool) or
                               not isinstance(values['timeout'], (int, float)) or
                               not math.isfinite(values['timeout']) or values['timeout'] <= 0):
        raise ConfigError(f'{path}: timeout must be a positive number')
    budgets = values.get('analysis_budgets', {})
    if not isinstance(budgets, dict) or set(budgets) - {
        'page_seconds', 'condition_paths_per_pair', 'background_seconds', 'deep_seconds'
    }:
        raise ConfigError(f'{path}: unknown or invalid analysis_budgets key')
    for key in ('files', 'include_dirs', 'stubs'):
        if key in values and (not isinstance(values[key], list) or
                              any(not isinstance(p, str) for p in values[key])):
            raise ConfigError(f'{path}: {key} must be a list of paths')
    for key in ('defines', 'params', 'standalone_params'):
        if key in values and not isinstance(values[key], dict):
            raise ConfigError(f'{path}: {key} must be a mapping')
        for name, value in values.get(key, {}).items():
            if (not isinstance(name, str) or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_$]*', name)
                    or not isinstance(value, (str, int, float, bool))):
                raise ConfigError(f'{path}: {key} requires identifier keys and scalar values')
    for key in ('display_depth', 'maxDiagramNodes'):
        if key in values and (type(values[key]) is not int or values[key] < 1):
            raise ConfigError(f'{path}: {key} must be a positive integer')
    for key in ('working_top', 'output_dir'):
        if key in values and (not isinstance(values[key], str) or not values[key]):
            raise ConfigError(f'{path}: {key} must be a nonempty string')
    # Blocks are keyed by presentation group name. No analysis semantics are
    # attached to these user labels; reject misspelled nested settings.
    blocks = values.get('blocks', {})
    if not isinstance(blocks, dict):
        raise ConfigError(f'{path}: blocks must be a mapping')
    for name, spec in blocks.items():
        if (not isinstance(name, str) or not isinstance(spec, dict) or
                set(spec) - {'label', 'cells'} or
                ('label' in spec and not isinstance(spec['label'], str)) or
                ('cells' in spec and (not isinstance(spec['cells'], list) or
                                     any(not isinstance(c, str) for c in spec['cells'])))):
            raise ConfigError(f'{path}: blocks entries accept only label and cells')
    validate_clocks(values.get('clocks', {}), path)
    if (allow_warnings or values.get('large_designs')) and 'clock_groups' in values:
        document = yaml.compose(path.read_text())
        line = next(key.start_mark.line + 1 for key, _ in document.value if key.value == 'clock_groups')
        list(clock_group_members(values['clock_groups'], f'{path}:{line}'))
    if values.get('blackbox_primitives') not in (None, 'xilinx'):
        raise ConfigError(f'{path}: blackbox_primitives must be xilinx')
    if allow_regmap and 'regmap' in values:
        spec = values['regmap']
        if (not isinstance(spec, dict) or set(spec) - REGMAP_V2_CATEGORIES.keys() or
                ('driver_dir' in spec and (not isinstance(spec['driver_dir'], str) or not spec['driver_dir']))):
            raise ConfigError(f'{path}: regmap [v2] accepts driver_dir and bus_base only')
        validate_bus_base(spec.get('bus_base'), path)
    unavailable = unavailable_features(values, allow_regmap=allow_regmap, allow_warnings=allow_warnings)
    if unavailable:
        raise ConfigError(f'{path}: ' + '; '.join(unavailable))
    return effective_config(values)


def validate_bus_base(value, path='regmap.bus_base'):
    if value is not None and (type(value) is not int or value < 0):
        raise ConfigError(f'{path}: regmap.bus_base [v2] must be a nonnegative integer or null')


def clock_group_members(groups, location):
    """Validate P10 syntax; net existence needs elaborated IR and is checked later."""
    if not isinstance(groups, dict):
        raise ConfigError(f'{location}: clock_groups must be a mapping')
    for name, members in groups.items():
        if not isinstance(name, str) or not name or not isinstance(members, list) or not members:
            raise ConfigError(f'{location}: clock_groups requires named nonempty lists of net:edge')
        for member in members:
            if not isinstance(member, str) or ':' not in member:
                raise ConfigError(f'{location}: clock_groups member must be net:pos or net:neg')
            net, edge = member.rsplit(':', 1)
            if not net or edge not in {'pos', 'neg'}:
                raise ConfigError(f'{location}: clock_groups invalid edge in {member}; expected pos|neg')
            yield name, net, edge


def validate_clocks(clocks, path='config'):
    """clocks: {<port>: {period_ns: <positive number>}}; used by generated TBs only."""
    if not isinstance(clocks, dict):
        raise ConfigError(f'{path}: clocks must be a mapping of clock port to settings')
    for name, spec in clocks.items():
        if (not isinstance(name, str) or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_$]*', name)
                or not isinstance(spec, dict) or set(spec) != {'period_ns'}
                or isinstance(spec['period_ns'], bool)
                or not isinstance(spec['period_ns'], (int, float))
                or not math.isfinite(spec['period_ns']) or spec['period_ns'] <= 0):
            raise ConfigError(f'{path}: clocks entries require exactly period_ns: <positive number>')


def validate_splits(splits):
    if not isinstance(splits, dict):
        raise ConfigError('split_modules must be a mapping')
    for name, spec in splits.items():
        if (not isinstance(name, str) or not isinstance(spec, dict) or
                set(spec) != {'frontend'} or spec['frontend'] not in ('slang', 'verilog')):
            raise ConfigError('split_modules entries require exactly frontend: slang | verilog')


def resolve_files(config_path: Path, patterns: list[str]) -> list[Path]:
    files = []
    for pattern in patterns:
        absolute = str(config_path.parent / pattern)
        matches = sorted(glob.glob(absolute))
        if not matches:
            raise ConfigError(f'{config_path}: file pattern matched nothing: {pattern}')
        files.extend(Path(p).resolve() for p in matches)
    return list(dict.fromkeys(files))
