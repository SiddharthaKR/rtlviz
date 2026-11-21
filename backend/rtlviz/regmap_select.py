"""Exact word selection in packed register read-data buses.

Only power-of-two index scaling with a proved non-overflowing unsigned value is
inverted. Other arithmetic stays unresolved, rather than sampled or guessed.
"""
from .regmap import constant, merge
from .regs import integer


def index_terms(d, bits, value, seen=frozenset()):
    if not bits or value < 0 or value >= 1 << len(bits) or tuple(bits) in seen:
        return None
    literal = [str((value >> i) & 1) for i in range(len(bits))]
    direct = d.equal(bits, literal)
    if direct is not None:
        return direct
    driven = d.driver(bits)
    if not driven:
        return None
    _, cell, pin, positions = driven
    c, kind = cell['connections'], cell['type']
    numeric = [p for p in positions if isinstance(p, int)]
    if numeric != list(range(len(numeric))) or any(p != '0' for p in positions[len(numeric):]):
        return None  # Only low-word projections and high zero extension.
    if kind in ('$add', '$sub'):
        # read_verilog keeps the indexed-part-select's "+ 0" between its
        # multiply and shiftx. This is an exact identity in the cell's result
        # width, including extension/truncation; other additions stay unknown.
        pins = [('A', 'B')] + ([('B', 'A')] if kind == '$add' else [])
        for source_pin, zero_pin in pins:
            if constant(c[zero_pin]) == 0:
                source = c[source_pin]
                signed = all(integer(cell.get('parameters', {}).get(p, '0'))
                             for p in ('A_SIGNED', 'B_SIGNED'))
                pad = source[-1] if source and signed else '0'
                extended = source + [pad]*max(0, len(numeric)-len(source))
                return index_terms(d, d.project(extended, positions), value, seen | {tuple(bits)})
        return None
    source = None
    signed = False
    if kind == '$mul':
        for source_pin, factor_pin in (('A', 'B'), ('B', 'A')):
            factor = constant(c[factor_pin])
            if factor and factor & (factor-1) == 0:
                source, shift = c[source_pin], factor.bit_length()-1
                signed = bool(integer(cell.get('parameters', {}).get(source_pin+'_SIGNED', '0')))
                break
    elif kind in ('$shl', '$sshl') and constant(c['B']) is not None:
        source, shift = c['A'], constant(c['B'])
        signed = bool(integer(cell.get('parameters', {}).get('A_SIGNED', '0')))
    if source is None or shift > len(numeric):
        return None
    width = len(source)
    while width and source[width-1] == '0':
        width -= 1
    if signed and source and source[-1] != '0':
        return None
    if width + shift > len(numeric) or value & ((1 << shift)-1):
        return None  # Refuse truncated or wrapping index multiplication.
    return index_terms(d, source, value >> shift, seen | {tuple(bits)})


def read_branches(d, bits, terms, seen=frozenset()):
    for data, predicates, evidence in d.branches(bits, terms):
        driven = d.driver(data)
        if not driven or driven[0] in seen or driven[1]['type'] not in ('$shiftx', '$shr', '$bmux'):
            yield data, predicates, evidence
            continue
        name, cell, _, positions = driven
        c, kind = cell['connections'], cell['type']
        width = len(c['Y'])
        if any(isinstance(p, int) and not 0 <= p < width for p in positions):
            continue
        selector = c['S'] if kind == '$bmux' else c['B']
        # The observed Y may be a projection with constant padding. Preserve
        # the cell's word width when selecting, then apply that projection.
        # A shift output may also have been narrowed independently of its
        # index stride; enumerate offsets, proving each through the index IR.
        stride = width if kind == '$bmux' else 1
        required = width if kind == '$bmux' else max((p+1 for p in positions if isinstance(p, int)), default=0)
        for start in range(0, len(c['A'])-required+1, stride):
            if kind != '$bmux' and integer(cell.get('parameters', {}).get('B_SIGNED', '0')) and (
                    not selector or start >= 1 << (len(selector)-1)):
                continue  # A negative signed shift is not this positive slice.
            condition = index_terms(d, selector, start//width if kind == '$bmux' else start)
            combined = merge(predicates, condition)
            if combined is not None:
                selected = d.project(c['A'][start:start+width], positions)
                yield from read_branches(d, selected, combined, seen | {name})
