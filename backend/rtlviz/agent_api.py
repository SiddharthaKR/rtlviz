"""Direct Python operations shared by compact CLI and MCP (no CLI subprocess)."""
from dataclasses import asdict
import json
import math
from pathlib import Path
import re
import shutil
from time import monotonic

from .config import CATEGORIES, ConfigError, effective_config, load_config, resolve_files
from .frontend import FrontendError, digest
from .generate import generate, hashes, semantic_request, publication_lock
from .render import atomic_write


def config_recipe(path):
    """Category-1 values only: a presentation edit is not an RTL revision."""
    if not path:
        return None
    try:
        cfg = load_config(Path(path), allow_regmap=True, allow_warnings=True)
        return {k: v for k, v in cfg.items() if CATEGORIES.get(k) == 'semantic'}
    except (OSError, ValueError) as exc:
        return {'unavailable': str(exc)}


def prepare(files=None, config=None, top=None, module=None, params=None,
            frontend=None, cache_dir='.rtlviz/cache', timeout=30, operation='ports'):
    """Use P3 discovery and the same frontend options as the CLI."""
    if not math.isfinite(timeout) or timeout <= 0:
        raise ConfigError('timeout must be positive and finite')
    config_path = Path(config).resolve() if config else None
    cfg = load_config(config_path, allow_regmap=True, allow_warnings=True) if config_path else effective_config({})
    # Deferred analysis assumptions are never silently applied to P5a timing.
    for key in ('port_qformats', 'analysis_budgets', 'scope_mode', 'boundary_root'):
        if cfg.get(key):
            raise ConfigError(f'{config_path or "request"}:0: {key} unavailable in this operation')
    if cfg.get('clock_groups') and operation in {'path', 'summary'}:
        raise ConfigError(f'{config_path or "request"}:0: clock_groups supported only by rtl_warnings; timing equivalence unavailable')
    sources = [Path(p).resolve() for p in (files or [])]
    if not sources and config_path:
        sources = resolve_files(config_path, cfg.get('files', []))
    from .index import WorkspaceIndex, choose_top, resolve_design, rtl_files
    sources = list(dict.fromkeys(p for item in sources for p in
                   (rtl_files(item) if item.is_dir() else [item])))
    if not sources:
        raise ConfigError(f'{config_path or "request"}:0: files or config with files required')
    missing = next((p for p in sources if not p.is_file()), None)
    if missing:
        raise ConfigError(f'{missing}:0: source file not found')
    if files and config_path and cfg.get('files'):
        configured = {p for item in resolve_files(config_path, cfg['files'])
                      for p in (rtl_files(item) if item.is_dir() else [item])}
        if not configured & set(sources):
            raise ConfigError(f'{sources[0]}:0: files are not part of the design in {config_path.name}; '
                              'omit config to analyse these files on their own, or omit files to use the configured design')
    root = config_path.parent if config_path else Path.cwd().resolve()
    base = config_path.parent if config_path else root
    includes = [(base / p).resolve() for p in cfg.get('include_dirs', [])]
    stubs = resolve_files(config_path, cfg.get('stubs', [])) if config_path else [Path(p).resolve() for p in cfg.get('stubs', [])]
    libraries = list(stubs)
    xilinx = cfg.get('blackbox_primitives') == 'xilinx'
    if xilinx and (executable := shutil.which('yosys')):
        suite = Path(executable).resolve().parent.parent / 'share/yosys/xilinx'
        libraries.extend(p for name in ('cells_sim.v', 'cells_xtra.v') if (p := suite / name).is_file())
    selected = module or top or cfg.get('working_top') or cfg.get('top')
    index = WorkspaceIndex.build(root, include_dirs=includes, defines=cfg['defines'], extra_files=[*sources, *libraries])
    selected = selected or choose_top(index, sources, None)['module']
    if '.' in selected:
        raise ConfigError('request:0: inherited instance selection unavailable; select top and use hierarchical signal names')
    scope = 'standalone' if index.is_instantiated(selected) else 'full'
    sources, missing_modules = resolve_design(index, sources, top=selected, stubs=libraries, xilinx=xilinx)
    effective_params = {**(cfg.get('standalone_params', {}) if scope == 'standalone' else {}),
                        **cfg.get('params', {}), **(params or {})}
    chosen_frontend = frontend or cfg['frontend']
    if chosen_frontend not in {'auto', 'slang', 'verilog'}:
        raise ConfigError('request:0: frontend must be auto, slang or verilog')
    options = dict(cache_dir=Path(cache_dir), frontend=chosen_frontend, timeout=timeout,
                   include_dirs=includes, stubs=stubs, defines=cfg['defines'],
                   params={k: str(v) for k, v in effective_params.items()},
                   split_modules=cfg.get('split_modules', {}), xilinx=xilinx,
                   missing_modules=missing_modules)
    cfg.update(top=selected, files=list(map(str, sources)), frontend=chosen_frontend)
    return sources, selected, scope, cfg, options


def _perform(operation, design, files, top, scope, cfg, options, directory, args):
    if operation == 'ports':
        module = design['modules'][top]
        return dict(modules={top: {k: module[k] for k in ('src', 'parameters', 'ports', 'instances',
            'based_on_revision', 'current_revision', 'changed_files', 'status') if k in module}})
    if operation in {'cone', 'load'}:
        from .structural import structural_query
        if not (args.get('signal') or args.get('target')):
            raise ConfigError('request:0: cone/load requires signal (CLI --of)')
        return structural_query(design, args.get('signal') or args.get('target'),
                                mode=operation, depth=args.get('depth', 32))
    if operation == 'path':
        from .queries import query
        if not args.get('source') or not args.get('target'):
            raise ConfigError('request:0: path requires source and target')
        return query(files, top=top, mode='path', source=args.get('source'), target=args.get('target'),
                     scope=scope, out_dir=directory / 'path', config_snapshot=cfg, **options)
    if operation == 'summary':
        from .diagram_sections import module_blocks
        model, analysis = module_blocks(design, top, cfg.get('blocks'), timeout=min(5, options['timeout']))
        return {**analysis, 'blocks': [asdict(b) for b in model.blocks],
                'modules': {top: design['modules'][top]},
                'warnings': [*analysis.get('warnings', []), *design.get('warnings', [])]}
    if operation == 'regmap':
        from .regmap import register_map
        spec = cfg.get('regmap', {})
        driver = spec.get('driver_dir')
        if driver and args.get('config'):
            driver = Path(args['config']).resolve().parent / driver
        return register_map(design, driver_dir=driver, bus_base=spec.get('bus_base'))
    if operation == 'warnings':
        from .cdc import warnings_report
        report = warnings_report(design, clock_groups=cfg.get('clock_groups', {}),
            config_location=str(args.get('config') or 'request') + ':1',
            include_dirs=options['include_dirs'], defines=options['defines'])
        signal = args.get('signal')
        if signal:
            # Narrow to warnings that name the signal as a net, register or
            # message token (exact identifier match, hierarchical tail allowed).
            leaf = signal.rsplit('.', 1)[-1]
            token = re.compile(r'(?<![\w$])' + re.escape(leaf) + r'(?![\w$])')
            fields = ('input_net', 'output_net', 'net', 'source_register', 'destination_register',
                      'source', 'destination', 'message', 'instance_path')
            total = len(report['warnings'])
            report['warnings'] = [w for w in report['warnings']
                                  if any(token.search(str(w.get(f, ''))) for f in fields)]
            report['filter'] = dict(signal=signal, matched=len(report['warnings']), total=total)
        errors = [w for w in report['warnings'] if w['severity'] == 'error']
        if errors:
            report.update(status='error', file=errors[0]['file'], line=errors[0]['line'], message=errors[0]['message'])
        return report
    if operation == 'fsm':
        # generate(include_fsm=True) calls the accepted analyze_fsm API.
        return design['fsm_analysis']
    raise ConfigError('request:0: unknown operation ' + operation)


def execute(operation, *, files=None, config=None, top=None, module=None, params=None,
            frontend=None, require_fresh=False, require_complete=False, timeout=30,
            cache_dir='.rtlviz/cache', _prepared=None, _failure=None, **args):
    """Return facts or a located error; retain only an identical projection.

    Run limits and presentation choices never enter semantic revision identity.
    Successful projections are saved separately so timing failure cannot prevent
    a structural or ports answer. No stale fallback exists on first use.
    """
    started = monotonic()
    request = dict(operation=operation, files=files, config=config, top=top, module=module,
                   params=params, frontend=frontend, **args)
    if _prepared:
        pf, pt, ps, pc, po = _prepared
        request['prepared'] = semantic_request(pf, pt, po, ps)
    directory = Path(cache_dir) / 'agent' / digest(request)
    saved = directory / 'projection.json'
    previous = None
    try:
        previous = json.loads(saved.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        pass
    try:
        if _failure:
            raise TimeoutError(_failure)
        sources, selected, scope, cfg, options = _prepared or prepare(files, config, top, module, params,
            frontend, cache_dir, timeout, operation)
        options = dict(options)
        if args.get('instance_path'):
            if operation != 'path':
                raise ConfigError('request:0: instance_path is supported for path queries')
            prefix = args['instance_path'].removeprefix(selected + '.')
            if prefix == selected:
                prefix = ''
            args = dict(args)
            for endpoint in ('source', 'target'):
                if args.get(endpoint) and prefix and not args[endpoint].startswith(prefix + '.'):
                    args[endpoint] = prefix + '.' + args[endpoint]
        remaining = timeout - (monotonic() - started)
        if remaining <= 0:
            raise TimeoutError('request:0: freshness timeout during discovery')
        options['timeout'] = remaining
        if operation == 'lint':
            if options.get('params'):
                raise ConfigError('request:0: lint parameter overrides unavailable in the accepted P12 API; use explicit RTL parameterization')
            from .lint import lint
            from .frontend import source_dependencies
            manifest = hashes(source_dependencies(sources, options['include_dirs'], options['defines']))
            revision = digest([manifest, options['defines'], selected])
            result = lint(sources, top=selected, include_dirs=options['include_dirs'], defines=options['defines'],
                          tool=args.get('tool', 'auto'), limit=args.get('limit', 10), timeout=remaining)
            design = dict(based_on_revision=revision, current_revision=revision, input_manifest=manifest,
                          scope=scope, modules={}, semantic_request={})
        else:
            design, _ = generate(sources, top=selected, scope=scope, out_dir=directory,
                config_snapshot=cfg, inventory_only=True,
                include_fsm=operation == 'fsm' or args.get('include_fsm', False), **options)
            remaining = timeout - (monotonic() - started)
            if remaining <= 0:
                raise TimeoutError('request:0: freshness timeout after elaboration')
            options['timeout'] = remaining
            result = _perform(operation, design, sources, selected, scope, cfg, options, directory,
                              dict(config=config, **args))
            if operation == 'regmap':
                design['input_manifest'].update(result.get('driver_diff', {}).get('driver_manifest', {}))
            if operation == 'summary' and args.get('include_fsm'):
                result['fsm_analysis'] = design['fsm_analysis']
        if hashes(design['input_manifest']) != design['input_manifest']:
            raise FrontendError('request:0: inputs changed during tool operation; retry')
        if monotonic() - started > timeout:
            raise TimeoutError('request:0: request timeout')
        result.update(stale=False, based_on_revision=design['based_on_revision'],
                      current_revision=design['current_revision'], changed_files=[],
                      scope_mode=scope, boundary_root=selected, frontend=design.get('frontend'),
                      split_results=design.get('split_results', []))
        result.setdefault('status', 'ok')
        result.setdefault('disclosures', [])
        result['disclosures'] += ['condition timing not analyzed',
                                  'parent context not applied; child conditions/enables retain local names']
        if design.get('split_results'):
            result['disclosures'].append('design-in-parts frontend provenance')
        if cfg.get('clock_groups') and operation != 'warnings':
            result['disclosures'].append('configured clock_groups not applied to this structural projection; no clock-equivalence claim')
        if require_complete:
            incomplete = [name for name, pair in result.get('pairs', {}).items()
                          if pair.get('unmodeled_routes') or pair.get('analysis_incomplete') or
                          pair.get('kind_provisional') or pair.get('delays_provisional') or
                          (pair.get('gates') and not pair.get('conditions'))]
            if result.get('structural_truncated'):
                incomplete.append('structural traversal budget')
            if incomplete:
                return {**result, 'status': 'error', 'error': True, 'file': str(sources[0]), 'line': 0,
                        'message': 'incomplete requested facts (unmodeled routes, provisional analysis, or condition timing not analyzed): ' + ', '.join(incomplete)}
        directory.mkdir(parents=True, exist_ok=True)
        with publication_lock(directory):
            atomic_write(saved, json.dumps(dict(facts=result, design=design,
                                                config_recipe=config_recipe(config))).encode())
        return result
    except Exception as exc:
        # Tool boundary: failures from frontend, discovery and third-party
        # libraries become tool errors, never terminate the stdio server.
        message = str(exc)
        location = getattr(exc, 'src', {}) or {}
        match = re.search(r'(.+?\.(?:svh|sv|vh|v|yaml|py)):(\d+)', message)
        location = location or (dict(file=match[1], line=int(match[2])) if match else
            dict(file=str((files or [config or 'request'])[0]), line=0))
        result = dict(status='error', error=True, message=message, **location,
                      stale=False, based_on_revision=None, current_revision=None, changed_files=[])
        if 'design' in locals():
            result.update(based_on_revision=design.get('based_on_revision'),
                          current_revision=design.get('current_revision'),
                          changed_files=design.get('changed_files', []),
                          scope_mode=design.get('scope'), boundary_root=design.get('top'))
        if previous:
            old = previous['design']
            current = hashes(old['input_manifest'])
            changed = sorted(p for p in current if current[p] != old['input_manifest'][p])
            new_config = config_recipe(config)
            config_changed = new_config != previous.get('config_recipe')
            if config_changed and config:
                changed.append(str(Path(config).resolve()))
            revision = digest([old.get('semantic_request'), current, new_config]) if changed else old['based_on_revision']
            metadata = dict(stale=True, based_on_revision=old['based_on_revision'],
                            current_revision=revision, changed_files=changed)
            if not require_fresh and not require_complete:
                result = {**previous['facts'], **metadata, 'status': 'ok', 'error': False,
                          'stale_reason': message,
                          'disclosures': [*previous['facts'].get('disclosures', []), 'stale retained facts: ' + message]}
                if 'modules' in result and operation in {'ports', 'summary'}:
                    result['modules'] = {k: {**m, 'status': 'stale',
                        'based_on_revision': m.get('based_on_revision', metadata['based_on_revision']),
                        'current_revision': revision, 'changed_files': changed}
                        for k, m in result['modules'].items()}
            else:
                result.update(**metadata, message='stale-result error: current facts unavailable: ' + message)
        elif require_fresh:
            result['message'] = 'stale-result error: no current successful result: ' + message
        return result


def _worker(connection, operation, arguments, result_path):
    """Worker process: Python API calls only; never a CLI subprocess."""
    from contextlib import redirect_stdout
    import os
    import sys
    os.setsid()
    try:
        with redirect_stdout(sys.stderr):
            result = execute(operation, **arguments)
            atomic_write(Path(result_path), json.dumps(result).encode())
            connection.send(True)  # Small atomic completion message, never facts.
    finally:
        connection.close()


def execute_bounded(operation, **arguments):
    """Enforce one wall-clock budget, including discovery and derived analysis.

    The existing backend is Linux-only (publication uses fcntl). A forked Python
    worker lets us stop any blocking frontend/index/analysis without leaving a
    timed-out thread publishing results after the caller has received an error.
    """
    import multiprocessing
    timeout = arguments.get('timeout', 30)
    if not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or timeout <= 0:
        return dict(status='error', error=True, message='request:0: timeout must be positive and finite',
                    file='request', line=0, stale=False, based_on_revision=None,
                    current_revision=None, changed_files=[])
    import os
    import tempfile
    directory = Path(arguments.get('cache_dir', '.rtlviz/cache')) / 'agent/jobs'
    result_path = None
    try:
        directory.mkdir(parents=True, exist_ok=True)
        descriptor, result_path = tempfile.mkstemp(dir=directory, suffix='.json')
        os.close(descriptor)
        context = multiprocessing.get_context('fork')
        read, write = context.Pipe(duplex=False)
        process = context.Process(target=_worker, args=(write, operation, arguments, result_path), daemon=True)
    except Exception as exc:
        if result_path:
            Path(result_path).unlink(missing_ok=True)
        return execute(operation, **arguments, _failure='request:0: worker setup failed: ' + str(exc))
    started = monotonic()
    def stop():
        import os
        import signal
        if process.is_alive():
            try:
                if os.getpgid(process.pid) == process.pid:
                    os.killpg(process.pid, signal.SIGTERM)
                else:
                    process.terminate()
            except ProcessLookupError:
                pass
            process.join(timeout=0.1)
            if process.is_alive():
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.kill()
                process.join(timeout=0.1)
    try:
        process.start()
        write.close()
        if read.poll(max(0, timeout - (monotonic() - started))):
            try:
                if read.recv() and monotonic() - started <= timeout:
                    return json.loads(Path(result_path).read_text(encoding='utf-8'))
            except EOFError:
                pass
        stop()
        return execute(operation, **arguments,
                       _failure=f'request:0: shared freshness/completeness timeout or worker failure after {timeout} s')
    except Exception as exc:
        return execute(operation, **arguments, _failure='request:0: worker failed: ' + str(exc))
    finally:
        stop()
        if process.pid is not None:
            process.join(timeout=0.1)
        read.close()
        write.close()
        Path(result_path).unlink(missing_ok=True)
        Path(result_path + '.tmp').unlink(missing_ok=True)
