"""Explicit, separate elaborations. Generated interfaces never replace source RTL."""
from dataclasses import replace
from copy import deepcopy
import json
from pathlib import Path
import shutil

import pyslang

from .config import validate_splits
from .frontend import FrontendError, elaborate, digest, file_hash, source_dependencies


def tokens(node):
    """Serialize parsed signature tokens without comments or source rewriting."""
    if isinstance(node, list):
        return ' '.join(tokens(n) for n in node)
    if not isinstance(node, dict):
        return ''
    if 'text' in node:
        return node['text']
    return ' '.join(tokens(v) for k, v in node.items() if k not in ('kind', 'trivia'))


def integral_type(node):
    kind = node['kind']
    widths = {'ByteType': 8, 'ShortIntType': 16, 'IntType': 32,
              'IntegerType': 32, 'LongIntType': 64, 'TimeType': 64}
    signed = tokens(node.get('signing')) == 'signed'
    if kind in widths:
        signed = tokens(node.get('signing')) != 'unsigned' and kind != 'TimeType'
        width = f'[{widths[kind]-1}:0]'
    elif kind in ('LogicType', 'BitType', 'RegType', 'ImplicitType'):
        width = tokens(node.get('dimensions', []))
    else:
        raise FrontendError(f'split interface type unavailable: {kind}; no source text was modified')
    return ('signed ' if signed else '') + width


def make_stub(module, source):
    """Generate a Verilog blackbox signature from pyslang's parameter/port AST."""
    header = json.loads(module.header.to_json())
    name = header['name']['text']
    parameters = []
    for decl in header.get('parameters', {}).get('declarations', []):
        if decl['kind'] == 'Comma':
            continue
        if decl['kind'] != 'ParameterDeclaration':
            raise FrontendError(f'{name}: unsupported split parameter declaration')
        datatype = integral_type(decl['type'])
        for item in decl['declarators']:
            if item['kind'] == 'Comma':
                continue
            if item.get('dimensions') or 'initializer' not in item:
                raise FrontendError(f'{name}: split parameters require scalar packed defaults')
            parameters.append(f"parameter {datatype} {item['name']['text']} = {tokens(item['initializer']['expr'])}")
    ports = []
    direction, datatype = '', ''
    if header.get('ports', {}).get('kind') != 'AnsiPortList':
        raise FrontendError(f'{name}: split interface requires ANSI ports in v1')
    for port in header['ports']['ports']:
        if port['kind'] == 'Comma':
            continue
        if port['kind'] != 'ImplicitAnsiPort':
            raise FrontendError(f'{name}: unsupported split port form')
        h = port.get('header', {})
        new_direction = tokens(h.get('direction'))
        if new_direction:
            direction = new_direction
            datatype = integral_type(h.get('dataType', {'kind': 'ImplicitType'}))
        elif h.get('dataType', {}).get('kind') not in (None, 'ImplicitType'):
            datatype = integral_type(h['dataType'])
        item = port['declarator']
        if item.get('dimensions') or item.get('initializer') or direction not in ('input', 'output', 'inout'):
            raise FrontendError(f'{name}: unsupported split port dimensions/default/direction')
        ports.append(f"{direction} wire {datatype} {item['name']['text']}")
    params = '#(' + ',\n'.join(parameters) + ')' if parameters else ''
    return f'// Generated interface from {source}; body analyzed separately.\n(* blackbox *)\nmodule {name} {params}(\n' + ',\n'.join(ports) + '\n);\nendmodule\n'


def resolved_parameters(name, declaration, overrides):
    """Evaluate dependent defaults after applying instance overrides, not before."""
    if any(not isinstance(v, str) or not v or set(v) - set('01xz') for v in overrides.values()):
        raise FrontendError(f'{name}: non-integral split parameter is unavailable in v1')
    options = pyslang.ast.CompilationOptions()
    options.topModules = {name}
    options.paramOverrides = [f"{k}={len(v)}'b{v}" for k, v in overrides.items()]
    compilation = pyslang.ast.Compilation(pyslang.Bag([options]))
    compilation.addSyntaxTree(pyslang.syntax.SyntaxTree.fromText(declaration))
    body = compilation.getRoot().topInstances[0].body
    compilation.getAllDiagnostics()
    if compilation.hasIssuedErrors:
        raise FrontendError(f'{name}: cannot resolve split interface parameter overrides')
    result = {}
    for symbol in body:
        if symbol.kind != pyslang.ast.SymbolKind.Parameter:
            continue
        value = symbol.value.value
        if not isinstance(value, pyslang.SVInt) or value.hasUnknown:
            raise FrontendError(f'{name}.{symbol.name}: split parameter must be a known integral value')
        result[symbol.name] = format(int(value) % (1 << value.bitWidth), f'0{value.bitWidth}b')
    return result


def elaborate_split(files, *, top, frontend, split_modules, **options):
    validate_splits(split_modules)
    if top in split_modules:
        raise FrontendError('split_modules cannot contain the primary top; select its frontend directly')
    files = [Path(p).resolve(strict=True) for p in files]
    includes = [Path(p).resolve() for p in options.get('include_dirs', [])]
    defines = options.get('defines', {})
    pre = pyslang.parsing.PreprocessorOptions()
    pre.additionalIncludePaths = list(map(str, includes))
    pre.predefines = ['SYNTHESIS=1', 'YOSYS=1'] + [f'{k}={v}' for k, v in defines.items()]
    selected = {}
    for path in files:
        tree = pyslang.syntax.SyntaxTree.fromFile(str(path), pyslang.SourceManager(), pyslang.Bag([pre]))
        members = list(getattr(tree.root, 'members', [tree.root]))
        modules = [m for m in members if m.kind == pyslang.syntax.SyntaxKind.ModuleDeclaration]
        for module in modules:
            name = module.header.name.valueText
            if name not in split_modules:
                continue
            if name in selected:
                raise FrontendError(f'duplicate split module: {name}')
            # Feeding a rewritten source file to either frontend is forbidden.
            if len(modules) != 1 or len(members) != 1:
                raise FrontendError(f'{path}: split module {name} must have its own compilation unit in v1; source rewriting is forbidden')
            selected[name] = (path, make_stub(module, path))
    missing = split_modules.keys() - selected.keys()
    if missing:
        raise FrontendError('missing split modules: ' + ', '.join(sorted(missing)))
    deps = source_dependencies(files, includes, defines)
    before = {str(p): file_hash(p) for p in deps | set(files)}
    cache = Path(options.get('cache_dir', '.rtlviz/cache')).resolve()
    interfaces = cache / 'split-interfaces'
    interfaces.mkdir(parents=True, exist_ok=True)
    stubs = list(options.get('stubs', []))
    for name, (path, declaration) in selected.items():
        stub = interfaces / (digest([str(path), declaration]) + '.v')
        if not stub.exists():
            stub.write_text(declaration)
        stubs.append(stub)
    primary_files = [p for p in files if p not in {p for p, _ in selected.values()}]
    parent = elaborate(primary_files, top=top, frontend=frontend, **{**options, 'stubs': stubs, 'keep_portwidths': True})
    design = json.loads(parent.netlist.read_text())
    instances = {}
    for owner, module in design['modules'].items():
        for cellname, cell in module.get('cells', {}).items():
            name = cell['type']
            if name not in selected:
                continue
            params = resolved_parameters(name, selected[name][1], cell.get('parameters', {}))
            key = (name, json.dumps(params, sort_keys=True))
            instances.setdefault(key, []).append((owner, cellname, cell))
    results = []
    child_hits = True
    for (name, encoded), cells in sorted(instances.items()):
        params = json.loads(encoded)
        if any(not isinstance(v, str) or not v or set(v) - set('01xz') for v in params.values()):
            raise FrontendError(f'{name}: non-integral split parameter is unavailable in v1')
        overrides = {k: f"{len(v)}'b{v}" for k, v in params.items()}
        child = elaborate([selected[name][0]], top=name, frontend=split_modules[name]['frontend'],
                          **{**options, 'params': overrides})
        child_hits = child_hits and child.cache_hit
        child_design = json.loads(child.netlist.read_text())
        ports = child_design['modules'][name]['ports']
        for owner, cellname, cell in cells:
            for port, bits in cell['connections'].items():
                if not bits and port in ports and ports[port]['direction'] == 'output':
                    continue  # An explicitly unconnected output has no parent bits.
                if port not in ports or len(bits) != len(ports[port]['bits']):
                    raise FrontendError(f'{owner}.{cellname}.{port}: split interface width disagrees with separate elaboration')
        reason = f'split elaboration: {name} analyzed separately'
        # A blackbox signature is specialized, never composed with child logic.
        # Allocate independent port bits: do not import child combinational aliases.
        bound_type = '$rtlviz_split$' + digest([name, params])[:20] + '\\' + name
        signature = dict(attributes={'blackbox': '1', 'hdlname': name,
                                     'rtlviz_unmodeled_via': 'split', 'rtlviz_reason': reason,
                                     'src': child_design['modules'][name]['attributes'].get('src', str(selected[name][0]))},
                         parameter_default_values=params, ports={}, cells={}, netnames={})
        next_bit = 2
        for port, spec in ports.items():
            bits = list(range(next_bit, next_bit + len(spec['bits'])))
            next_bit += len(bits)
            signature['ports'][port] = {**deepcopy(spec), 'bits': bits}
            signature['netnames'][port] = {'hide_name': 0, 'bits': bits, 'attributes': {}}
        design['modules'][bound_type] = signature
        results.append(dict(module=name, parameters=params, frontend=child.frontend,
                            parent_type=bound_type,
                            netlist=str(child.netlist), revision=child.revision,
                            instances=[f'{owner}.{cellname}' for owner, cellname, _ in cells],
                            source=str(selected[name][0]), via='split', kind='unknown', reason=reason))
        for owner, cellname, cell in cells:
            cell['type'] = bound_type
            cell['parameters'] = params
            cell.setdefault('attributes', {}).update(rtlviz_unmodeled_via='split', rtlviz_reason=reason,
                                                     rtlviz_split_revision=child.revision)
    if any(file_hash(Path(p)) != value for p, value in before.items()):
        raise FrontendError('RTL inputs changed during split elaboration; retry')
    note = ('design elaborated in parts: ' + ', '.join(sorted(selected)) +
            f'; frontends: {parent.frontend} (primary), ' +
            ', '.join(f"{split_modules[n]['frontend']} ({n})" for n in sorted(selected)))
    revision = digest([parent.revision, split_modules, before, results])
    output = cache / f'{revision}.json'
    hit = parent.cache_hit and child_hits and output.exists()
    output.write_text(json.dumps(design))
    log = cache / f'{revision}.log'
    shutil.copyfile(parent.log, log)
    warnings = parent.warnings + (note,)
    parent_metadata = json.loads(parent.netlist.with_suffix('.metadata.json').read_text())
    output.with_suffix('.metadata.json').write_text(json.dumps(dict(
        revision=revision, primary_revision=parent.revision, split_modules=split_modules,
        split_results=results, dependencies=before, frontend=parent.frontend,
        requested_frontend=parent.requested_frontend, fallback_reason=parent.fallback_reason,
        warnings=warnings, module_parameters=parent_metadata.get('module_parameters', {})), indent=2))
    return replace(parent, netlist=output, revision=revision, log=log, cache_hit=hit,
                   warnings=warnings, split_results=tuple(results))
