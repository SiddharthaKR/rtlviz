"""JSON-only CLI for elaboration and Phase 2 inventory generation."""

import argparse
import json
import math
from pathlib import Path
import re
import shutil
import sys

from .frontend import FrontendError, elaborate
from .config import ConfigError, effective_config, load_config, resolve_files, unavailable_features


class JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        deferred = ('--deep', '--no-budget', '--background', '--require-complete',
                    '--scope-mode', '--boundary-root', '--clock-groups')
        if any(flag in message for flag in deferred) and 'diff' not in sys.argv[1:2]:
            raise ConfigError(message + ': unavailable in v1')
        raise FrontendError(message)


def main() -> int:
    parser = JsonArgumentParser(prog='rtlviz')
    sub = parser.add_subparsers(dest='command', required=True)
    diff = sub.add_parser('diff', help='Compare persisted facts [v2]')
    diff.add_argument('module')
    diff.add_argument('--against', default='HEAD')
    diff.add_argument('--snapshot', type=Path, help='Explicit current snapshot')
    diff.add_argument('--facts-dir', type=Path, default=Path('.rtlviz/facts'))
    diff.add_argument('--scope', choices=['full', 'subtree', 'standalone'])
    diff.add_argument('--boundary-root')
    query_commands = {'path', 'cone', 'load'}
    for command in ('elaborate', 'gen', 'regmap', 'warnings', 'analyze', 'fsm', 'inst', 'tb', 'path', 'cone', 'load', 'lint'):
        cli = sub.add_parser(command)
        cli.add_argument('files', nargs='*', type=Path)
        cli.add_argument('--top')
        cli.add_argument('--config', type=Path)
        cli.add_argument('--cache-dir', type=Path, default=Path('.rtlviz/cache'))
        cli.add_argument('--frontend', choices=['auto', 'slang', 'verilog'])
        cli.add_argument('--yosys', default='yosys')
        cli.add_argument('--timeout', type=float)
        if command in {'gen', 'regmap', 'warnings'} | query_commands:
            cli.add_argument('--format', choices=['json', 'compact'], default='json')
        cli.add_argument('-I', '--include-dir', action='append', type=Path, default=[])
        cli.add_argument('--stub', action='append', type=Path, default=[])
        cli.add_argument('-D', '--define', action='append', default=[])
        cli.add_argument('-G', '--param', action='append', default=[])
        if command == 'warnings':
            cli.add_argument('--params', dest='param', action='append')
            cli.add_argument('--out', type=Path)
        cli.add_argument('--xilinx', action='store_true')
        if command in {'gen', 'analyze'} | query_commands:
            cli.add_argument('--large-designs', action='store_true', help='P6 hierarchical context and large diagrams [v2]')
        if command == 'gen':
            cli.add_argument('--edited-file', type=Path, help='Fast standalone refresh of this edited file [v2]')
        if command == 'fsm':
            cli.add_argument('--out', type=Path, help='Also write the FSM report to OUT/fsm.json')
        if command == 'lint':  # Phase 12
            cli.add_argument('--tool', choices=['auto', 'verilator', 'iverilog'], default='auto')
            cli.add_argument('--max', dest='max_items', type=int, default=10)
        if command == 'analyze':
            cli.add_argument('--module')
            cli.add_argument('--analysis-timeout', type=float, default=5.0)
        if command in ('gen', 'regmap') or command in query_commands:
            cli.add_argument('--fsm', action='store_true', help='Add dedicated FSM analysis to module pages')
            cli.add_argument('--out', type=Path)
            cli.add_argument('--module')
            cli.add_argument('--cursor', help='preferred top at file:line')
            cli.add_argument('--max-diagram-nodes', type=int)
            cli.add_argument('--require-fresh', action='store_true')
            cli.add_argument('--fresh-timeout', type=float)
        if command in ('gen', 'regmap'):
            cli.add_argument('--facts-diff', action='store_true', help='Add Changes since last commit [v2]')
            cli.add_argument('--facts-dir', type=Path, default=Path('.rtlviz/facts'))
            cli.add_argument('--regmap', action='store_true', help='Enable P8 register maps [v2]')
            cli.add_argument('--driver-dir', type=Path, help='PyRPL hardware_modules directory [v2]')
            cli.add_argument('--bus-base', type=lambda value: int(value, 0), help='User-supplied CPU bus base [v2]')
        if command in query_commands:
            cli.add_argument('--deep', action='store_true')
            cli.add_argument('--no-budget', action='store_true')
            cli.add_argument('--background', action='store_true')
            cli.add_argument('--require-complete', action='store_true')
            if command == 'path':
                cli.add_argument('--from', dest='source')
                cli.add_argument('--to', dest='target')
                cli.add_argument('--list-ports', action='store_true')
            else:
                cli.add_argument('--of', dest='target')
                cli.set_defaults(source=None, list_ports=False)
        if command in ('inst', 'tb'):  # Phase 11
            cli.add_argument('--module')
            cli.add_argument('--allow-stale', action='store_true')
            cli.add_argument('--out', type=Path)
        if command == 'inst':
            cli.add_argument('--instance')
            cli.add_argument('--net-type', choices=['logic', 'wire'], default='logic')
        if command == 'tb':
            cli.add_argument('--style', choices=['sv', 'cocotb'], required=True)
            cli.add_argument('--simulator', choices=['icarus', 'verilator'], default='icarus')
            cli.add_argument('--analysis-timeout', type=float, default=5.0)
    try:
        args = parser.parse_args()
        if args.command == 'diff':
            from .facts_store import run_diff
            print(json.dumps(run_diff(args)))
            return 0
        if args.command in query_commands:
            if args.deep or args.no_budget or args.background or (args.require_complete and args.format != 'compact') or args.fsm:
                raise ConfigError('deep analysis, background refinement and FSM query refinement are unavailable in v1')
            if not args.list_ports and (not args.target or (args.command == 'path' and not args.source)):
                raise ConfigError('path requires --from and --to; cone/load require --of')
        # Discover the project root upward from the target, falling back to the
        # invocation directory for sibling-folder resolution in a plain workspace.
        anchor = args.files[0].resolve() if args.files else Path.cwd()
        anchor = anchor if anchor.is_dir() else anchor.parent
        root = Path.cwd().resolve()
        for parent in (anchor, *anchor.parents):
            if (parent / 'rtlviz.yaml').is_file() or (parent / '.git').exists():
                root = parent
                break
        if args.config:
            root = args.config.resolve().parent
        config_path = args.config or (root / 'rtlviz.yaml' if (root / 'rtlviz.yaml').exists() else None)
        enable_regmap = args.command == 'regmap' or getattr(args, 'regmap', False)
        if getattr(args, 'driver_dir', None) is not None and not enable_regmap:
            raise ConfigError('--driver-dir requires regmap or gen --regmap [v2]')
        if getattr(args, 'bus_base', None) is not None and not enable_regmap:
            raise ConfigError('--bus-base requires regmap or gen --regmap [v2]')
        config = load_config(config_path, allow_regmap=enable_regmap,
                             allow_warnings=args.command == 'warnings',
                             allow_large_designs=getattr(args, 'large_designs', False)) if config_path else effective_config({})
        if getattr(args, 'large_designs', False):
            config['large_designs'] = True
        unavailable = unavailable_features(config, allow_regmap=enable_regmap, allow_warnings=args.command == 'warnings')
        if unavailable:
            raise ConfigError('; '.join(unavailable))
        if (args.command in ('gen', 'regmap') or args.command in query_commands) and args.max_diagram_nodes is not None:
            if args.max_diagram_nodes < 1:
                raise ConfigError('max diagram nodes must be positive')
            config['maxDiagramNodes'] = args.max_diagram_nodes
        files = args.files or (resolve_files(config_path, config.get('files', [])) if config_path else [])
        top = (args.top or (args.module or config.get('working_top') if args.command in {'gen', 'regmap', 'analyze'} | query_commands else None)
               or config.get('top'))
        if args.command == 'elaborate' and (not files or not top):
            raise ConfigError('elaborate requires files and top (CLI arguments or config)')
        includes = args.include_dir + ([config_path.parent / p for p in config.get('include_dirs', [])] if config_path else [])
        stubs = args.stub + (resolve_files(config_path, config.get('stubs', [])) if config_path else [])
        includes = list(dict.fromkeys(p.resolve() for p in includes))
        stubs = list(dict.fromkeys(p.resolve() for p in stubs))
        defines = {k: str(v) for k, v in config.get('defines', {}).items()}
        defines.update(dict(x.split('=', 1) if '=' in x else (x, '1') for x in args.define))
        params = {k: str(v) for k, v in config.get('params', {}).items()}
        if args.command == 'warnings' and any('=' not in x for x in args.param):
            raise ConfigError('CLI: parameters require K=V')
        params.update(dict(x.split('=', 1) for x in args.param))
        if args.timeout is not None and (not math.isfinite(args.timeout) or args.timeout <= 0):
            raise ConfigError('timeout must be a positive finite number')
        selected = args.frontend or config.get('frontend', 'auto')
        options = dict(cache_dir=args.cache_dir, frontend=selected, yosys=args.yosys,
                       timeout=args.timeout or config.get('timeout', 60),
                       include_dirs=includes, stubs=stubs, defines=defines,
                       split_modules=config.get('split_modules', {}), params=params,
                       xilinx=args.xilinx or config.get('blackbox_primitives') == 'xilinx')
        if args.command == 'lint':
            from .lint import lint
            response = lint(files, top=args.top, include_dirs=includes, defines=defines, tool=args.tool,
                            limit=args.max_items, timeout=args.timeout or config.get('timeout', 60))
            print(json.dumps(response))
            return 0
        if args.command == 'warnings':
            from .warnings_cli import run
            response = run(files, top=top, options=options, config=config, config_path=config_path, out=args.out)
            if args.format == 'compact':
                from .compact import compact
                response['compact'] = compact(response)
            if response['status'] == 'error':
                prefix = f'{response["file"]}:{response["line"]}: ' if response.get('file') and response.get('line') else ''
                print(prefix + response['message'], file=sys.stderr)
            print(json.dumps(response))
            return 1 if response['status'] == 'error' else 0
        if args.command in ('inst', 'tb'):
            from .skeleton import run as run_skeleton
            return run_skeleton(args, config=config, config_path=config_path, root=root, files=files,
                                params=params, includes=includes, stubs=stubs, defines=defines,
                                options=options)
        if args.command in ('gen', 'regmap') or args.command in query_commands:
            from .generate import generate
            from .index import WorkspaceIndex, choose_top, resolve_design, rtl_files
            module = args.module or (config.get('working_top') if not args.top else None)
            if module and '.' in module:
                raise ConfigError('inherited instance selection: unavailable in v1')
            if module:
                top = module
            files = list(dict.fromkeys(p for item in files
                                       for p in (rtl_files(item.resolve()) if item.is_dir() else [item.resolve()])))
            if not files:
                raise ConfigError('gen requires an RTL file or directory (CLI arguments or config files)')
            libraries = list(stubs)
            if options['xilinx']:
                executable = shutil.which(args.yosys)
                if executable:
                    suite = Path(executable).resolve().parent.parent / 'share/yosys/xilinx'
                    libraries.extend(p for name in ('cells_sim.v', 'cells_xtra.v')
                                     if (p := suite / name).is_file())
            index = WorkspaceIndex.build(root, include_dirs=includes, defines=defines,
                                         extra_files=[*files, *libraries])
            refresh = None
            if getattr(args, 'edited_file', None):
                if not args.module or not config.get('large_designs'):
                    raise ConfigError('CLI:0: --edited-file requires --module and --large-designs')
                from .edit_refresh import edit_refresh_plan
                target_out = args.out or (config_path.parent / config.get('output_dir', 'docs/rtlviz')
                                         if config_path else Path('docs/rtlviz'))
                refresh = edit_refresh_plan(index, edited_file=args.edited_file, module=args.module,
                    files=files, top=config.get('top') or top, out_dir=target_out,
                    stubs=libraries, xilinx=options['xilinx'])
                if config.pop('clock_groups', None):
                    refresh['fast']['disclosures'] = ['Parent clock_groups are not applied to the standalone edited view.']
                files = list(map(Path, refresh['fast']['files']))
                # Full-top parameter overrides do not belong to a standalone child.
                params = dict(x.split('=', 1) for x in args.param)
                options['params'] = {**{k: str(v) for k, v in config.get('standalone_params', {}).items()}, **params}
            selection = (dict(module=top, reason='explicit selection', candidates=[top]) if top
                         else choose_top(index, files, args.cursor))
            top = selection['module']
            scope = 'standalone' if index.is_instantiated(top) else 'full'
            if refresh:
                scope = 'standalone'
            if scope == 'standalone':
                options['params'] = {**{k: str(v) for k, v in config.get('standalone_params', {}).items()}, **params}
            elif config.get('standalone_params'):
                raise ConfigError('standalone_params requires an instantiated module selected for standalone analysis')
            files, missing = resolve_design(index, files, top=top, stubs=libraries,
                                            xilinx=options['xilinx'])
            options['missing_modules'] = missing
            generated_stubs = {}
            if missing:
                from .frontend import digest
                directory = root / '.rtlviz/stubs'
                directory.mkdir(parents=True, exist_ok=True)
                for name, descriptor in missing.items():
                    path = directory / (digest([name, descriptor]) + '.json')
                    path.write_text(json.dumps(dict(module=name, **descriptor), indent=2) + '\n')
                    generated_stubs[name] = str(path)
            # Snapshot the effective CLI/config values, including discovered
            # sources. Run and presentation settings remain outside the recipe.
            config.update(top=top, files=list(map(str, files)), frontend=selected,
                          include_dirs=list(map(str, includes)), defines=defines,
                          stubs=list(map(str, stubs)), split_modules=options['split_modules'],
                          blackbox_primitives='xilinx' if options['xilinx'] else None,
                          timeout=options['timeout'])
            if scope == 'standalone':
                config.update(params={}, standalone_params=options['params'], working_top=top)
            else:
                config.update(params=options['params'])
            # A fresh request is a synchronous elaboration attempt. A known
            # failure returns immediately; there is no background job to await.
            if args.require_fresh:
                bound = args.fresh_timeout if args.fresh_timeout is not None else (args.timeout if args.timeout is not None else 30)
                if not math.isfinite(bound) or bound < 0:
                    raise ConfigError('fresh timeout must be finite and nonnegative')
                options['timeout'] = max(0.001, bound)
            out = args.out or (config_path.parent / config.get('output_dir', 'docs/rtlviz')
                               if config_path else Path('docs/rtlviz'))
            if refresh:
                out = Path(refresh['fast']['out_dir'])
            config['output_dir'] = str(out.resolve())
            config['timeout'] = options['timeout']
            if args.format == 'compact':
                from .compact_cli import run as run_compact
                response = run_compact(args, files, top, scope, config, options)
                print(json.dumps(response))
                return 1 if response.get('status') == 'error' else 0
            if args.command in query_commands:
                from .queries import query
                response = query(files, top=top, out_dir=out, scope=scope,
                                 mode='ports' if args.list_ports else args.command,
                                 source=args.source, target=args.target,
                                 config_snapshot=config, top_selection=selection, **options)
                print(json.dumps(response))
                return 0
            regmap_options = None
            if enable_regmap:
                spec = config.get('regmap', {})
                driver_dir = args.driver_dir or (config_path.parent / spec['driver_dir']
                                                if config_path and spec.get('driver_dir') else None)
                from .config import validate_bus_base
                bus_base = args.bus_base if args.bus_base is not None else spec.get('bus_base')
                validate_bus_base(bus_base, str(config_path or 'CLI'))
                regmap_options = dict(driver_dir=driver_dir, bus_base=bus_base)
                config['regmap'] = {**spec, 'bus_base': bus_base}
                if driver_dir:
                    config['regmap']['driver_dir'] = str(driver_dir.resolve())
            response, failure = generate(files, top=top, out_dir=out, scope=scope,
                                         config_snapshot=config, top_selection=selection, include_fsm=args.fsm,
                                         regmap_options=regmap_options,
                                         facts_diff=args.facts_diff,
                                         facts_dir=args.facts_dir,
                                         require_fresh=args.require_fresh, **options)
            response.update(top_selection=selection, unresolved_modules=missing,
                            generated_stubs=generated_stubs,
                            workspace_index=str(root / '.rtlviz/index.json'), config_snapshot=config)
            if refresh:
                response['edit_refresh'] = refresh
            if args.command == 'regmap' and response.get('page'):
                response['primary'] = response['page']
            if failure:
                print(str(failure), file=sys.stderr)
            print(json.dumps(response))
            return 1 if response['status'] == 'error' else 0
        if args.command == 'analyze':
            if config.get('analysis_budgets'):
                raise ConfigError('detailed analysis_budgets are unavailable in v1; use --analysis-timeout')
            if args.module:
                top = args.module
                options['params'] = {**{k: str(v) for k, v in config.get('standalone_params', {}).items()}, **params}
        result = elaborate(files, top=top, **options)
        if args.command == 'analyze':
            from .loader import load_design
            from .summary import SummaryAnalyzer
            scope = 'standalone' if args.module or config.get('scope_mode') == 'standalone' else 'full'
            design = load_design(result, top=top, scope=scope)
            serialized = design.to_dict()
            serialized['config_snapshot'] = config
            analysis = SummaryAnalyzer(serialized, timeout=args.analysis_timeout,
                                       v2=bool(config.get('large_designs'))).analyze(args.module or top)
            print(json.dumps(dict(status='ok', analysis=analysis, frontend=result.frontend,
                                  requested_frontend=result.requested_frontend,
                                  fallback_reason=result.fallback_reason,
                                  split_results=result.split_results)))
            return 0
        if args.command == 'fsm':
            from .fsm import analyze_fsm
            report = analyze_fsm(result, work_dir=args.cache_dir / 'fsm',
                                 yosys=args.yosys, timeout=options['timeout'])
            if args.out:
                args.out.mkdir(parents=True, exist_ok=True)
                (args.out / 'fsm.json').write_text(json.dumps(report, indent=2) + '\n')
                report['written'] = str((args.out / 'fsm.json').resolve())
            print(json.dumps(report))
            return 0
        print(json.dumps(dict(status='ok', netlist=str(result.netlist),
                              based_on_revision=result.revision, cache_hit=result.cache_hit,
                              frontend=result.frontend, requested_frontend=result.requested_frontend,
                              fallback_reason=result.fallback_reason, warnings=result.warnings,
                              split_results=result.split_results,
                              config_snapshot=config, log=str(result.log))))
        return 0
    except (FrontendError, OSError, ValueError, KeyError, TimeoutError, RecursionError) as exc:
        print(str(exc), file=sys.stderr)
        stage = ('config' if isinstance(exc, ConfigError) else
                 'analysis' if getattr(locals().get('args'), 'command', None) == 'analyze' and not isinstance(exc, FrontendError)
                 else 'yosys')
        location = getattr(exc, 'src', {})
        command_name = getattr(locals().get('args'), 'command', None)
        if command_name == 'diff' or (command_name is None and 'diff' in sys.argv[1:2]):
            stage = 'facts'
            location = dict(file=str(getattr(locals().get('args'), 'snapshot', None) or 'facts'), line=0)
        if command_name in query_commands | {'regmap', 'warnings', 'lint'} or (command_name is None and any(c in sys.argv[1:] for c in query_commands | {'regmap', 'warnings', 'lint'})):
            if not isinstance(exc, (FrontendError, ConfigError)):
                stage = command_name if command_name in {'regmap', 'warnings', 'lint'} else 'query'
            # Preserve located frontend/config messages in structured failures.
            match = re.search(r'([^\s:]+\.(?:svh|sv|vh|v|yaml|py)):(\d+)', str(exc))
            parsed_location = dict(file=match[1], line=int(match[2])) if match else None
            selected_args = locals().get('args')
            argument_files = getattr(selected_args, 'files', [])
            location = location or parsed_location or dict(
                file=str(argument_files[0] if argument_files else getattr(selected_args, 'config', None) or 'query'),
                line=None if command_name == 'warnings' else 0)
        warning_failure = {'warnings': []} if command_name == 'warnings' else {}
        response = dict(status='error', stage=stage, **warning_failure, **location, **getattr(exc, 'query_result', {}),
                              disclosures=getattr(exc, 'disclosures', []),
                              message=str(exc), frontend=getattr(exc, 'frontend', None),
                              fallback_reason=getattr(exc, 'fallback_reason', None))
        if getattr(locals().get('args'), 'format', None) == 'compact':
            from .compact import compact
            response['compact'] = compact(response)
        print(json.dumps(response))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
