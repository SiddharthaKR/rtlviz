"""Validated phase-one configuration; keys have explicit invalidation categories."""

from pathlib import Path
import glob

import yaml


CATEGORIES = {
    'top': 'semantic', 'files': 'semantic', 'include_dirs': 'semantic',
    'defines': 'semantic', 'params': 'semantic', 'stubs': 'semantic',
    'blackbox_primitives': 'semantic', 'frontend': 'semantic', 'split_modules': 'semantic',
    'regmap': 'semantic',
    'clock_groups': 'assumptions', 'standalone_params': 'assumptions',
    'port_qformats': 'assumptions', 'clocks': 'assumptions',
    'working_top': 'scope', 'scope_mode': 'scope', 'boundary_root': 'scope',
    'timeout': 'run', 'analysis_budgets': 'run',
    'display_depth': 'presentation', 'maxDiagramNodes': 'presentation',
    'output_dir': 'presentation', 'blocks': 'presentation',
}


class ConfigError(ValueError):
    pass


def load_config(path: Path) -> dict:
    try:
        values = yaml.safe_load(path.read_text()) or {}
    except (OSError, yaml.YAMLError) as error:
        raise ConfigError(f'{path}: {error}') from error
    if not isinstance(values, dict):
        raise ConfigError(f'{path}: config must be a mapping')
    unknown = set(values) - CATEGORIES.keys()
    if unknown:
        raise ConfigError(f'{path}: unknown config keys: {", ".join(map(str, sorted(unknown, key=str)))}')
    values.setdefault('frontend', 'auto')
    if values['frontend'] not in ('auto', 'slang', 'verilog'):
        raise ConfigError(f'{path}: frontend must be auto, slang, or verilog')
    validate_splits(values.get('split_modules', {}))
    if 'top' in values and not isinstance(values['top'], str):
        raise ConfigError(f'{path}: top must be a module name')
    if 'timeout' in values and (isinstance(values['timeout'], bool) or
                               not isinstance(values['timeout'], (int, float)) or values['timeout'] <= 0):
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
    for key in ('defines', 'params'):
        if key in values and not isinstance(values[key], dict):
            raise ConfigError(f'{path}: {key} must be a mapping')
    if values.get('blackbox_primitives') not in (None, 'xilinx'):
        raise ConfigError(f'{path}: blackbox_primitives must be xilinx')
    return values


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
