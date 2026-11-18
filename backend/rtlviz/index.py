"""Syntax-only workspace discovery. This is not a connectivity parser."""

import json
import os
from pathlib import Path

import pyslang

from .config import ConfigError
from .frontend import digest, file_hash


EXCLUDED = {'.git', '.rtlviz', '.venv', 'node_modules', '.superpowers', '__pycache__'}


def rtl_files(root: Path) -> list[Path]:
    result = []
    for directory, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in EXCLUDED and
                         not Path(directory, d).is_symlink())
        result.extend(Path(directory, f).resolve() for f in sorted(files)
                      if Path(f).suffix.lower() in {'.v', '.sv'} and
                      not Path(directory, f).is_symlink())
    return sorted(result)


def nodes(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from nodes(child)
    elif isinstance(value, list):
        for child in value:
            yield from nodes(child)


def token(value):
    return value.get('text', '').strip().removeprefix('\\') if isinstance(value, dict) else ''


def scan_file(path: Path, *, include_dirs=(), defines=None) -> dict:
    before = file_hash(path)
    manager = pyslang.SourceManager()
    pre = pyslang.parsing.PreprocessorOptions()
    pre.additionalIncludePaths = list(map(str, include_dirs))
    pre.predefines = ['SYNTHESIS=1', 'YOSYS=1'] + [f'{k}={v}' for k, v in (defines or {}).items()]
    tree = pyslang.syntax.SyntaxTree.fromFile(str(path), manager, pyslang.Bag([pre]))
    modules = []

    def visit(node):
        if node.kind != pyslang.syntax.SyntaxKind.ModuleDeclaration:
            return
        parsed = json.loads(node.to_json())
        header = parsed['header']
        instances = []
        for item in nodes(parsed.get('members', [])):
            if item.get('kind') != 'HierarchyInstantiation':
                continue
            connections = [n for n in nodes(item.get('instances', []))
                           if n.get('kind', '').endswith('PortConnection')]
            ports = sorted({token(n.get('name')) for n in connections
                            if n.get('kind') == 'NamedPortConnection'})
            instances.append(dict(module=token(item.get('type')), ports=ports,
                                  named_only=all(n.get('kind') == 'NamedPortConnection'
                                                 for n in connections)))
        port_nodes = list(nodes(header.get('ports', {})))
        has_ports = any(n.get('kind') in {'ImplicitAnsiPort', 'ExplicitAnsiPort',
                                        'PortReference', 'ImplicitNonAnsiPort', 'ExplicitNonAnsiPort'}
                        for n in port_nodes)
        # Non-ANSI syntax can use a bare expression/name in the header list.
        has_ports = has_ports or bool(header.get('ports', {}).get('ports', []))
        delayed_initial = any(n.get('kind') == 'InitialBlock' and
                              any('Delay' in c.get('kind', '') for c in nodes(n))
                              for n in nodes(parsed.get('members', [])))
        source = Path(manager.getFileName(node.sourceRange.start)).resolve()
        modules.append(dict(name=node.header.name.valueText, file=str(source), unit=str(path),
                            line=manager.getLineNumber(node.sourceRange.start),
                            end_line=manager.getLineNumber(node.sourceRange.end),
                            testbench=not has_ports and delayed_initial, instances=instances))

    tree.root.visit(visit)
    dependencies = {str(manager.getFullPath(b).resolve()): file_hash(manager.getFullPath(b))
                    for b in manager.getAllBuffers() if manager.getFullPath(b).is_file()}
    if file_hash(path) != before:
        raise ConfigError(f'{path}: source changed during syntax scan; retry')
    return dict(hash=before, dependencies=dependencies, modules=modules)


class WorkspaceIndex:
    def __init__(self, root, records, rebuilt):
        self.root, self.records, self.rebuilt = root, records, rebuilt
        self.definitions = {}
        for record in records.values():
            for module in record['modules']:
                self.definitions.setdefault(module['name'], []).append(module)

    def is_instantiated(self, name: str) -> bool:
        """Scope follows workspace parentage, independently of selection syntax."""
        return any(instance['module'] == name for record in self.records.values()
                   for module in record['modules'] for instance in module['instances'])

    @classmethod
    def build(cls, root: Path, *, include_dirs=(), defines=None, extra_files=()):
        root = Path(root).resolve()
        cache = root / '.rtlviz/index.json'
        # Additions/deletions can change include lookup even if every old
        # dependency's contents are unchanged (a newly shadowing header).
        search_roots = {root, *(Path(p).resolve() for p in include_dirs),
                        *(Path(p).resolve().parent for p in extra_files)}
        headers = set()
        for search in search_roots:
            for directory, dirs, names in os.walk(search):
                dirs[:] = [d for d in dirs if d not in EXCLUDED and
                           not Path(directory, d).is_symlink()]
                headers.update(str(Path(directory, name).resolve()) for name in names
                               if Path(name).suffix.lower() in {'.vh', '.svh'})
        context = digest([list(map(str, include_dirs)), defines or {}, sorted(headers),
                          getattr(pyslang, '__version__', None), file_hash(Path(__file__))])
        try:
            saved = json.loads(cache.read_text())
            old = saved['files'] if saved.get('context') == context else {}
        except (OSError, ValueError, KeyError):
            old = {}
        records, rebuilt = {}, []
        for path in sorted(set(rtl_files(root)) | {Path(p).resolve() for p in extra_files}):
            prior = old.get(str(path))
            if (prior and prior.get('hash') == file_hash(path) and
                    all(Path(p).is_file() and file_hash(Path(p)) == h
                        for p, h in prior.get('dependencies', {}).items())):
                records[str(path)] = prior
            else:
                records[str(path)] = scan_file(path, include_dirs=include_dirs, defines=defines)
                rebuilt.append(str(path))
        cache.parent.mkdir(parents=True, exist_ok=True)
        # Unique staging names allow simultaneous readers/builders; atomic replace
        # ensures a reader never consumes a partially written index.
        import tempfile
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', newline='\n',
                                         dir=cache.parent, delete=False) as staged:
            json.dump(dict(version=1, context=context, files=records), staged, indent=2, sort_keys=True)
            temporary = staged.name
        os.replace(temporary, cache)
        return cls(root, records, rebuilt)


def choose_top(index: WorkspaceIndex, files, cursor=None) -> dict:
    selected = list(dict.fromkeys(str(Path(p).resolve()) for p in files))
    modules = [m for p in selected for m in index.records[p]['modules']]
    instantiated = {i['module'] for r in index.records.values()
                    for m in r['modules'] if not m['testbench'] for i in m['instances']}
    candidates = [m for m in modules if m['name'] not in instantiated and not m['testbench']]
    if not candidates:
        raise ConfigError('no uninstantiated non-testbench top found; specify --top or --module')
    choice, reason = candidates[0], 'only candidate' if len(candidates) == 1 else 'first in file'
    if cursor:
        try:
            file, line = cursor.rsplit(':', 1)
            line = int(line)
            if line < 1:
                raise ValueError()
        except ValueError as exc:
            raise ConfigError('--cursor requires file:line with a positive line') from exc
        for module in candidates:
            if str(Path(file).resolve()) == module['file'] and module['line'] <= line <= module['end_line']:
                choice, reason = module, 'cursor'
                break
    return dict(module=choice['name'], reason=reason, file=choice['file'], line=choice['line'],
                candidates=[m['name'] for m in candidates])


def resolve_design(index: WorkspaceIndex, files, *, top, stubs=(), xilinx=False):
    """Add whole compilation units, never rewrite RTL or infer signal facts."""
    files = list(dict.fromkeys(Path(p).resolve() for p in files))
    library_paths = {str(Path(p).resolve()) for p in stubs}
    missing, visited = {}, set()
    pending = [top]
    # Every supplied compilation unit is parsed by the frontend, including its
    # otherwise unreferenced module bodies. Resolve their dependencies as well.
    pending.extend(m['name'] for p in files for m in index.records[str(p)]['modules'])
    while pending:
        name = pending.pop(0)
        if name in visited:
            continue
        visited.add(name)
        definitions = index.definitions.get(name, [])
        local = [m for m in definitions if Path(m['unit']) in files or m['unit'] in library_paths]
        choices = local or definitions
        # Included declarations may appear in more than one syntax tree.
        choices = list({(m['file'], m['line']): m for m in choices}.values())
        if len(choices) > 1:
            raise ConfigError(f'ambiguous module {name}: ' + ', '.join(m['file'] for m in choices))
        if not choices:
            if name == top:
                raise ConfigError(f'module not found in workspace: {name}')
            continue
        module = choices[0]
        path = Path(module['unit'])
        if path not in files and str(path) not in library_paths:
            files.append(path)
            pending.extend(m['name'] for m in index.records[str(path)]['modules'])
        if str(path) in library_paths:
            continue
        for instance in module['instances']:
            target = instance['module']
            if target in index.definitions:
                pending.append(target)
            else:
                if not instance['named_only']:
                    raise ConfigError(f'{path}: {target}: missing modules require explicit named port connections')
                descriptor = missing.setdefault(target, dict(ports={}, sources=[]))
                descriptor['ports'].update({p: dict(width='unknown', direction='unknown')
                                            for p in instance['ports']})
                if str(path) not in descriptor['sources']:
                    descriptor['sources'].append(str(path))
    return files, missing
