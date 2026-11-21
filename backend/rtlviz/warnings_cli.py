"""Opt-in P10 command. No v1 publication or shared-analysis mutations."""
import json
from pathlib import Path

import yaml

from .cdc import warnings_report
from .config import ConfigError
from .frontend import elaborate
from .loader import load_design
from .render import atomic_write


def run(files, *, top, options, config, config_path=None, out=None):
    if not files or not top:
        raise ConfigError(f'{config_path or "CLI"}: warnings requires files and --top (or config)')
    location = 'CLI: clock_groups'
    if config_path:
        document = yaml.compose(Path(config_path).read_text())
        line = next((key.start_mark.line + 1 for key, _ in document.value if key.value == 'clock_groups'), 1)
        location = f'{config_path}:{line}'
    result = elaborate(files, top=top, **options)
    report = warnings_report(load_design(result, top=top), clock_groups=config.get('clock_groups', {}),
                             config_location=location, include_dirs=options['include_dirs'], defines=options['defines'])
    snapshot = {**config, 'top': top, 'files': list(map(str, files)), 'frontend': options['frontend'],
                'params': options['params'], 'defines': options['defines'],
                'include_dirs': list(map(str, options['include_dirs'])),
                'stubs': list(map(str, options['stubs'])), 'timeout': options['timeout']}
    report.update(command='warnings', frontend=result.frontend, requested_frontend=result.requested_frontend,
                  fallback_reason=result.fallback_reason, config_snapshot=snapshot,
                  run_settings=dict(timeout=options['timeout'], cache_dir=str(options['cache_dir'])))
    errors = [w for w in report['warnings'] if w['severity'] == 'error']
    if errors:
        report.update(status='error', message=errors[0]['message'], file=errors[0]['file'], line=errors[0]['line'])
    if out is not None:
        out = Path(out)
        out.parent.mkdir(parents=True, exist_ok=True)
        atomic_write(out, (json.dumps(report, indent=2) + '\n').encode())
    return report
