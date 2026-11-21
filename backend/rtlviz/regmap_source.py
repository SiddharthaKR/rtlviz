"""Supplementary symbolic readback labels, never address/connectivity facts.

Like P13 enum labels, these preserve source spelling lost by constant folding.
The matcher must independently prove the address and value from inventory IR.
"""
import hashlib
from functools import lru_cache
from pathlib import Path
import re


def readback_labels(module, *, include_dirs=(), defines=None):
    src = module.get('src') or {}
    if not src.get('file') or not Path(src['file']).is_file():
        return {}, {}
    path = Path(src['file'])
    content = path.read_bytes()
    base = module.get('base_name', module.get('name'))
    args = (str(path.resolve()), base, content, tuple(map(str, include_dirs)), tuple(sorted((defines or {}).items())))
    labels, manifest = _parse_labels(*args)
    if any(not Path(p).is_file() or hashlib.sha256(Path(p).read_bytes()).hexdigest() != h for p, h in manifest.items()):
        _parse_labels.cache_clear()
        labels, manifest = _parse_labels(*args)
    return labels, manifest


@lru_cache(maxsize=64)
def _parse_labels(filename, base, content, include_dirs, defines):
    import pyslang

    path = Path(filename)
    manager = pyslang.SourceManager()
    pre = pyslang.parsing.PreprocessorOptions()
    pre.additionalIncludePaths = [str(path.parent), *include_dirs]
    pre.predefines = ['SYNTHESIS=1', 'YOSYS=1'] + [f'{k}={v}' for k, v in defines]
    tree = pyslang.syntax.SyntaxTree.fromFile(str(path), manager, pyslang.Bag([pre]))
    labels = {}
    pattern = re.compile(r"\s*(?P<offset>(?:\d+\s*'\s*[sS]?[hHdDbBoO]\s*[0-9a-fA-F_]+)|\d+)\s*:")
    assignment = re.compile(r'\b(?P<target>[A-Za-z_]\w*)\s*(?:\[\s*\d+\s*:\s*\d+\s*\])?\s*(?:<=|=(?!=))\s*(?P<rhs>[^;]+);')

    def visit(node):
        if node.kind != pyslang.syntax.SyntaxKind.ModuleDeclaration or node.header.name.valueText != base:
            return
        def cases(case):
            if case.kind != pyslang.syntax.SyntaxKind.CaseStatement:
                return
            expression = str(case.expr).strip().strip('{}').strip()
            bus_match = re.fullmatch(r'\(?\s*(?P<bus>[A-Za-z_]\w*)\s*(?:\[\s*\d+\s*:\s*(?P<low>\d+)\s*\])?\s*\)?', expression)
            if not bus_match:
                return
            bus = bus_match['bus']
            shift = int(bus_match['low'] or '0')
            for item in case.items:
                text = re.sub(r'/\*.*?\*/|//[^\n]*', '', str(item), flags=re.S)
                match = pattern.match(text)
                if not match:
                    continue
                literal = re.sub(r'\s|_', '', match['offset'])
                if "'" in literal:
                    _, digits = literal.split("'", 1)
                    digits = digits.lstrip('sS')
                    try:
                        offset = int(digits[1:], {'h': 16, 'd': 10, 'b': 2, 'o': 8}[digits[0].lower()])
                    except ValueError:
                        continue
                else:
                    offset = int(literal)
                targets = {}
                for assign in assignment.finditer(text[match.end():]):
                    targets.setdefault(assign['target'], []).append(assign['rhs'].strip())
                for target, expressions in targets.items():
                    if len(expressions) != 1:
                        continue
                    name = expressions[0].strip().strip('()').strip()
                    if not re.fullmatch(r'[A-Za-z_]\w*', name):
                        continue
                    key = bus, offset << shift, target
                    value = dict(name=name, src=dict(file=str(path.resolve()),
                                 line=manager.getLineNumber(item.sourceRange.start)))
                    # Duplicate syntax cases cannot select an arbitrary label.
                    labels[key] = value if key not in labels else None
        node.visit(cases)
    tree.root.visit(visit)
    if path.read_bytes() != content:
        raise ValueError(f'{path}:0: source changed during register-map label extraction')
    manifest = {str(path.resolve()): hashlib.sha256(content).hexdigest()}
    for buffer in manager.getAllBuffers():
        dependency = manager.getFullPath(buffer)
        if dependency.is_file():
            manifest[str(dependency.resolve())] = hashlib.sha256(dependency.read_bytes()).hexdigest()
    return labels, manifest
