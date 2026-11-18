"""Phase 11 shared inputs: source resolution, freshness and interface facts.

Instance templates and testbench skeletons read only the elaborated IR. A
successful elaboration is fresh by construction. When elaboration fails, the
last successful IR retained for the same (module, scope) supplies stale facts
with explicit revision metadata; generation refuses them unless the caller
passes --allow-stale. Interface facts (ports, widths, signedness, parameters)
must be complete; unknown values are refused, never invented.
"""

from copy import deepcopy
import json
import os
from pathlib import Path
import re
import shutil
import tempfile

from .config import ConfigError
from .frontend import FrontendError, digest, elaborate, source_dependencies
from .generate import failed_design, hashes, semantic_request
from .loader import load_design


IDENTIFIER = re.compile(r'[A-Za-z_][A-Za-z0-9_$]*')
SV_KEYWORDS = frozenset('''
always always_comb always_ff always_latch and assign automatic begin bit buf byte case
casex casez cmos const default defparam disable do else end endcase endfunction endgenerate
endmodule endtask enum event for force forever fork function generate genvar if initial
inout input int integer interface join localparam logic longint module nand negedge nmos
nor not or output parameter posedge real realtime reg release repeat return shortint
signed string struct supply0 supply1 table task time tri type typedef union unique
unsigned var void wait while wire xor xnor
'''.split())


class SkeletonRefusal(Exception):
    """A generation request that must fail with a structured JSON error."""

    def __init__(self, code, message, **fields):
        super().__init__(message)
        self.code, self.fields = code, fields


def identifier(name):
    """Escape non-simple identifiers instead of renaming RTL signals."""
    if IDENTIFIER.fullmatch(name) and name not in SV_KEYWORDS:
        return name
    return '\\' + name + ' '


def retained_path(cache_dir, module, scope):
    return Path(cache_dir) / f'{digest(["p11-retained", module, scope])}.skeleton.json'


def store_retained(path, design):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile('w', encoding='utf-8', newline='\n', dir=path.parent,
                                     delete=False) as staged:
        json.dump(design, staged, indent=2)
        temporary = staged.name
    os.replace(temporary, path)


def load_retained(candidates, module, scope):
    for path in candidates:
        try:
            design = json.loads(Path(path).read_text())
        except (OSError, ValueError):
            continue
        record = design.get('modules', {}).get(module)
        if (design.get('top') == module and design.get('scope') == scope and record
                and record.get('based_on_revision')):
            return design
    return None


def resolve_inputs(args, *, config, config_path, root, files, params, includes, stubs, defines, options):
    """Mirror `gen` source discovery for one selected module (standalone or full)."""
    from .index import WorkspaceIndex, resolve_design, rtl_files

    module = args.module or args.top or config.get('working_top') or config.get('top')
    if not module:
        raise ConfigError(f'{args.command} requires --module')
    if '.' in module:
        raise ConfigError('inherited instance selection: unavailable (requires inherited working_top)')
    files = list(dict.fromkeys(p for item in files
                               for p in (rtl_files(item.resolve()) if item.is_dir() else [item.resolve()])))
    if not files:
        raise ConfigError(f'{args.command} requires an RTL file or directory (CLI arguments or config files)')
    libraries = list(stubs)
    if options['xilinx']:
        executable = shutil.which(options.get('yosys', 'yosys'))
        if executable:
            suite = Path(executable).resolve().parent.parent / 'share/yosys/xilinx'
            libraries.extend(p for name in ('cells_sim.v', 'cells_xtra.v') if (p := suite / name).is_file())
    index = WorkspaceIndex.build(root, include_dirs=includes, defines=defines, extra_files=[*files, *libraries])
    # A testbench (port-less module with a delayed initial block, e.g. a
    # generated tb_<M>) is not a design parent; as in choose_top, its
    # instantiation does not turn the selected module into a standalone scope.
    instantiated = any(instance['module'] == module for record in index.records.values()
                       for parent in record['modules'] if not parent['testbench']
                       for instance in parent['instances'])
    scope = 'standalone' if instantiated else 'full'
    options = dict(options)
    if scope == 'standalone':
        options['params'] = {**{k: str(v) for k, v in config.get('standalone_params', {}).items()}, **params}
    files, missing = resolve_design(index, files, top=module, stubs=libraries, xilinx=options['xilinx'])
    options['missing_modules'] = missing
    return module, scope, files, options


def obtain_design(module, scope, files, options, *, output_dir=None):
    """Return (design dict, failure or None). Raise FrontendError without retained facts."""
    cache_dir = Path(options.get('cache_dir', '.rtlviz/cache'))
    request = semantic_request(files, module, options, scope)
    retained = retained_path(cache_dir, module, scope)
    try:
        result = elaborate(files, top=module, **options)
        design = load_design(result, top=module, scope=scope).to_dict()
        metadata_file = result.netlist.with_suffix('.metadata.json')
        metadata = json.loads(metadata_file.read_text()) if metadata_file.exists() else {}
        dependencies = set(metadata.get('dependencies', {}))
        dependencies.update(str(Path(p).resolve()) for p in [*files, *options.get('stubs', [])])
        for record in design['modules'].values():
            if not record.get('reachable', True):
                continue
            sources = [Path(p) for p in record['elaboration_inputs'] if Path(p).is_file()]
            if sources:
                inputs = source_dependencies(sources, options.get('include_dirs', []), options.get('defines', {}))
                record['elaboration_inputs'] = sorted(set(record['elaboration_inputs']) | set(map(str, inputs)))
                dependencies.update(map(str, inputs))
        design.update(input_manifest=hashes(dependencies), semantic_request=request)
        store_retained(retained, design)
        return design, None
    except (FrontendError, OSError, ValueError) as exc:
        failure = exc if isinstance(exc, FrontendError) else FrontendError(str(exc))
        candidates = [retained] + ([Path(output_dir) / 'design_ir.json'] if output_dir else [])
        previous = load_retained(candidates, module, scope)
        if previous is None:
            raise failure
        return failed_design(deepcopy(previous), top=module, request=request, error=failure), failure


def freshness(design, module):
    record = design['modules'][module]
    stale = record.get('status') != 'fresh'
    return dict(stale=stale, status=record.get('status'),
                based_on_revision=record.get('based_on_revision'),
                current_revision=record.get('current_revision') or design.get('current_revision'),
                changed_files=record.get('changed_files', []) if stale else [],
                error=record.get('error') if stale else None)


def interface(design, module):
    """Complete ports and parameters, or a list of explicit problems."""
    record = design['modules'][module]
    problems = []
    if record.get('blackbox') or any('port widths and directions unknown' in w for w in record.get('warnings', [])):
        problems.append(f'{module}: interface unavailable (blackbox or generated missing-module stub)')
    if record.get('parameter_source') == 'unavailable':
        problems.append(f'{module}: elaborated parameter values unavailable')
    ports = []
    for port in record.get('ports', []):
        direction = {'input': 'input', 'output': 'output', 'inout': 'inout'}.get(port['direction'])
        if direction is None:
            problems.append(f'{port["name"]}: direction unknown')
        if port.get('signed') is None:
            problems.append(f'{port["name"]}: signedness unknown')
        width = port.get('width')
        if not isinstance(width, int) or width < 1 or abs(port['left'] - port['right']) + 1 != width:
            problems.append(f'{port["name"]}: width/range unknown')
        ports.append(dict(name=port['name'], direction=direction, width=width, signed=port.get('signed'),
                          left=port['left'], right=port['right'], bits=port['bits'],
                          src=port.get('src')))
    parameters = [dict(name=name, value=value, literal=parameter_literal(value, record.get('parameter_source')))
                  for name, value in record.get('parameters', {}).items()]
    for parameter in parameters:
        if parameter['literal'] is None:
            problems.append(f'{parameter["name"]}: elaborated value {parameter["value"]!r} has no exact literal form')
    return dict(module=module, name=record['base_name'], ports=ports, parameters=parameters,
                parameter_source=record.get('parameter_source'), problems=problems)


def parameter_literal(value, source):
    """SystemVerilog literal for an IR parameter value, or None when unclear."""
    text = str(value)
    if re.fullmatch(r'-?\d+', text):
        return text
    if re.fullmatch(r"\d+'[sS]?[bBoOdDhH][0-9a-fA-FxXzZ_?]+", text):
        return text
    if re.fullmatch(r'-?\d+\.\d+([eE][-+]?\d+)?|-?\d+[eE][-+]?\d+', text):
        return text
    if re.fullmatch(r'"(?:[^"\\]|\\.)*"', text):
        return text
    if source == 'elaborated':
        # Yosys JSON writes non-bit constants as strings; a string made only of
        # bit characters carries a trailing space marker.
        raw = text[:-1] if text.endswith(' ') and set(text[:-1]) <= set('01xz') else text
        if '"' not in raw and '\\' not in raw and '\n' not in raw:
            return '"' + raw + '"'
    return None


def range_text(port):
    if port['width'] == 1 and port['left'] == port['right'] == 0:
        return ''
    return f'[{port["left"]}:{port["right"]}]'


def declaration(port, kind='logic'):
    signed = 'signed ' if port['signed'] else ''
    rng = range_text(port)
    return f'{kind} {signed}{rng + " " if rng else ""}{identifier(port["name"])};'


def scope_label(scope, params):
    overrides = ', '.join(f'{k}={v}' for k, v in sorted(params.items()))
    if scope == 'standalone':
        return 'standalone (' + (('overrides: ' + overrides) if overrides else 'defaults') + ')'
    return 'full design top' + (f' (parameter overrides: {overrides})' if overrides else '')


def header_lines(command, module, fresh, label, comment='//'):
    lines = [f'{comment} Generated by rtlviz {command} for module {module} ({label}).',
             f'{comment} Regenerated freely from the elaborated IR; do not hand-edit generated parts.',
             f'{comment} based_on_revision: {fresh["based_on_revision"]}',
             f'{comment} stale: {"true" if fresh["stale"] else "false"}']
    if fresh['stale']:
        lines += [f'{comment} WARNING: STALE RESULT generated with --allow-stale.',
                  f'{comment} Facts are from based_on_revision; current_revision: {fresh["current_revision"]}',
                  f'{comment} changed_files: {", ".join(fresh["changed_files"]) or "(unknown)"}',
                  f'{comment} current elaboration error: {first_line(fresh["error"])}']
    return lines


def first_line(text):
    return (text or '').strip().splitlines()[0] if (text or '').strip() else ''


def error_response(command, code, message, fields):
    return {**fields, 'status': 'error', 'command': command, 'stage': code, 'code': code, 'message': message}


def run(args, **context):
    """CLI entry for `inst` and `tb`; prints exactly one JSON object."""
    import sys

    command = args.command
    try:
        module, scope, files, options = resolve_inputs(args, **context)
        config, config_path = context['config'], context['config_path']
        output_dir = (config_path.parent / config.get('output_dir', 'docs/rtlviz')) if config_path else Path('docs/rtlviz')
        design, failure = obtain_design(module, scope, files, options, output_dir=output_dir)
        fresh = freshness(design, module)
        base = dict(command=command, module=module, scope=scope,
                    label=scope_label(scope, options.get('params', {})),
                    stale=fresh['stale'], based_on_revision=fresh['based_on_revision'],
                    current_revision=fresh['current_revision'], changed_files=fresh['changed_files'],
                    frontend=design.get('frontend'), requested_frontend=design.get('requested_frontend'),
                    fallback_reason=design.get('fallback_reason'))
        if failure:
            print(str(failure), file=sys.stderr)
        if fresh['status'] == 'failed' or not fresh['based_on_revision']:
            raise SkeletonRefusal('yosys', str(failure or 'no successful elaboration'), **base)
        if fresh['stale'] and not args.allow_stale:
            raise SkeletonRefusal('stale_result', 'requested facts do not match current revision; '
                                  'rerun after fixing the RTL or pass --allow-stale', error=fresh['error'], **base)
        facts = interface(design, module)
        if facts['problems']:
            raise SkeletonRefusal('incomplete_interface', 'ports/parameters incomplete: ' +
                                  '; '.join(facts['problems']), problems=facts['problems'], **base)
        context = dict(design=design, module=module, facts=facts, fresh=fresh, base=base,
                       files=files, options=options, config=config)
        if command == 'inst':
            from .inst import run_inst
            response = run_inst(args, **context)
        else:
            from .tb import run_tb
            response = run_tb(args, **context)
        print(json.dumps(dict(status='ok', **base, **response)))
        return 0
    except SkeletonRefusal as refusal:
        print(str(refusal), file=sys.stderr)
        print(json.dumps(error_response(command, refusal.code, str(refusal), refusal.fields)))
        return 1
