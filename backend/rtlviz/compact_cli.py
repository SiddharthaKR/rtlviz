"""Additive compact CLI adapter. The stdout envelope remains one JSON object."""
from time import monotonic
from .agent_api import execute_bounded as execute
from .compact import compact


def run(args, files, top, scope, config, options):
    started = monotonic()
    cfg = dict(config)
    if args.command == 'regmap' or getattr(args, 'regmap', False):
        spec = dict(cfg.get('regmap', {}))
        if args.driver_dir:
            spec['driver_dir'] = str(args.driver_dir.resolve())
        elif spec.get('driver_dir') and args.config:
            spec['driver_dir'] = str((args.config.resolve().parent / spec['driver_dir']).resolve())
        if args.bus_base is not None:
            spec['bus_base'] = args.bus_base
        cfg['regmap'] = spec
        from .config import validate_bus_base
        validate_bus_base(spec.get('bus_base'), 'CLI')
    operation = 'summary' if args.command == 'gen' else args.command
    if getattr(args, 'list_ports', False):
        operation = 'ports'
    result = execute(operation, files=list(map(str, files)), top=top,
        source=getattr(args, 'source', None), target=getattr(args, 'target', None),
        include_fsm=getattr(args, 'fsm', False),
        require_complete=getattr(args, 'require_complete', False),
        require_fresh=args.require_fresh, timeout=options['timeout'], cache_dir=args.cache_dir,
        _prepared=(files, top, scope, cfg, options))
    if getattr(args, 'regmap', False) and args.command == 'gen' and not result.get('error'):
        report = execute('regmap', files=list(map(str, files)), top=top,
            require_fresh=args.require_fresh, timeout=max(0, options['timeout'] - (monotonic() - started)), cache_dir=args.cache_dir,
            _prepared=(files, top, scope, cfg, options))
        result['regmap'] = report
        if report.get('error') or report.get('status') == 'error':
            result.update(status='error', error=True, message=report.get('message'),
                          file=report.get('file'), line=report.get('line'))
    result['compact'] = compact(result)
    return result
