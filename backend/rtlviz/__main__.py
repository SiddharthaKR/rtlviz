"""Phase 1 CLI: JSON on stdout, tool errors on stderr."""

import argparse
import json
from pathlib import Path
import sys

from .frontend import FrontendError, elaborate
from .config import ConfigError, load_config, resolve_files


class JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        raise FrontendError(message)


def main() -> int:
    parser = JsonArgumentParser(prog='rtlviz')
    sub = parser.add_subparsers(dest='command', required=True)
    cli = sub.add_parser('elaborate')
    cli.add_argument('files', nargs='*', type=Path)
    cli.add_argument('--top')
    cli.add_argument('--config', type=Path)
    cli.add_argument('--cache-dir', type=Path, default=Path('.rtlviz/cache'))
    cli.add_argument('--frontend', choices=['auto', 'slang', 'verilog'])
    cli.add_argument('--yosys', default='yosys')
    cli.add_argument('--timeout', type=float)
    cli.add_argument('-I', '--include-dir', action='append', type=Path, default=[])
    cli.add_argument('--stub', action='append', type=Path, default=[])
    cli.add_argument('-D', '--define', action='append', default=[])
    cli.add_argument('-G', '--param', action='append', default=[])
    cli.add_argument('--xilinx', action='store_true')
    try:
        args = parser.parse_args()
        config_path = args.config or (Path('rtlviz.yaml') if Path('rtlviz.yaml').exists() else None)
        config = load_config(config_path) if config_path else {}
        if config.get('working_top') or config.get('scope_mode') == 'subtree' or config.get('clock_groups'):
            raise ConfigError('working_top/subtree/clock_groups are unavailable in v1')
        files = args.files or (resolve_files(config_path, config.get('files', [])) if config_path else [])
        top = args.top or config.get('top')
        if not files or not top:
            raise ConfigError('elaborate requires files and top (CLI arguments or config)')
        includes = args.include_dir + ([config_path.parent / p for p in config.get('include_dirs', [])] if config_path else [])
        stubs = args.stub + (resolve_files(config_path, config.get('stubs', [])) if config_path else [])
        defines = {k: str(v) for k, v in config.get('defines', {}).items()}
        defines.update(dict(x.split('=', 1) if '=' in x else (x, '1') for x in args.define))
        params = {k: str(v) for k, v in config.get('params', {}).items()}
        params.update(dict(x.split('=', 1) for x in args.param))
        selected = args.frontend or config.get('frontend', 'auto')
        result = elaborate(files, top=top, cache_dir=args.cache_dir,
                           frontend=selected, yosys=args.yosys,
                           timeout=args.timeout or config.get('timeout', 60),
                           include_dirs=includes, stubs=stubs, defines=defines,
                           split_modules=config.get('split_modules', {}),
                           params=params, xilinx=args.xilinx or config.get('blackbox_primitives') == 'xilinx')
        print(json.dumps(dict(status='ok', netlist=str(result.netlist),
                              based_on_revision=result.revision, cache_hit=result.cache_hit,
                              frontend=result.frontend, requested_frontend=result.requested_frontend,
                              fallback_reason=result.fallback_reason, warnings=result.warnings,
                              split_results=result.split_results,
                              config_snapshot=config, log=str(result.log))))
        return 0
    except (FrontendError, OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        print(json.dumps(dict(status='error', stage='config' if isinstance(exc, ConfigError) else 'yosys',
                              message=str(exc), frontend=getattr(exc, 'frontend', None),
                              fallback_reason=getattr(exc, 'fallback_reason', None))))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
