"""One-shot inventory generation and last-successful per-module retention."""

from copy import deepcopy
from contextlib import contextmanager
import json
from pathlib import Path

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
                params=options.get('params', {}), defines=options.get('defines', {}),
                split_modules=options.get('split_modules', {}), xilinx=options.get('xilinx', False))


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
             require_fresh=False, **options):
    with publication_lock(Path(out_dir).resolve()):
        return _generate(files, top=top, out_dir=out_dir, scope=scope,
                         config_snapshot=config_snapshot, require_fresh=require_fresh, **options)


def _generate(files, *, top, out_dir, scope, config_snapshot, require_fresh, **options):
    out = Path(out_dir).resolve()
    previous = None
    saved = out / 'design_ir.json'
    if saved.exists():
        previous = json.loads(saved.read_text())
        if previous.get('top') != top or previous.get('scope') != scope:
            previous = None  # A different selection is not previous facts.
    request = semantic_request(files, top, options, scope)
    failure = None
    try:
        result = elaborate(files, top=top, **options)
        design = load_design(result, top=top, scope=scope).to_dict()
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
    except (FrontendError, OSError, ValueError) as exc:
        failure = exc if isinstance(exc, FrontendError) else FrontendError(str(exc))
        design = failed_design(previous, top=top, request=request, error=failure)
        design['config_snapshot'] = config_snapshot or {}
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
    return response, failure
