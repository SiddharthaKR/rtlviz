"""JSON-only CLI for elaboration and Phase 2 inventory generation."""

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
    for command in ('elaborate', 'gen'):
        cli = sub.add_parser(command)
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
        if command == 'gen':
            cli.add_argument('--out', type=Path)
            cli.add_argument('--module')
            cli.add_argument('--require-fresh', action='store_true')
            cli.add_argument('--fresh-timeout', type=float)
    try:
        args = parser.parse_args()
        config_path = args.config or (Path('rtlviz.yaml') if Path('rtlviz.yaml').exists() else None)
        config = load_config(config_path) if config_path else {}
        if ((config.get('working_top') and args.command != 'gen') or
                config.get('scope_mode') == 'subtree' or config.get('clock_groups')):
            raise ConfigError('working_top/subtree/clock_groups are unavailable in v1')
        files = args.files or (resolve_files(config_path, config.get('files', [])) if config_path else [])
        top = (args.top or (args.module or config.get('working_top') if args.command == 'gen' else None)
               or config.get('top'))
        if not files or not top:
            raise ConfigError('elaborate requires files and top (CLI arguments or config)')
        includes = args.include_dir + ([config_path.parent / p for p in config.get('include_dirs', [])] if config_path else [])
        stubs = args.stub + (resolve_files(config_path, config.get('stubs', [])) if config_path else [])
        defines = {k: str(v) for k, v in config.get('defines', {}).items()}
        defines.update(dict(x.split('=', 1) if '=' in x else (x, '1') for x in args.define))
        params = {k: str(v) for k, v in config.get('params', {}).items()}
        params.update(dict(x.split('=', 1) for x in args.param))
        selected = args.frontend or config.get('frontend', 'auto')
        options = dict(cache_dir=args.cache_dir, frontend=selected, yosys=args.yosys,
                       timeout=args.timeout or config.get('timeout', 60),
                       include_dirs=includes, stubs=stubs, defines=defines,
                       split_modules=config.get('split_modules', {}), params=params,
                       xilinx=args.xilinx or config.get('blackbox_primitives') == 'xilinx')
        if args.command == 'gen':
            from .generate import generate
            module = args.module or config.get('working_top')
            scope = 'standalone' if module or config.get('scope_mode') == 'standalone' else 'full'
            if module:
                top = module
                options['params'] = {**{k: str(v) for k, v in config.get('standalone_params', {}).items()}, **params}
            # A fresh request is a synchronous elaboration attempt. A known
            # failure returns immediately; there is no background job to await.
            if args.require_fresh:
                bound = args.fresh_timeout if args.fresh_timeout is not None else (args.timeout if args.timeout is not None else 30)
                if bound < 0:
                    raise ConfigError('fresh timeout must be nonnegative')
                options['timeout'] = max(0.001, bound)
            out = args.out or (config_path.parent / config.get('output_dir', 'docs/rtlviz')
                               if config_path else Path('docs/rtlviz'))
            response, failure = generate(files, top=top, out_dir=out, scope=scope,
                                         config_snapshot=config, require_fresh=args.require_fresh, **options)
            if failure:
                print(str(failure), file=sys.stderr)
            print(json.dumps(response))
            return 1 if response['status'] == 'error' else 0
        result = elaborate(files, top=top, **options)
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
