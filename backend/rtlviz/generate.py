"""One-shot inventory generation and last-successful per-module retention."""

from copy import deepcopy
from contextlib import contextmanager
import json
from pathlib import Path
import shutil

from . import ANALYZER_VERSION
from .frontend import FrontendError, digest, elaborate, file_hash, source_dependencies
from .ir import Design, Module
from .loader import load_design
from .render import render_design


@contextmanager
def publication_lock(out):
    """Serialize CLI publishers across elaboration and publication (Linux backend)."""
    import fcntl

    out.mkdir(parents=True, exist_ok=True)
    with (out / '.generation.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def hashes(paths):
    return {str(Path(p).resolve()): file_hash(Path(p)) if Path(p).is_file() else None
            for p in sorted(set(map(str, paths)))}


def semantic_request(files, top, options, scope):
    # Run limits, executable location and presentation do not enter value identity.
    return dict(files=[str(Path(p).resolve()) for p in files], top=top, scope=scope,
                analyzer=ANALYZER_VERSION,
                frontend=options.get('frontend', 'auto'),
                include_dirs=[str(Path(p).resolve()) for p in options.get('include_dirs', [])],
                stubs=[str(Path(p).resolve()) for p in options.get('stubs', [])],
                params=options.get('params', {}) if scope != 'standalone' else {},
                standalone_params=options.get('params', {}) if scope == 'standalone' else {},
                defines=options.get('defines', {}),
                split_modules=options.get('split_modules', {}), xilinx=options.get('xilinx', False),
                missing_modules=options.get('missing_modules', {}))


def inventory_environment(options):
    """Check tool/analyzer changes without invoking Yosys for a re-render."""
    import pyslang

    executable = shutil.which(options.get('yosys', 'yosys'))
    paths = [Path(__file__).with_name(name) for name in
             ('frontend.py', 'loader.py', 'regs.py', 'parameters.py', 'split.py', 'ir.py', 'generate.py')]
    paths.append(Path(__file__).parent / 'yosys/script.ys.j2')
    if executable:
        tool = Path(executable).resolve()
        paths.append(tool)
        suite = tool.parent.parent / 'share/yosys'
        paths.append(suite / 'plugins/slang.so')
        if options.get('xilinx'):
            paths.extend(suite / 'xilinx' / name for name in ('cells_sim.v', 'cells_xtra.v'))
    return dict(artifacts=hashes(paths), parser_version=getattr(pyslang, '__version__', None))


def header_inventory(files, options):
    directories = {Path(p).resolve().parent for p in [*files, *options.get('stubs', [])]}
    directories.update(Path(p).resolve() for p in options.get('include_dirs', []))
    return sorted({str(p.resolve()) for directory in directories
                   for suffix in ('*.vh', '*.svh') for p in directory.rglob(suffix) if p.is_file()})


def reusable_inventory(design, request, environment, headers):
    return (design and design.get('status') == 'fresh' and
            design.get('semantic_request') == request and
            design.get('inventory_environment') == environment and
            design.get('header_inventory') == headers and
            hashes(design.get('input_manifest', {})) == design.get('input_manifest'))


def failed_design(previous, *, top, request, error):
    if previous is None:
        manifest = hashes(request['files'] + request['stubs'])
        current = digest([request, manifest])
        module = Module(top, top, status='failed', current_revision=current,
                        frontend=error.frontend or request['frontend'],
                        requested_frontend=request['frontend'])
        design = Design(top, {top: module}, None, current,
                        error.frontend or request['frontend'], request['frontend'], status='failed',
                        scope=request['scope']).to_dict()
        design.update(input_manifest=manifest, semantic_request=request)
        design['modules'][top]['error'] = str(error)
    else:
        design = deepcopy(previous)
        saved = design.get('input_manifest', {})
        manifest = hashes(saved)
        # Detect newly added files as well as edits/deletions of previous inputs.
        manifest.update(hashes(request['files'] + request['stubs']))
        changed = sorted(p for p in saved.keys() | manifest.keys() if saved.get(p) != manifest.get(p))
        current = digest([request, manifest])
        config_changed = request != design.get('semantic_request')
        # Includes/stubs and unowned files conservatively invalidate all modules.
        owned = {p for m in design['modules'].values() for p in m.get('elaboration_inputs', [])}
        shared_change = any(p not in owned or p in request['stubs'] for p in changed)
        affected = {k for k, m in design['modules'].items()
                    if config_changed or shared_change or
                    set(m.get('elaboration_inputs', [])) & set(changed)}
        if not changed or not saved:
            affected = set(design['modules'])  # tool failure or unknown dependency
        # A separate child analysis affects the corresponding parent signature.
        for record in design.get('split_results', []):
            if record['child_key'] in affected:
                affected.add(record['parent_type'])
        while True:
            ancestors = {k for k, m in design['modules'].items()
                         if any(i['module'] in affected for i in m.get('instances', []))}
            if ancestors <= affected:
                break
            affected.update(ancestors)
        for key, module in design['modules'].items():
            if key in affected:
                module.update(status='stale' if module.get('based_on_revision') else 'failed',
                              current_revision=current, changed_files=changed, error=str(error))
            elif module.get('based_on_revision'):
                # An edit may have been reverted since the preceding failure.
                # Its successful dependency manifest is authoritative again.
                module.update(status='fresh', current_revision=module['based_on_revision'],
                              changed_files=[], error=None)
        design.update(current_revision=current, changed_files=changed, status='stale'
                      if design.get('based_on_revision') else 'failed')
        # Keep the successful input manifest/request. Multiple failed edits must
        # compare against the facts' revision, not against the previous failure.
    design['error'] = str(error)
    return design


def generate(files, *, top, out_dir, scope='full', config_snapshot=None,
             require_fresh=False, top_selection=None, include_fsm=False, inventory_only=False,
             regmap_options=None, facts_diff=False, facts_dir=None, **options):
    with publication_lock(Path(out_dir).resolve()):
        return _generate(files, top=top, out_dir=out_dir, scope=scope,
                         config_snapshot=config_snapshot, require_fresh=require_fresh,
                         top_selection=top_selection, include_fsm=include_fsm,
                         inventory_only=inventory_only, regmap_options=regmap_options,
                         facts_diff=facts_diff, facts_dir=facts_dir, **options)


def _generate(files, *, top, out_dir, scope, config_snapshot, require_fresh, top_selection=None,
              include_fsm=False, inventory_only=False, regmap_options=None, facts_diff=False,
              facts_dir=None, **options):
    out = Path(out_dir).resolve()
    previous = None
    saved = out / 'design_ir.json'
    if saved.exists():
        previous = json.loads(saved.read_text())
        if previous.get('top') != top or previous.get('scope') != scope:
            previous = None  # A different selection is not previous facts.
    request = semantic_request(files, top, options, scope)
    environment = inventory_environment(options)
    headers = header_inventory(files, options)
    inventory_cache = Path(options.get('cache_dir', '.rtlviz/cache')) / (digest(request) + '.inventory.json')
    cached = previous
    if not reusable_inventory(cached, request, environment, headers):
        try:
            cached = json.loads(inventory_cache.read_text())
        except (OSError, ValueError):
            cached = None
    failure = None
    try:
        # A cached inventory without FSM facts cannot serve an --fsm request.
        if reusable_inventory(cached, request, environment, headers) and (
                not include_fsm or cached.get('fsm_analysis')):
            design = deepcopy(cached)
            design.pop('register_map', None)  # Derived separately from inventory identity.
            if not include_fsm:
                design.pop('fsm_analysis', None)
            design['config_snapshot'] = config_snapshot or {}
            if inventory_only:
                return design, None
            return publish_inventory(design, out, top, top_selection, options, None, require_fresh,
                                     regmap_options, facts_diff, facts_dir)
        result = elaborate(files, top=top, **options)
        design = load_design(result, top=top, scope=scope).to_dict()
        if include_fsm:
            from .fsm import analyze_fsm
            design['fsm_analysis'] = analyze_fsm(result,
                work_dir=Path(options.get('cache_dir', '.rtlviz/cache')) / 'fsm',
                yosys=options.get('yosys', 'yosys'), timeout=options.get('timeout', 60))
        metadata_file = result.netlist.with_suffix('.metadata.json')
        metadata = json.loads(metadata_file.read_text()) if metadata_file.exists() else {}
        dependencies = set(metadata.get('dependencies', {}))
        dependencies.update(str(Path(p).resolve()) for p in files)
        dependencies.update(str(Path(p).resolve()) for p in options.get('stubs', []))
        for module in design['modules'].values():
            if not module.get('reachable', True):
                continue
            sources = [Path(p) for p in module['elaboration_inputs'] if Path(p).is_file()]
            if sources:
                inputs = source_dependencies(sources, options.get('include_dirs', []), options.get('defines', {}))
                module['elaboration_inputs'] = sorted(set(module['elaboration_inputs']) | set(map(str, inputs)))
                dependencies.update(map(str, inputs))
        design.update(input_manifest=hashes(dependencies), semantic_request=request,
                      config_snapshot=config_snapshot or {})
        # Detect edits between elaboration and publication using the frontend's
        # successful dependency inventory, including external includes.
        if any(design['input_manifest'].get(p) != h for p, h in metadata.get('dependencies', {}).items()):
            raise FrontendError('RTL inputs changed before inventory publication; retry')
        design.update(inventory_environment=environment, header_inventory=headers)
        inventory_cache.parent.mkdir(parents=True, exist_ok=True)
        # Output locks serialize one publication directory; unique atomic cache
        # staging also supports simultaneous publications to different outputs.
        import os
        import tempfile
        with tempfile.NamedTemporaryFile(dir=inventory_cache.parent, delete=False) as staged:
            staged.write(json.dumps(design, indent=2).encode())
            temporary = staged.name
        os.replace(temporary, inventory_cache)
    except (FrontendError, OSError, ValueError) as exc:
        failure = exc if isinstance(exc, FrontendError) else FrontendError(str(exc))
        design = failed_design(previous, top=top, request=request, error=failure)
        design['config_snapshot'] = config_snapshot or {}
    if inventory_only:
        if failure:
            raise failure  # Query publication never silently uses retained stale facts.
        return design, None
    return publish_inventory(design, out, top, top_selection, options, failure, require_fresh,
                             regmap_options, facts_diff, facts_dir)


def publish_inventory(design, out, top, top_selection, options, failure, require_fresh,
                      regmap_options=None, facts_diff=False, facts_dir=None):
    design['top_selection'] = top_selection
    design['summary_cache_dir'] = str(options.get('cache_dir', '.rtlviz/cache'))
    if (not failure and design.get('config_snapshot', {}).get('large_designs') and
            design.get('config_snapshot', {}).get('clock_groups')):
        from .summary import SummaryAnalyzer
        SummaryAnalyzer(design, v2=True)  # Located validation failures must exit nonzero.
    design['unresolved_modules'] = options.get('missing_modules', {})
    design.pop('register_map', None)
    if regmap_options is not None and not failure and design.get('status') == 'fresh':
        from .regmap import register_map
        design['register_map'] = register_map(design, **regmap_options)
    elif regmap_options is not None:
        design['register_map'] = dict(modules={}, entries=[], disclosures=[
            'Register map unavailable: elaboration failed; retained inventory is not current register-map evidence.'],
            frontend=design.get('frontend'), split_results=design.get('split_results', []))
    from .facts_store import publish_facts
    publish_facts(design, directory=facts_dir or Path('.rtlviz/facts'),
                  cache_dir=options.get('cache_dir'), page_changes=facts_diff)
    pages = render_design(design, out)
    stale = design['status'] != 'fresh'
    response = dict(status='error' if failure or (require_fresh and stale) else 'ok',
                    primary=pages[top], pages=pages, stale=stale,
                    based_on_revision=design['based_on_revision'],
                    current_revision=design['current_revision'], changed_files=design['changed_files'],
                    frontend=design['frontend'], requested_frontend=design['requested_frontend'],
                    fallback_reason=design.get('fallback_reason'),
                    split_results=design.get('split_results', []),
                    scope=design['scope'], warnings=design['warnings'])
    if failure:
        response.update(stage='yosys', message=str(failure))
    if 'register_map' in design:
        response.update(regmap=design['register_map'], page=str(out / 'regmap.md'))
    return response, failure
