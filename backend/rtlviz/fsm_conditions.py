"""State-local Boolean simplification for FSM presentation, never path analysis.

Only equivalence-preserving rewrites are used. Opaque controls stay named
derived predicates. Original extracted transition cubes remain untouched.
"""

from .fsm_netlist import integer


def negate(expr):
    if isinstance(expr, bool):
        return not expr
    if expr[0] == 'not':
        return expr[1]
    if expr[0] in ('and', 'or'):
        return combine('or' if expr[0] == 'and' else 'and', [negate(x) for x in expr[1]])
    return ('not', expr)


def combine(kind, expressions):
    identity = kind == 'and'
    terms = set()
    for expr in expressions:
        if isinstance(expr, bool):
            if expr != identity:
                return not identity
            continue
        terms.update(expr[1] if expr[0] == kind else [expr])
    if any(negate(expr) in terms for expr in terms):
        return not identity
    # Absorption: a | (a & b) = a, and its dual.
    opposite = 'and' if kind == 'or' else 'or'
    factors = {expr: set(expr[1]) if expr[0] == opposite else {expr} for expr in terms}
    terms = {expr for expr in terms if not any(
        factors[other] < factors[expr] for other in terms if other != expr)}
    if not terms:
        return identity
    if len(terms) == 1:
        return next(iter(terms))
    return (kind, tuple(sorted(terms, key=repr)))


def format_condition(expr):
    if isinstance(expr, bool):
        return 'always' if expr else 'never'
    if expr[0] == 'atom':
        return expr[1]
    if expr[0] == 'not':
        child = expr[1]
        if child[0] == 'atom':
            text = child[1]
            if ' == ' in text:
                return text.replace(' == ', ' != ', 1)
            if ' != ' in text:
                return text.replace(' != ', ' == ', 1)
            return '!' + text
        return '!(' + format_condition(child) + ')'
    separator = ' && ' if expr[0] == 'and' else ' || '
    return separator.join('(' + format_condition(child) + ')' if child[0] in ('and', 'or')
                          else format_condition(child) for child in expr[1])


class _TooComplex(Exception):
    pass


class StateControl:
    def __init__(self, netlist, env, name):
        self.netlist, self.env, self.name = netlist, env, name
        self.visits = 0

    def opaque(self):
        return ('atom', f'derived logic ({self.name})')

    def truth(self, bits, seen):
        value = self.netlist.value(bits, self.env)
        if value is not None:
            return bool(value)
        leaf = self.netlist.leaves.get(tuple(bits))
        if leaf and len(bits) > 1:
            return negate(('atom', f'{leaf} == 0')) if len(leaf) <= 32 else self.opaque()
        return combine('or', [self.bit(bit, seen) for bit in bits])

    def bit(self, bit, seen=frozenset()):
        self.visits += 1
        if self.visits > 128 or len(seen) > 32:
            raise _TooComplex
        value = self.netlist.value([bit], self.env)
        if value is not None:
            return bool(value)
        if bit in self.netlist.leaf_bits:
            name, offset = self.netlist.leaf_bits[bit]
            width = next(len(bits) for bits, leaf in self.netlist.leaves.items() if leaf == name)
            label = name if width == 1 else f'{name}[{offset}]'
            return ('atom', label) if len(label) <= 40 else self.opaque()
        driver = self.netlist.drivers.get(bit)
        if not driver or bit in seen:
            return self.opaque()
        name, port, offset = driver
        cell = self.netlist.cells[name]
        c, kind = cell['connections'], cell['type']
        seen = seen | {bit}
        if kind in ('$logic_not', '$reduce_bool', '$reduce_or', '$reduce_and'):
            if kind == '$reduce_and':
                return combine('and', [self.bit(x, seen) for x in c['A']])
            truth = self.truth(c['A'], seen)
            return negate(truth) if kind == '$logic_not' else truth
        if kind in ('$logic_and', '$logic_or'):
            return combine('and' if kind == '$logic_and' else 'or',
                           [self.truth(c['A'], seen), self.truth(c['B'], seen)])
        if kind == '$not':
            return negate(self.bit(c['A'][offset], seen)) if offset < len(c['A']) else self.opaque()
        if kind in ('$eq', '$ne'):
            # Prefer a single named word predicate to a conjunction of bits.
            for a, b in (('A', 'B'), ('B', 'A')):
                leaf = self.netlist.leaves.get(tuple(c[a]))
                constant = self.netlist.value(c[b], self.env)
                if leaf and len(c[a]) > 1 and constant is not None and len(leaf) <= 32:
                    atom = ('atom', f'{leaf} == {constant}')
                    return negate(atom) if kind == '$ne' else atom
            width = max(len(c['A']), len(c['B']))
            vectors = []
            signed = all(integer(cell.get('parameters', {}).get(p, '0')) for p in ('A_SIGNED', 'B_SIGNED'))
            for p in ('A', 'B'):
                bits = list(c[p])
                pad = bits[-1] if signed and bits else '0'
                vectors.append(bits + [pad] * (width - len(bits)))
            comparisons = []
            for a, b in zip(*vectors):
                x, y = self.bit(a, seen), self.bit(b, seen)
                comparisons.append(combine('or', [combine('and', [x, y]),
                    combine('and', [negate(x), negate(y)])]))
            equality = combine('and', comparisons)
            return negate(equality) if kind == '$ne' else equality
        if kind in ('$mux', '$pmux'):
            select = self.netlist.value(c['S'], self.env)
            if select is not None and (select == 0 or kind == '$mux' or select.bit_count() == 1):
                chosen = c['A'] if select == 0 else c['B']
                start = 0 if select == 0 or kind == '$mux' else (select.bit_length()-1) * len(c['Y'])
                return self.bit(chosen[start+offset], seen)
        return self.opaque()


def display_transitions(machine, controls, netlist, register, env):
    """Substitute source state/reset, discard false cubes and merge edges by OR."""
    grouped = {}
    for source, state in machine['states'].items():
        local = {**env, register: integer(state['encoding'])} if register else env
        formulas = []
        for index, bit in enumerate(controls):
            control = StateControl(netlist, local, f'ctrl{index}')
            try:
                formulas.append(control.bit(bit))
            except _TooComplex:
                formulas.append(control.opaque())
        for transition in machine['transitions']:
            if transition['source'] != source:
                continue
            terms = [expr if bit == '1' else negate(expr)
                     for bit, expr in zip(reversed(transition['pattern']), formulas) if bit in '01']
            condition = combine('and', terms)
            if condition is False:
                continue
            key = source, transition['target']
            grouped[key] = combine('or', [grouped.get(key, False), condition])
    edges = []
    for (source, target), condition in grouped.items():
        label = format_condition(condition)
        if len(label) > 96 or '\n' in label or '\r' in label:
            label = f'derived logic (edge{len(edges)})'
        edges.append(dict(source=source, target=target, condition=label))
    return edges
