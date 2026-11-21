"""Syntax-backed assignment locations only; numeric facts come from IR.

No nearest-line heuristic: a location is exact only for one assignment to a
reachable destination whose RHS selects/shifts the named source. Ambiguous
generate branches, missing sources and unsupported spellings stay approximate.
"""
from functools import lru_cache
import hashlib
from pathlib import Path
import re


def identifier(name):
    name = re.sub(r'(?:\[[^]]+\])+$', '', name or '')
    # Scoped net names require matching syntax scope identity, not leaf-name
    # coincidence with another generate block. Leave those approximate.
    return name if re.fullmatch(r'[A-Za-z_$][\w$]*', name or '') else None


class AssignmentLocations:
    def __init__(self, module, *, include_dirs=(), defines=None):
        self.assignments = []
        declarations = []
        src = module.get('src') or {}
        files = set(module.get('elaboration_inputs', []))
        if src.get('file'):
            files.add(src['file'])
        for filename in sorted(files):
            path = Path(filename)
            if not path.is_file():
                continue
            try:
                args = (str(path.resolve()), path.read_bytes(),
                    module.get('base_name', module.get('name')), tuple(map(str, include_dirs)),
                    tuple(sorted((defines or {}).items())))
                records, manifest, declared = parse_assignments(*args)
                if any(not Path(p).is_file() or hashlib.sha256(Path(p).read_bytes()).hexdigest() != h
                       for p, h in manifest.items()):
                    parse_assignments.cache_clear()
                    records, manifest, declared = parse_assignments(*args)
                self.assignments.extend(records)
                declarations.extend(declared)
            except (OSError, RuntimeError, ValueError, AttributeError, TypeError) as error:
                import pyslang
                raise ValueError(f'{path}: fixed-point source matching failed '
                                 f'(pyslang {getattr(pyslang, "__version__", "unknown")}): {error}') from error
        from collections import Counter
        counts = Counter(name for name, _ in declarations)
        self.ambiguous_names = {name for name, count in counts.items() if count > 1}
        self.signed_names = {name for name, signed in declarations if signed and counts[name] == 1}

    def find(self, destinations, source):
        targets = {identifier(name) for name in destinations} - {None}
        source = identifier(source)
        if not source or source in self.ambiguous_names:
            return None
        targets -= self.ambiguous_names
        candidates = {}
        for item in self.assignments:
            if item['target'] not in targets:
                continue
            rhs = item['rhs']
            if not re.search(r'(?<![\w$])' + re.escape(source) + r'\s*\[', rhs):
                if '>>' not in rhs or not re.search(r'(?<![\w$])' + re.escape(source) + r'(?![\w$])', rhs):
                    continue
            candidates[item['file'], item['line'], item['column']] = item
        if len(candidates) == 1:
            return next(iter(candidates.values()))
        return None


@lru_cache(maxsize=128)
def parse_assignments(filename, content, base, include_dirs, defines):
    import pyslang

    manager = pyslang.SourceManager()
    pre = pyslang.parsing.PreprocessorOptions()
    pre.additionalIncludePaths = [str(Path(filename).parent), *include_dirs]
    pre.predefines = ['SYNTHESIS=1', 'YOSYS=1'] + [f'{key}={value}' for key, value in defines]
    tree = pyslang.syntax.SyntaxTree.fromFile(filename, manager, pyslang.Bag([pre]))
    records = []
    declarations = []
    source_hashes = {}
    sk = pyslang.syntax.SyntaxKind
    # pyslang <=10 names it VariableDeclarator; pyslang 11 uses Declarator.
    declarator_kind = getattr(sk, 'VariableDeclarator', None) or getattr(sk, 'Declarator')
    assignment_kinds = {getattr(sk, name) for name in dir(sk)
                        if name.endswith('AssignmentExpression')}
    if not assignment_kinds:
        raise ValueError('syntax API exposes no assignment expression kinds')

    def clean(node):
        return re.sub(r'/\*.*?\*/|//[^\n]*', '', str(node), flags=re.S).strip()

    def visit_module(module):
        if module.kind != pyslang.syntax.SyntaxKind.ModuleDeclaration or module.header.name.valueText != base:
            return

        def visit(node):
            if node.kind in {sk.NetDeclaration, sk.DataDeclaration}:
                names = []
                def declaration(child):
                    if child.kind == declarator_kind:
                        names.append(child.name.valueText)
                node.visit(declaration)
                text = clean(node)
                prefix = text.split('=', 1)[0]
                signed = bool(re.search(r'(?<![\w$])signed\b', prefix))
                declarations.extend((name, signed) for name in names)
            if node.kind in assignment_kinds:
                target = identifier(clean(node.left))
                rhs = clean(node.right)
                start = node.left.sourceRange.start
            elif node.kind == declarator_kind and node.initializer is not None:
                target = node.name.valueText
                rhs = re.sub(r'^\s*=\s*', '', clean(node.initializer))
                start = node.sourceRange.start
            else:
                return
            if not target:
                return
            # Macro-expanded tokens must still identify their actual source
            # buffer. If it cannot be resolved, retain the IR approximation.
            # pyslang 11 getFileName() may be relative to the process cwd;
            # the buffer's full path is unambiguous.
            try:
                actual_path = Path(str(manager.getFullPath(start.buffer)))
            except (AttributeError, TypeError, ValueError):
                actual_path = Path(str(manager.getFileName(start)))
            if not str(actual_path) or str(actual_path) == '.':
                return
            if not actual_path.is_absolute():
                actual_path = (Path.cwd() / actual_path) if (Path.cwd() / actual_path).is_file() \
                    else Path(filename).parent / actual_path
            if not actual_path.is_file():
                return
            actual_path = actual_path.resolve()
            if str(actual_path) not in source_hashes:
                source_hashes[str(actual_path)] = hashlib.sha256(actual_path.read_bytes()).hexdigest()
            records.append(dict(target=target, rhs=rhs, file=str(actual_path.resolve()),
                line=manager.getLineNumber(start), column=manager.getColumnNumber(start),
                source_hash=source_hashes[str(actual_path)]))

        module.visit(visit)

    tree.root.visit(visit_module)
    if Path(filename).read_bytes() != content:
        raise ValueError(f'{filename}: source changed during fixed-point location extraction')
    manifest = {filename: hashlib.sha256(content).hexdigest()}
    for buffer in manager.getAllBuffers():
        dependency = manager.getFullPath(buffer)
        if dependency.is_file():
            manifest[str(dependency.resolve())] = hashlib.sha256(dependency.read_bytes()).hexdigest()
    return tuple(records), manifest, tuple(declarations)
