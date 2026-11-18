"""Supplementary syntax diagnostics, never a source of FSM connectivity."""

import pyslang


def enum_labels(files, *, top, include_dirs=(), defines=None, params=None):
    """Recover enum values from the elaborated type of each declared variable.

    This supplies names only. Matching is by module/register identity and enum
    encoding, never by source order or a guessed state transition.
    """
    pre = pyslang.parsing.PreprocessorOptions()
    pre.additionalIncludePaths = list(map(str, include_dirs))
    pre.predefines = ['SYNTHESIS=1', 'YOSYS=1'] + [
        f'{key}={value}' for key, value in (defines or {}).items()]
    options = pyslang.ast.CompilationOptions()
    options.topModules = {top}
    options.paramOverrides = [f'{key}={value}' for key, value in (params or {}).items()]
    compilation = pyslang.ast.Compilation(pyslang.Bag([options]))
    manager = pyslang.SourceManager()
    for path in files:
        compilation.addSyntaxTree(pyslang.syntax.SyntaxTree.fromFile(str(path), manager, pyslang.Bag([pre])))
    root = compilation.getRoot()
    if compilation.hasIssuedErrors or not root.topInstances:
        return {}
    records = {}
    for symbol in root.topInstances[0].body:
        if symbol.kind != pyslang.ast.SymbolKind.Variable:
            continue
        canonical = symbol.type.canonicalType
        if canonical.kind != pyslang.ast.SymbolKind.EnumType:
            continue
        labels = {}
        for value in getattr(canonical, 'values', canonical):
            if value.kind != pyslang.ast.SymbolKind.EnumValue:
                continue
            number = value.value.value
            if isinstance(number, pyslang.SVInt) and not number.hasUnknown:
                labels[int(number)] = value.name
        if labels:
            records[symbol.name] = dict(labels=labels,
                provenance=f'pyslang elaboration: enum type of {symbol.name}')
    return records


def case_defaults(files, *, include_dirs=(), defines=None):
    """Return (module, case expression, has_default) using real SV syntax.

    Preprocessing follows the frontend recipe. Expressions which are not direct
    state-register identifiers are not interpreted by this supplementary check.
    """
    pre = pyslang.parsing.PreprocessorOptions()
    pre.additionalIncludePaths = list(map(str, include_dirs))
    pre.predefines = ['SYNTHESIS=1', 'YOSYS=1'] + [
        f'{key}={value}' for key, value in (defines or {}).items()]
    tree = pyslang.syntax.SyntaxTree.fromFiles(list(map(str, files)),
        pyslang.SourceManager(), pyslang.Bag([pre]))
    records = []
    members = getattr(tree.root, 'members', [tree.root])
    for module in members:
        if module.kind != pyslang.syntax.SyntaxKind.ModuleDeclaration:
            continue
        name = module.header.name.valueText

        def visit(node):
            if node.kind != pyslang.syntax.SyntaxKind.CaseStatement:
                return
            expression = str(node.expr).strip()
            has_default = any('DefaultCaseItem' in str(item.kind) for item in node.items)
            records.append((name, expression, has_default))

        module.visit(visit)
    return records
