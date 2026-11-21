"""One response stage at a read endpoint, preserving split register lanes.

Only registers directly driving the endpoint are crossed. Their clocks/edges
must agree and all capture/reset predicates are retained. Their D cones are
then wiring/mux traces; a second sequential stage remains a terminal.
"""
from .regmap import merge
from .regs import SUPPORTED, integer


def arst_terms(d, c, p):
    if 'ARST' not in c:
        return {}
    return d.condition(c['ARST'], 1-integer(p.get('ARST_POLARITY', '1')))


def response_branches(d, bits, *, known=None, storage=(), walk=None, allow_read_strobe=False):
    walk = walk or d.branches
    known = dict(known or {})
    saved = d.assumptions
    groups = {}
    storage_bits = {b for q in storage for b in q}
    for lane, bit in enumerate(bits):
        ref = d.drivers.get(bit)
        if ref and ref[1] == 'Q' and d.cells[ref[0]]['type'] in SUPPORTED:
            name, _, position = ref
            if any(q in storage_bits for q in d.cells[name]['connections']['Q']):
                continue  # Directly readable bus storage is not a response D.
            groups.setdefault(name, []).append((lane, position))
    if not groups:
        d.assumptions = known
        try:
            yield from walk(bits, {})
        finally:
            d.assumptions = saved
        return

    terms, clock, slices = {}, None, []
    try:
        for name, lanes in groups.items():
            cell = d.cells[name]
            c, p = cell['connections'], cell.get('parameters', {})
            edge = p.get('CLK_POLARITY')
            identity = (tuple(c.get('CLK', [])), integer(edge) if edge is not None else None)
            if len(groups) > 1 and (not identity[0] or identity[1] is None or (
                    clock is not None and identity != clock)):
                d.disclosures.append('Read endpoint response slices have different or unknown clocks/edges; response crossing withheld.')
                return
            clock = identity
            d.assumptions = merge(known, terms)
            if d.assumptions is None:
                return
            # Capture alternatives. A synchronous reset is also how frontends
            # encode a constant response arm (e.g. upper lanes zero at one
            # offset): its active branch captures SRST_VALUE. An async reset,
            # and an inactive enable, never capture a response.
            common = {}
            for pin in ('ARST', 'EN'):
                if pin not in c:
                    continue
                active = integer(p.get(pin+'_POLARITY', '1'))
                common = merge(common, d.condition(c[pin], active if pin == 'EN' else 1-active))
                if common is None:
                    d.disclosures.append(f'{name}: read response {pin} predicate unresolved or contradictory')
                    return
            data = [c['D'][position] for _, position in lanes]
            alternatives = [(common, data, False)]
            if 'SRST' in c:
                active = integer(p.get('SRST_POLARITY', '1'))
                value = str(p.get('SRST_VALUE', ''))
                inactive = merge(common, d.condition(c['SRST'], 1-active))
                # $sdffce: reset only while enabled; $sdffe/$sdff: reset wins.
                gated = cell['type'] == '$sdffce'
                reset = merge(common if gated else arst_terms(d, c, p), d.condition(c['SRST'], active))
                bits_value = [value[::-1][position] if set(value) <= {'0', '1'} and len(value) > position else None
                              for _, position in lanes]
                alternatives = [a for a in [(inactive, data, False)] +
                                ([(reset, bits_value, True)] if None not in bits_value else []) if a[0] is not None]
                if not alternatives:
                    d.disclosures.append(f'{name}: read response SRST predicate unresolved or contradictory')
                    return
            slices.append((name, lanes, alternatives))

        # A zero-padding response slice may have no address predicate of its
        # own. Its companion data slice supplies that predicate; all slices
        # must still capture under their own evidenced controls.
        states = [(list(bits), terms, tuple(groups))]
        for name, lanes, alternatives in slices:
            next_states = []
            for assembled, predicates, evidence in states:
                for capture, data, is_constant in alternatives:
                    combined = merge(predicates, capture)
                    d.assumptions = merge(known, combined) if combined is not None else None
                    if d.assumptions is None:
                        continue
                    branches = [(data, combined, ())] if is_constant else walk(data, combined)
                    for branch, actual, cells in branches:
                        updated = list(assembled)
                        for (lane, _), bit in zip(lanes, branch):
                            updated[lane] = bit
                        next_states.append((updated, actual, evidence + tuple(cells)))
                        if len(next_states) > 2048:
                            d.disclosures.append('Read response branch budget exceeded; response crossing withheld.')
                            return
            states = next_states

        accepted = []
        for branch, predicates, evidence in states:
            # Caller-supplied address terms (e.g. a child's exact register
            # offset) were assumptions while walking, so a branch they select
            # carries no predicate of its own on those bits. They are part of
            # the proof of selection: retain them in the returned predicates.
            full = merge(known, predicates) if known else predicates
            if full is None:
                continue
            write_capture = any(full.get(b[0]) == 1 for _, b in d.strobes)
            read_capture = any(full.get(b[0]) == 1 for _, b in d.read_strobes)
            if (not write_capture and (d.address(full) or (allow_read_strobe and read_capture))
                    and not d.write_data_dependency(branch)):
                accepted.append((branch, full, evidence))
        # A non-response register remains its Q boundary, never its data cone.
        if not accepted:
            d.assumptions = known
            accepted = list(walk(bits, {}))
    finally:
        d.assumptions = saved
    yield from accepted
