"""Supplement missing slang top parameters using the existing SV elaborator.

This records top declaration facts only. Connectivity always comes from Yosys.
"""

from pathlib import Path

import pyslang


DEFAULT_TIMESCALE = '1ns/1ps'
MAX_ERROR_DIAGNOSTICS = 5


def read_declarations(body, manager):
    """Declaration identities referenced by elaborated read expressions.

    This is diagnostic provenance only, never pin connectivity. In particular,
    exclude assignment LHS occurrences so unused shadowed variables do not
    become 'read' merely because procedural code assigns them.
    """
    def location(loc):
        return dict(file=str(Path(manager.getFileName(loc)).resolve()),
                    line=manager.getLineNumber(loc), col=manager.getColumnNumber(loc))

    def occurrence(node):
        src = location(node.sourceRange.start)
        return src['file'], src['line'], src['col']

    writes = set()

    def mark_write(node):
        if str(getattr(node, 'kind', '')).split('.')[-1] == 'NamedValue':
            writes.add(occurrence(node))

    def assignments(node):
        if str(getattr(node, 'kind', '')).split('.')[-1] == 'Assignment':
            node.left.visit(mark_write)
    body.visit(assignments)
    reads = {}

    def visit(node):
        if str(getattr(node, 'kind', '')).split('.')[-1] != 'NamedValue' or occurrence(node) in writes:
            return
        symbol = node.symbol
        src = location(symbol.location)
        key = symbol.name, src['file'], src['line'], src['col']
        reads[key] = dict(name=symbol.name, src=src)
    body.visit(visit)
    return [reads[key] for key in sorted(reads)]


def error_summary(manager, diagnostics):
    """Keep located errors, excluding unrelated conversion warnings."""
    engine = pyslang.DiagnosticEngine(manager)
    errors = [diagnostic for diagnostic in diagnostics
              if engine.getSeverity(diagnostic.code, diagnostic.location) in (
                  pyslang.DiagnosticSeverity.Error, pyslang.DiagnosticSeverity.Fatal)]
    detail = pyslang.DiagnosticEngine.reportAll(manager, errors[:MAX_ERROR_DIAGNOSTICS])
    if len(errors) > MAX_ERROR_DIAGNOSTICS:
        detail += f'\n{len(errors) - MAX_ERROR_DIAGNOSTICS} additional error diagnostics omitted.'
    return detail


def top_parameters(files, *, top, include_dirs, defines, params, libraries=()):
    pre = pyslang.parsing.PreprocessorOptions()
    pre.additionalIncludePaths = list(map(str, include_dirs))
    pre.predefines = ['SYNTHESIS=1', 'YOSYS=1'] + [f'{k}={v}' for k, v in defines.items()]
    options = pyslang.ast.CompilationOptions()
    options.flags |= pyslang.ast.CompilationFlags.AllowUseBeforeDeclare
    # Match the frontend's acceptance of mixed declared/missing timescales.
    # This is a fallback only; explicit `timescale declarations win. PID's
    # dimensionless parameters and integral port types do not depend on it.
    # No delay/timing facts are extracted by this supplementary compilation.
    options.defaultTimeScale = pyslang.TimeScale.fromString(DEFAULT_TIMESCALE)
    options.topModules = {top}
    options.paramOverrides = [f'{k}={v}' for k, v in params.items()]
    compilation = pyslang.ast.Compilation(pyslang.Bag([options]))
    manager = pyslang.SourceManager()
    # Match read_slang's separate source compilation units. Library signatures
    # are the exact generated interfaces supplied to that frontend invocation.
    for path in [*files, *libraries]:
        compilation.addSyntaxTree(pyslang.syntax.SyntaxTree.fromFile(
            str(path), manager, pyslang.Bag([pre])))
    root = compilation.getRoot()
    diagnostics = compilation.getAllDiagnostics()
    if compilation.hasIssuedErrors:
        detail = error_summary(manager, diagnostics)
        return {top: dict(values={}, source='unavailable', ports={},
                          default_timescale=DEFAULT_TIMESCALE)}, (
            f'{top}: parameter inventory unavailable: supplementary pyslang elaboration failed\n{detail}',)
    values = {}
    body = root.topInstances[0].body
    for symbol in body:
        if symbol.kind != pyslang.ast.SymbolKind.Parameter or symbol.isLocalParam:
            continue
        value = symbol.value.value
        if isinstance(value, pyslang.SVInt) and not value.hasUnknown:
            values[symbol.name] = str(int(value))
        else:
            # ConstantValue's own representation preserves real/string/unknown
            # constants without pretending they are known unsigned integers.
            values[symbol.name] = str(symbol.value)
    ports = {port.name: {'signed': port.type.isSigned} for port in body.portList
             if port.kind == pyslang.ast.SymbolKind.Port}
    try:
        reads = read_declarations(body, manager)
        read_reason = None
    except (AttributeError, TypeError, RuntimeError) as error:
        # Never fall back to matching constant values to source names.
        reads = []
        read_reason = f'source-read provenance unavailable: {error}'
    return {top: dict(values=values, ports=ports, source='pyslang elaboration provenance',
                      read_declarations=reads, read_provenance_reason=read_reason,
                      default_timescale=DEFAULT_TIMESCALE)}, ()
