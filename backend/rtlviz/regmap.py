"""P8 register decode analysis over the accepted normalized inventory IR.

Only wiring, constants, conjunctions, equality and mux branches establish facts.
Names recognize a bus convention; they never establish a decode or connectivity.
Address masks are retained: a canonical offset is not a unique address claim.
"""
from __future__ import annotations

from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re

from .graph import module_record, record
from .regs import Names, SUPPORTED, integer


VERSION = 'p8-3'
ADDRESS = re.compile(r'^(?:(?:s_)?axi_(?:aw|ar)addr|(?:(?:ps_)?(?:sys|bus)_)?addr)(?:_[io])?$', re.I)
WRITE_DATA = re.compile(r'^(?:(?:s_)?axi_wdata|(?:(?:ps_)?(?:sys|bus)_)?wdata)(?:_[io])?$', re.I)
READ_DATA = re.compile(r'^(?:(?:s_)?axi_rdata|(?:(?:ps_)?(?:sys|bus)_)?rdata)(?:_[io])?$', re.I)
WRITE_ENABLE = re.compile(r'^(?:(?:(?:ps_)?(?:sys|bus)_)?wen(?:_[io])?|slv_reg_wren)$', re.I)
READ_ENABLE = re.compile(r'^(?:(?:(?:ps_)?(?:sys|bus)_)?ren(?:_[io])?|slv_reg_rden)$', re.I)


def primitive_module(key, module):
    """Identify tool library records by provenance, not arbitrary blackboxing."""
    source = ((module.get('src') or {}).get('file') or '').replace('\\', '/')
    return key.startswith(('$_', '$__')) or ('/share/yosys/' in source and
        Path(source).name in {'cells_sim.v', 'cells_xtra.v', 'simcells.v', 'simlib.v'})


def bit_fields(positions):
    """Maximal contiguous bus lanes, never a table of individual bits."""
    result = []
    for i in sorted(set(positions)):
        if result and result[-1]['msb'] + 1 == i:
            result[-1]['msb'] = i
        else:
            result.append(dict(lsb=i, msb=i))
    return result


def constant(bits):
    if bits and all(b in ('0', '1') for b in bits):
        return sum(int(b) << i for i, b in enumerate(bits))
    return None


def merge(a, b):
    if a is None or b is None or any(k in a and a[k] != v for k, v in b.items()):
        return None
    return {**a, **b}


def absorbed_disjunction(alternatives):
    """Return a conjunction only when one alternative absorbs all others."""
    if not alternatives or any(a is None for a in alternatives):
        return None
    for candidate in sorted(alternatives, key=len):
        if all(all(other.get(k) == v for k, v in candidate.items()) for other in alternatives):
            return candidate
    return None


class Decode:
    def __init__(self, module):
        self.m = module_record(module)
        self.cells = self.m.get('cells', {})
        self.names = Names(dict(netnames=self.m.get('nets', {}),
                                ports={p['name']: p for p in self.m['ports']}))
        self.drivers = {}
        for name, c in self.cells.items():
            for pin, direction in c.get('directions', {}).items():
                if direction == 'output':
                    for i, bit in enumerate(c['connections'][pin]):
                        if not isinstance(bit, str):
                            self.drivers[bit] = name, pin, i
        self.addresses = []
        self.wdata = []
        self.strobes = []
        self.read_strobes = []
        named = [(p['name'], p) for p in self.m['ports']]
        named += sorted(self.m.get('nets', {}).items())
        for name, spec in named:
            bits = spec['bits']
            if ADDRESS.fullmatch(name) and not any(x['bits'] == bits for x in self.addresses):
                # Vector positions follow Yosys LSB-first order, including
                # nonzero declaration offsets, independently of display order.
                indices = ([spec['right'] + (i if spec['left'] >= spec['right'] else -i)
                            for i in range(len(bits))] if 'right' in spec else
                           [spec.get('offset', 0) + (len(bits)-1-i if spec.get('upto') else i)
                            for i in range(len(bits))])
                self.addresses.append(dict(name=name, bits=bits, indices=indices))
            if WRITE_DATA.fullmatch(name) and (spec.get('direction', 'input') == 'input'):
                self.wdata.append((name, bits))
            if WRITE_ENABLE.fullmatch(name) and len(bits) == 1:
                self.strobes.append((name, bits))
            if READ_ENABLE.fullmatch(name) and len(bits) == 1:
                self.read_strobes.append((name, bits))
        # AXI templates often use a named slv_reg_wren conjunction. Its name
        # is a convention inference, disclosed in each resulting write entry.
        self.disclosures = []
        self.steps = 0
        self.assumptions = {}
        self.unsupported_controls = {}
        self.omitted_branches = set()

    def note_unsupported(self, bits, active):
        key = tuple(bits), active
        if key not in self.unsupported_controls and len(self.unsupported_controls) < 24:
            self.unsupported_controls[key] = dict(self.assumptions)

    def control_diagnostics(self):
        """Bounded exact IR evidence for unsupported control shapes.

        Reports alone previously lost the cells needed to diagnose a rejected
        mux branch. No connectivity is inferred by this diagnostic inventory.
        """
        result = []
        boundaries = {b for a in self.addresses for b in a['bits']}
        boundaries |= {b for p in self.m['ports'] if p['direction'] == 'input' for b in p['bits']}
        for (bits, active), assumptions in self.unsupported_controls.items():
            cells, pending, seen = {}, list(bits), set()
            while pending and len(cells) < 16:
                bit = pending.pop()
                if isinstance(bit, str) or bit in boundaries or bit in seen:
                    continue
                seen.add(bit)
                driven = self.driver([bit])
                if not driven:
                    continue
                name, cell, _, _ = driven
                cells[name] = {k: cell.get(k, {}) for k in ('type', 'parameters', 'connections', 'directions')}
                if cell['type'] not in SUPPORTED:
                    pending.extend(b for p, values in cell['connections'].items()
                                   if cell.get('directions', {}).get(p) == 'input' for b in values)
            result.append(dict(signal=self.names.text(list(bits)), bits=list(bits), required=active,
                               module=self.m.get('name'), address_words=self.addresses,
                               bus_controls=[dict(name=n, bits=b, kind=kind) for kind, controls in
                                             (('write', self.strobes), ('read', self.read_strobes)) for n, b in controls],
                               assumptions=[dict(bit=b, value=v) for b, v in assumptions.items()],
                               cells=cells, truncated=bool(pending)))
        return result

    def signal_name(self, bits, *, storage=False):
        """Prefer complete RTL aliases over expanded sign/zero extension text.

        Internal storage names win over output aliases (slv_reg0 / S_AXI_RDATA).
        A covering declaration names sliced storage without inventing a new net.
        """
        ports = {p['name'] for p in self.m['ports']}
        nets = [(n, s) for n, s in self.m.get('nets', {}).items()
                if not n.startswith('$') and not READ_DATA.fullmatch(n)]
        def rank(item):
            n, s = item
            return n in ports, not bool(s.get('src')), len(s['bits']), len(n), n
        exact = [item for item in nets if item[1]['bits'] == bits]
        if exact:
            return min(exact, key=rank)[0]
        end = len(bits)
        while end and bits[end-1] == '0':
            end -= 1
        if end and end != len(bits):
            exact = [item for item in nets if item[1]['bits'] == bits[:end]]
            if exact:
                return min(exact, key=rank)[0]
        significant = end
        while significant > 1 and not isinstance(bits[significant-1], str) and bits[significant-1] == bits[significant-2]:
            significant -= 1
        if significant and significant != len(bits):
            exact = [item for item in nets if item[1]['bits'] == bits[:significant]]
            if exact:
                return min(exact, key=rank)[0]
        if storage:
            covering = [item for item in nets if bits and all(b in item[1]['bits'] for b in bits)]
            if covering:
                return min(covering, key=rank)[0]
        compact = self.names.text(bits[:significant]) if significant else str(constant(bits))
        return compact + ' (sign-extended)' if significant < end else compact

    def source_fields(self, bits, positions):
        # A retained source wire is a field boundary, irrespective of how
        # opt_dff split the storage producing it (notably a sign bit).
        significant = [bits[i] for i in positions]
        if significant and any(not n.startswith('$') and not READ_DATA.fullmatch(n)
                               and s['bits'] == significant
                               for n, s in self.m.get('nets', {}).items()):
            return bit_fields(positions)
        labels = {}
        for reg in self.m.get('registers', []):
            name = self.signal_name(reg['q_bits'], storage=True)
            for bit in reg['q_bits']:
                labels.setdefault(bit, name)
        names = {labels.get(bits[i]) for i in positions} - {None}
        if len(names) <= 1:
            return bit_fields(positions)
        fields = []
        for i in positions:
            name = labels.get(bits[i], self.signal_name([bits[i]]))
            if fields and fields[-1]['name'] == name and fields[-1]['msb'] + 1 == i:
                fields[-1]['msb'] = i
            else:
                fields.append(dict(name=name, lsb=i, msb=i))
        return fields

    def known(self, bits, seen=frozenset()):
        """Partial Boolean evaluation under explicitly deasserted reset only."""
        value = constant(bits)
        if value is not None:
            return value
        if bits and all(b in self.assumptions or b in ('0', '1') for b in bits):
            return sum((self.assumptions[b] if b in self.assumptions else int(b)) << i for i, b in enumerate(bits))
        key = tuple(bits)
        if key in seen:
            return None
        if len(bits) > 1:
            values = [self.known([b], seen | {key}) for b in bits]
            return sum(v << i for i, v in enumerate(values)) if all(v is not None for v in values) else None
        driven = self.driver(bits)
        if not driven:
            return None
        _, cell, pin, positions = driven
        c, kind = cell['connections'], cell['type']
        seen = seen | {key}
        val = lambda p: self.known(c.get(p, []), seen)
        if kind in ('$logic_not', '$reduce_or', '$reduce_bool', '$reduce_and'):
            values = [self.known([b], seen) for b in c['A']]
            if kind == '$reduce_and':
                return 0 if 0 in values else 1 if all(v == 1 for v in values) else None
            result = 1 if 1 in values else 0 if all(v == 0 for v in values) else None
            return (1-result if kind == '$logic_not' else result) if result is not None else None
        if kind == '$not':
            a = self.known(self.input_positions(cell, 'A', positions), seen)
            return None if a is None else (~a) & ((1 << len(bits))-1)
        if kind == '$mux':
            select = val('S')
            return self.known(self.project(c['B'] if select else c['A'], positions), seen) if select is not None else None
        if kind in ('$and', '$or'):
            def operand(pin):
                vector = c[pin]
                pad = vector[-1] if vector and integer(cell.get('parameters', {}).get(pin+'_SIGNED', '0')) else '0'
                return self.project(vector + [pad] * max(0, len(c['Y'])-len(vector)), positions)
            a = self.known(operand('A'), seen)
            b = self.known(operand('B'), seen)
        else:
            a, b = val('A'), val('B')
        if kind in ('$and', '$logic_and'):
            return 0 if a == 0 or b == 0 else int(bool(a) and bool(b)) if a is not None and b is not None else None
        if kind in ('$or', '$logic_or'):
            return 1 if a not in (None, 0) or b not in (None, 0) else 0 if a == b == 0 else None
        if kind in ('$eq', '$ne') and a is not None and b is not None:
            if len(c['A']) != len(c['B']) and all(integer(cell.get('parameters', {}).get(p, '0')) for p in ('A_SIGNED', 'B_SIGNED')):
                return None
            return int(a == b) if kind == '$eq' else int(a != b)
        if kind in ('$lt', '$le', '$gt', '$ge') and a is not None and b is not None:
            # Yosys compares signed only when both operands are signed.
            signed = all(integer(cell.get('parameters', {}).get(p, '0')) for p in ('A_SIGNED', 'B_SIGNED'))

            def value(v, width):
                return v - (1 << width) if signed and width and (v >> (width-1)) & 1 else v
            x, y = value(a, len(c['A'])), value(b, len(c['B']))
            return int({'$lt': x < y, '$le': x <= y, '$gt': x > y, '$ge': x >= y}[kind])
        return None

    def reset_terms(self, cell):
        self.assumptions = {}
        terms = {}
        for pin in ('ARST', 'SRST'):
            if pin in cell.get('connections', {}):
                active = integer(cell.get('parameters', {}).get(pin+'_POLARITY', '1'))
                inactive = self.condition(cell['connections'][pin], 1-active)
                if inactive is None:
                    self.note_unsupported(cell['connections'][pin], 1-active)
                    self.disclosures.append(f'{pin}: reset deassertion predicate unresolved')
                    return None
                terms = merge(terms, inactive)
        self.assumptions = terms or {}
        return terms

    def write_data_dependency(self, bits, seen=frozenset()):
        bus_bits = {b for _, bus in self.wdata for b in bus}
        for bit in bits:
            if bit in bus_bits:
                return True
            if isinstance(bit, str) or bit in seen:
                continue
            driven = self.driver([bit])
            if driven and driven[0] in {i['name'] for i in self.m.get('instances', [])}:
                # A child instance output is a hierarchy boundary: the child's
                # own map decides whether its read data echoes write data.
                continue
            if driven and driven[1]['type'] not in SUPPORTED:
                cell = driven[1]
                if any(self.write_data_dependency(c, seen | {bit}) for p, c in cell['connections'].items()
                       if cell.get('directions', {}).get(p) == 'input'):
                    return True
        return False

    def write_copy_candidate(self, bits, seen=frozenset()):
        """Preflight only wiring/mux copies before analyzing write controls.

        Arithmetic state in a DSP is not a candidate bus-written register.
        This does not accept a write: data_fields and its predicates still
        have to prove the actual bus slice on every reported branch.
        """
        if any(b in bus for _, bus in self.wdata for b in bits if not isinstance(b, str)):
            return True
        driven = self.driver(bits)
        if not driven or driven[0] in seen:
            return False
        name, cell, _, _ = driven
        if cell['type'] not in ('$mux', '$pmux', '$buf', '$_BUF_'):
            return False
        return any(self.write_copy_candidate(cell['connections'][p], seen | {name})
                   for p in ('A', 'B') if p in cell['connections'])

    def driver(self, bits):
        refs = [self.drivers.get(b) for b in bits]
        dynamic = [r for b, r in zip(bits, refs) if not isinstance(b, str)]
        if not dynamic or any(r is None for r in dynamic):
            return None
        if len({r[:2] for r in dynamic}) != 1:
            return None
        name, pin, _ = dynamic[0]
        return name, self.cells[name], pin, [b if isinstance(b, str) else r[2] for b, r in zip(bits, refs)]

    @staticmethod
    def project(bits, positions):
        return [i if isinstance(i, str) else bits[i] for i in positions]

    def input_positions(self, cell, pin, positions):
        bits = cell['connections'][pin]
        width = max((p+1 for p in positions if isinstance(p, int)), default=0)
        pad = bits[-1] if bits and integer(cell.get('parameters', {}).get(pin+'_SIGNED', '0')) else '0'
        return self.project(bits + [pad] * max(0, width-len(bits)), positions)

    def condition(self, bits, active=1, seen=frozenset()):
        """Return necessary literal equalities for an exact conjunction branch.

        Unrepresentable disjunction/inequality returns None, never a weakened
        condition. Scalar external controls remain literal constraints.
        """
        value = self.known(bits)
        if value is not None:
            return {} if bool(value) == bool(active) else None
        key = tuple(bits), active
        if key in seen:
            return None
        if len(bits) > 1:
            # SV truth conversion is OR-reduction, not an equality against 1.
            # Slang can preserve integer-width zero extension around a scalar
            # condition. Multiple independent unknown bits remain a
            # disjunction; identical/absorbed conjunctions can collapse exactly.
            values = [self.known([b]) for b in bits]
            if active:
                if 1 in values:
                    return {}
                unknown = list(dict.fromkeys(b for b, value in zip(bits, values) if value is None))
                if len(unknown) == 1:
                    return self.condition(unknown, 1, seen | {key})
                return absorbed_disjunction([self.condition([bit], 1, seen | {key}) for bit in unknown])
            result = {}
            for bit in bits:
                result = merge(result, self.condition([bit], 0, seen | {key}))
            return result
        if len(bits) == 1 and any(bits[0] in a['bits'] for a in self.addresses):
            # Address words are the symbolic bus boundary, including words
            # supplied by a PS/blackbox output. Do not trace their producer as
            # Boolean logic while unpacking a compare of address bits.
            return {bits[0]: active}
        driven = self.driver(bits)
        if not driven:
            return {bits[0]: active} if len(bits) == 1 and not isinstance(bits[0], str) else None
        name, cell, pin, positions = driven
        c, kind = cell['connections'], cell['type']
        operands = {}
        for p in ('A', 'B'):
            vector = c.get(p, [])
            if kind in ('$and', '$or') and len(bits) == 1:
                pad = vector[-1] if vector and integer(cell.get('parameters', {}).get(p+'_SIGNED', '0')) else '0'
                operands[p] = [vector[positions[0]]] if positions[0] < len(vector) else [pad]
            else:
                operands[p] = vector
        seen = seen | {key}
        if kind in SUPPORTED:
            return {bits[0]: active} if len(bits) == 1 else None
        # Preserve an actual strobe wire as evidence before expanding its cone.
        strobe = len(bits) == 1 and any(bits == s for _, s in self.strobes + self.read_strobes)
        if kind in ('$and', '$logic_and') and active:
            a, b = operands['A'], operands['B']
            result = merge(self.condition(a, 1, seen), self.condition(b, 1, seen))
        elif kind in ('$and', '$logic_and') and not active:
            a, b = self.known(operands['A']), self.known(operands['B'])
            if a not in (None, 0):
                result = self.condition(operands['B'], 0, seen)
            elif b not in (None, 0):
                result = self.condition(operands['A'], 0, seen)
            else:
                return None
        elif kind in ('$or', '$logic_or') and not active:
            result = merge(self.condition(operands['A'], 0, seen), self.condition(operands['B'], 0, seen))
        elif kind in ('$or', '$logic_or') and active:
            a, b = self.known(operands['A']), self.known(operands['B'])
            if a == 0:
                result = self.condition(operands['B'], 1, seen)
            elif b == 0:
                result = self.condition(operands['A'], 1, seen)
            else:
                result = absorbed_disjunction([self.condition(operands['A'], 1, seen),
                                               self.condition(operands['B'], 1, seen)])
        elif kind in ('$reduce_and',) and active:
            result = {}
            for bit in c['A']:
                result = merge(result, self.condition([bit], 1, seen))
        elif kind == '$reduce_and' and not active:
            unknown = [b for b in c['A'] if self.known([b]) != 1]
            if len(unknown) != 1:
                return None
            result = self.condition(unknown, 0, seen)
        elif kind == '$logic_not':
            result = self.condition(c['A'], 1-active, seen)
        elif kind in ('$not', '$_NOT_'):
            result = self.condition(self.input_positions(cell, 'A', positions), 1-active, seen)
        elif kind in ('$reduce_or', '$reduce_bool') and not active:
            result = {}
            for bit in c['A']:
                result = merge(result, self.condition([bit], 0, seen))
        elif kind in ('$reduce_or', '$reduce_bool') and active:
            result = self.condition(c['A'], 1, seen)
        elif kind == '$eq' and active:
            if len(c['A']) != len(c['B']) and all(integer(cell.get('parameters', {}).get(p, '0')) for p in ('A_SIGNED', 'B_SIGNED')):
                return None
            result = self.equal(c['A'], c['B'], seen)
        elif kind in ('$eq', '$ne') and len(c['A']) == len(c['B']) == 1:
            a, b = constant(c['A']), constant(c['B'])
            invert = (kind == '$eq' and not active) or (kind == '$ne' and active)
            if b is not None:
                result = self.equal(c['A'], [str(b ^ int(invert))], seen)
            elif a is not None:
                result = self.equal(c['B'], [str(a ^ int(invert))], seen)
            else:
                return None
        elif kind == '$ne' and not active:
            if len(c['A']) != len(c['B']) and all(integer(cell.get('parameters', {}).get(p, '0')) for p in ('A_SIGNED', 'B_SIGNED')):
                return None
            result = self.equal(c['A'], c['B'], seen)
        elif (kind == '$ne' and active) or (kind == '$eq' and not active):
            if len(c['A']) != len(c['B']) and all(integer(cell.get('parameters', {}).get(p, '0')) for p in ('A_SIGNED', 'B_SIGNED')):
                return None
            result = self.unequal(c['A'], c['B'], seen)
        elif kind in ('$buf', '$_BUF_'):
            result = self.condition(self.project(c['A'], positions), active, seen)
        elif kind == '$mux':
            select = self.known(c['S'])
            a, b = self.project(c['A'], positions), self.project(c['B'], positions)
            if select is not None:
                result = self.condition(b if select else a, active, seen)
            elif a == b:
                result = self.condition(a, active, seen)
            elif self.known(a) is not None and bool(self.known(a)) != bool(active):
                result = merge(self.condition(c['S'], 1, seen), self.condition(b, active, seen))
            elif self.known(b) is not None and bool(self.known(b)) != bool(active):
                result = merge(self.condition(c['S'], 0, seen), self.condition(a, active, seen))
            else:
                return None
        elif kind == '$shl' and active and len(bits) == 1 and constant(c['A']) == 1:
            # Common one-hot sys_cs = 1 << sys_addr[...]. One output bit
            # being high proves the shift amount exactly.
            shift = positions[0]
            if shift >= 1 << len(c['B']):
                return None
            result = self.equal(c['B'], [str((shift >> i) & 1) for i in range(len(c['B']))], seen)
        else:
            # An internal handshake may itself be a stateful/complex signal;
            # retain the convention strobe but do not infer its bus protocol.
            return {bits[0]: active} if strobe else None
        return merge(result, {bits[0]: active}) if strobe else result

    def equal(self, a, b, seen=frozenset()):
        # Yosys unsigned zero-extends equality operands. Refuse signed unequal
        # lengths at the caller by requiring a literal constant extension.
        width = max(len(a), len(b))
        a, b = a + ['0'] * (width-len(a)), b + ['0'] * (width-len(b))
        result = {}
        for x, y in zip(a, b):
            if x == y:
                continue
            if y in ('0', '1') and not isinstance(x, str):
                result = merge(result, self.condition([x], int(y), seen))
            elif x in ('0', '1') and not isinstance(y, str):
                result = merge(result, self.condition([y], int(x), seen))
            else:
                return None
            if result is None:
                return None
        return result

    def unequal(self, a, b, seen=frozenset()):
        """Negation of a literal pattern, simplified under reset assumptions.

        make_patterns_logic compares packed reset/control bits with a constant.
        Each mismatch is a clause alternative. Do not turn a remaining genuine
        disjunction into a conjunction or treat an x-default as a binary value.
        """
        width = max(len(a), len(b))
        a, b = a + ['0'] * (width-len(a)), b + ['0'] * (width-len(b))
        alternatives = []
        for x, y in zip(a, b):
            if x == y and x not in ('x', 'z'):
                continue
            vx, vy = self.known([x]), self.known([y])
            if vx is not None and vy is not None:
                if vx != vy:
                    return {}
                continue
            if vy is not None:
                alternatives.append(self.condition([x], 1-vy, seen))
            elif vx is not None:
                alternatives.append(self.condition([y], 1-vx, seen))
            else:
                alternatives.append(None)
        return absorbed_disjunction(alternatives)

    def branches(self, bits, constraints=None, evidence=(), seen=frozenset()):
        """Trace only mux/buffer wiring. Arithmetic is a terminal, not a copy."""
        constraints = {} if constraints is None else constraints
        self.steps += 1
        if self.steps > 20000:
            if 'Decode traversal budget exceeded; results are partial.' not in self.disclosures:
                self.disclosures.append('Decode traversal budget exceeded; results are partial.')
            return
        key = tuple(bits)
        driven = self.driver(bits)
        if not driven or key in seen:
            yield bits, constraints, evidence
            return
        name, cell, pin, positions = driven
        c, kind = cell['connections'], cell['type']
        if kind in ('$buf', '$_BUF_'):
            yield from self.branches(self.project(c['A'], positions), constraints,
                                     evidence + (name,), seen | {key})
        elif kind in ('$mux', '$pmux'):
            width = len(c['Y'])
            selectors = c['S']
            choices = [(c['A'], [(s, 0) for s in selectors])]
            if kind == '$mux':
                choices.append((c['B'], [(selectors[0], 1)]))
            else:
                for i, s in enumerate(selectors):
                    # Parallel case branches require the other selectors false.
                    # Their complement is not generally a conjunction. Equality
                    # decodes on the same address prove exclusivity below.
                    choices.append((c['B'][i*width:(i+1)*width], [(s, 1)]))
            for data, conditions in choices:
                projected = self.project(data, positions)
                if projected and all(b in ('x', 'z') for b in projected):
                    self.omitted_branches.add((name, 'x-default', tuple(conditions)))
                    continue
                terms = constraints
                contradictory = False
                saved = self.assumptions
                branch_known = merge(saved, constraints)
                try:
                    # The enable may already prove this address selector.
                    # Evaluate its complement in that context rather than
                    # mistaking an unreachable feedback arm for an unknown
                    # multibit inequality. Keep the proving terms in terms.
                    self.assumptions = branch_known or saved
                    contradictory = branch_known is None
                    for s, active in conditions:
                        predicate = self.condition([s], active)
                        contradictory |= (predicate is None and self.known([s]) is not None) or (
                            predicate is not None and terms is not None and merge(terms, predicate) is None)
                        terms = merge(terms, predicate)
                    if branch_known is None:
                        terms = None
                finally:
                    self.assumptions = saved
                if terms is None:
                    if contradictory or constant(projected) is not None:
                        self.omitted_branches.add((name, 'unreachable/default', tuple(conditions)))
                    else:
                        self.disclosures.append(f'{name}: unsupported branch predicate; branch omitted')
                        for s, active in conditions:
                            if self.condition([s], active) is None and self.known([s]) is None:
                                self.note_unsupported([s], active)
                if terms is not None:
                    if kind == '$pmux' and data is not c['A']:
                        selected = conditions[0][0]
                        # Refuse overlapping parallel selectors. Disjointness
                        # follows only from conflicting literal assignments.
                        selected_terms = self.condition([selected], 1)
                        other_terms = [self.condition([s], 1) for s in selectors
                                       if s != selected and self.known([s]) != 0]
                        if any(other is None or merge(selected_terms, other) is not None for other in other_terms):
                            self.disclosures.append(f'{name}: parallel read/write selectors not proven exclusive')
                            continue
                    yield from self.branches(projected, terms,
                                             evidence + (name,), seen | {key})
        else:
            yield bits, constraints, evidence

    def address(self, constraints):
        choices = []
        for a in self.addresses:
            value = mask = 0
            for bit, index in zip(a['bits'], a['indices']):
                if bit in constraints and index >= 0:
                    mask |= 1 << index
                    value |= constraints[bit] << index
            if mask:
                choices.append((mask.bit_count(), a, value, mask))
        return max(choices, key=lambda c: c[0])[1:] if choices else None

    def data_fields(self, bits):
        for name, bus in self.wdata:
            # Only a source slice followed by high zero extension is a copy.
            # Dropping low/interspersed zeros would turn a shift/repack into
            # fabricated bus bit fields.
            end = len(bits)
            while end and bits[end-1] == '0':
                end -= 1
            dynamic = bits[:end]
            if not dynamic or any(isinstance(b, str) or b not in bus for b in dynamic):
                continue
            indices = [bus.index(b) for b in dynamic]
            if indices == list(range(indices[0], indices[0]+len(indices))):
                return name, [dict(lsb=indices[0], msb=indices[-1])], len(dynamic)
        return None


def local_map(module, *, source_options=None):
    d = Decode(module)
    m = d.m
    from .regmap_source import readback_labels
    labels, label_manifest = (readback_labels(m, **(source_options or {})) if d.addresses and any(
        p['direction'] == 'output' and READ_DATA.fullmatch(p['name']) for p in m['ports']) else ({}, {}))
    entries = []
    for reg in m.get('registers', []):
        cell = d.cells.get(reg['id'], {})
        c = cell.get('connections', {})
        if cell.get('type') not in SUPPORTED:
            continue
        if not d.write_copy_candidate(c.get('D', [])):
            continue
        terms = d.reset_terms(cell)
        if terms is None:
            continue
        if 'EN' in c:
            terms = merge(terms, d.condition(c['EN'], integer(cell['parameters'].get('EN_POLARITY', '1'))))
        if terms is None:
            if 'EN' in c:
                d.note_unsupported(c['EN'], integer(cell.get('parameters', {}).get('EN_POLARITY', '1')))
            d.disclosures.append(f"{reg['q']}: enable is not a supported conjunction")
            continue
        for bits, predicates, evidence in d.branches(c.get('D', []), terms):
            data = d.data_fields(bits)
            address = d.address(predicates)
            strobes = [name for name, b in d.strobes if predicates.get(b[0]) == 1]
            if not data:
                continue
            if not address or not strobes:
                d.disclosures.append(f"{reg['q']}: write-data path has no proven address/strobe conjunction")
                continue
            a, offset, mask = address
            entries.append(dict(offset=offset, address_mask=mask, address_bus=a['name'],
                                address_bits=a['bits'], address_indices=a['indices'],
                                name=d.signal_name(reg['q_bits'], storage=True), width=data[2], fields=data[1], access='WO',
                                reset=reg.get('reset_value'), src=reg.get('src'),
                                confidence='inferred',
                                inference='Bus convention and register name; decode and data wiring are IR evidence.',
                                evidence=sorted(set(evidence + (reg['id'],))),
                                conditions=[dict(signal=d.names.text([b]), value=v) for b, v in sorted(predicates.items(), key=lambda item: str(item[0]))],
                                q_bits=reg['q_bits'], strobes=strobes))

    # Cross only the response stage directly driving each read endpoint.
    # Frontends may split its data and constant-padding lanes into cells.
    from .regmap_read import response_branches
    read_ports = [p for p in m['ports'] if p['direction'] == 'output' and READ_DATA.fullmatch(p['name'])]
    for port in read_ports:
        d.assumptions = {}
        storage = [e['q_bits'] for e in entries if e['access'] != 'RO']
        for bits, predicates, evidence in response_branches(d, port['bits'], storage=storage):
            meaningful = [b for b in bits if b != '0']
            matched = [e for e in entries if e['access'] != 'RO' and meaningful and
                       any(b in e['q_bits'] for b in meaningful)]
            address = d.address(predicates)
            for e in matched:
                read_positions = [i for i, bit in enumerate(bits) if bit in e['q_bits']]
                read_fields = bit_fields(read_positions)
                if address and (address[1], address[2]) == (e['offset'], e['address_mask']):
                    e['access'] = 'R/W'
                    e['read_fields'] = read_fields
                    e['evidence'] = sorted(set(e['evidence']) | set(evidence))
                elif not address:
                    # Direct readback with no address decoding is readable at
                    # every address, including this evidenced write location.
                    if all(bit not in {b for a in d.addresses for b in a['bits']} for bit in predicates):
                        e['access'] = 'R/W'
                        e['read_fields'] = read_fields
            covered = {i for i, bit in enumerate(bits) for e in matched
                       if address and (e['offset'], e['address_mask']) == (address[1], address[2])
                       and bit in e['q_bits']}
            data_positions = [i for i, b in enumerate(bits) if not isinstance(b, str)]
            if not data_positions:
                data_positions = list(range(len(bits)))
            elif not covered:
                # Sign extension and repeated read lanes do not create new
                # independent register bits. Retain their bus copies below.
                seen_bits = set()
                independent = []
                for i in data_positions:
                    if bits[i] not in seen_bits:
                        independent.append(i)
                        seen_bits.add(bits[i])
                data_positions = independent
            data_positions = [i for i in data_positions if i not in covered]
            if address and data_positions:
                a, offset, mask = address
                name = 'constant' if constant(bits) is not None else d.signal_name(bits)
                label = labels.get((a['name'], offset, port['name']))
                if label and label['name'] in m.get('parameters', {}) and constant(bits) is not None:
                    try:
                        parameter = int(str(m['parameters'][label['name']]), 0)
                    except ValueError:
                        parameter = None
                    if parameter is not None and parameter & ((1 << len(bits))-1) == constant(bits):
                        name = label['name']
                elif label and constant(bits) is None:
                    alias = m.get('nets', {}).get(label['name'])
                    alias_bits = alias['bits'] if alias else None
                    same = alias_bits is None or bits == alias_bits[:len(bits)]
                    if alias_bits and len(alias_bits) < len(bits):
                        tail = bits[len(alias_bits):]
                        same = bits[:len(alias_bits)] == alias_bits and (
                            all(b == '0' for b in tail) or all(b == alias_bits[-1] for b in tail))
                    if same:
                        name = label['name']
                entries.append(dict(offset=offset, address_mask=mask, address_bus=a['name'],
                                    address_bits=a['bits'], address_indices=a['indices'],
                                    name=name, width=len(data_positions),
                                    fields=d.source_fields(bits, data_positions), value=constant(bits),
                                    access='RO', reset=None, src=port.get('src'), confidence='inferred',
                                    inference='Readback name inferred from exact source wiring.',
                                    evidence=list(evidence), q_bits=meaningful, strobes=[],
                                    conditions=[dict(signal=d.names.text([b]), value=v) for b, v in sorted(predicates.items(), key=lambda item: str(item[0]))]))
                first_positions = {bits[p]: p for p in data_positions if not isinstance(bits[p], str)}
                copies = [dict(bus_bit=i, source_bit=first_positions[b]) for i, b in enumerate(bits)
                          if b in first_positions and i != first_positions[b]]
                if copies:
                    entries[-1]['read_copies'] = copies
                    entries[-1]['bus_width'] = len(bits)
                if label and name == label['name']:
                    entries[-1]['label_src'] = label['src']
                    entries[-1]['inference'] = ('Symbolic parameter label from syntax; address and constant value independently verified in IR.'
                        if constant(bits) is not None else 'Named readback reference from source syntax; address and bit lanes from IR. Alias agreement checked where retained.')
                from .regmap_memory import annotate_indexed
                annotate_indexed(d, entries[-1], bits)
    unique = {}
    for e in entries:
        key = (e['offset'], e['address_mask'], e['name'], json.dumps(e['fields']), e.get('value'),
               json.dumps(e.get('conditions', [])) if e['access'] == 'RO' else '')
        if key in unique:
            prior = unique[key]
            prior['access'] = 'R/W' if {prior['access'], e['access']} != {prior['access']} else prior['access']
            prior['evidence'] = sorted(set(prior['evidence'] + e['evidence']))
        else:
            unique[key] = e
        a = next(a for a in d.addresses if a['name'] == e['address_bus'])
        full = sum(1 << i for i in a['indices'] if i >= 0)
        if e['address_mask'] != full:
            d.disclosures.append(f"{e['name']}: partial address decode mask {e['address_mask']:#x}; canonical offset has aliases")
    if m.get('blackbox') or not m.get('connectivity_available'):
        d.disclosures.append('Implementation connectivity unavailable; no register map claimed.')
    entries = list(unique.values())
    groups = defaultdict(list)
    for e in entries:
        if e['access'] in ('WO', 'R/W'):
            groups[e['offset'], e['address_mask'], e['address_bus'], e['access']].append(e)
    for group in groups.values():
        if len(group) < 2:
            continue
        group.sort(key=lambda e: e['fields'][0]['lsb'])
        lanes = [i for e in group for f in e['fields'] for i in range(f['lsb'], f['msb']+1)]
        if len(lanes) != len(set(lanes)):
            continue  # Overlapping conditional banks are not one register.
        names = list(dict.fromkeys(e['name'] for e in reversed(group)))
        combined = {**group[0], 'name': names[0] if len(names) == 1 else '{' + ', '.join(names) + '}',
                    'fields': [{**f, 'name': e['name']} for e in group for f in e['fields']],
                    'width': len(lanes), 'members': group,
                    'q_bits': [b for e in group for b in e['q_bits']],
                    'evidence': sorted({s for e in group for s in e['evidence']}),
                    'strobes': sorted({s for e in group for s in e['strobes']}),
                    'reset': None, 'conditions': [],
                    'field_conditions': [dict(name=e['name'], fields=e['fields'], conditions=e.get('conditions', [])) for e in group],
                    'inference': 'Grouped nonoverlapping storage fields; each member retains its own write conditions.'}
        if all('read_fields' in e for e in group):
            combined['read_fields'] = bit_fields(i for e in group for f in e['read_fields'] for i in range(f['lsb'], f['msb']+1))
        if all(e.get('reset') is not None for e in group):
            combined['reset'] = '; '.join(f"{e['name']}={e['reset']}" for e in group)
        entries = [e for e in entries if not any(e is member for member in group)] + [combined]
    if d.omitted_branches:
        d.disclosures.append(f'{len(d.omitted_branches)} reset/contradictory, x-default or constant-default branches omitted; no register decode claimed for those branches.')
    address_ports = [p for p in m['ports'] if p['direction'] == 'input' and ADDRESS.fullmatch(p['name'])]
    enable_ports = [p for p in m['ports'] if p['direction'] == 'input' and WRITE_ENABLE.fullmatch(p['name'])]
    if entries:
        classification = 'matched'
        reason = f'{len(entries)} IR decode entries extracted' + ('; unresolved/alias details in module disclosures' if d.disclosures else '')
    elif not address_ports or not enable_ports:
        classification = 'not a register slave'
        reason = 'no supported input address port' if not address_ports else 'no supported input write-enable port'
    else:
        classification = 'unsupported pattern'
        reason = 'address/write-enable ports exist but no supported register decode was proved'
        if d.disclosures:
            reason += ': ' + '; '.join(sorted(set(d.disclosures))[:3])
    if classification != 'matched':
        d.disclosures.append(classification + ': ' + reason)
    return dict(entries=sorted(entries, key=lambda e: (e['offset'], e['name'], e['access'])),
                decode_diagnostics=d.control_diagnostics(),
                classification=classification, classification_reason=reason,
                bus_ports=[p['name'] for p in address_ports + enable_ports], label_manifest=label_manifest,
                coverage='Recognized structural patterns only. Access labels describe observed paths; omitted paths may add access.',
                disclosures=sorted(set(d.disclosures)))


def root_word_bits(top, entries):
    """Data width of the root bus: the read-data port/net paired by name with
    the composed root address bus (same prefix, as bus detection itself uses).
    None when the pairing is absent or ambiguous; wide driver values are then
    never split into bus words."""
    roots = {e.get('root_bus') for e in entries if e.get('root_bus')}
    if len(roots) != 1:
        return None
    root = roots.pop()
    cut = root.lower().rfind('addr')
    if cut < 0:
        return None
    prefix = root[:cut].lower()
    named = [(p['name'], p['bits']) for p in top.get('ports', []) if p['direction'] == 'output']
    named += [(n, v['bits']) for n, v in top.get('nets', {}).items()]
    widths = {len(bits) for name, bits in named
              if READ_DATA.fullmatch(name) and name.lower().startswith(prefix)
              and name.lower()[len(prefix):].startswith('rdata')}
    return widths.pop() if len(widths) == 1 else None


def register_map(design, *, driver_dir=None, bus_base=None):
    """Compose constraints through exact instance wiring, preserving masks.

    A module-local offset remains available when composition fails. A physical
    CPU base outside this design is never supplied by a module/instance name.
    """
    design = record(design)
    modules = {k: module_record(v) for k, v in design['modules'].items()}
    from .ir import reachable_module_keys
    reached = reachable_module_keys(design)
    snapshot = design.get('config_snapshot', {})
    from .config import validate_bus_base
    if bus_base is None:
        bus_base = snapshot.get('regmap', {}).get('bus_base')
    validate_bus_base(bus_base)
    source_options = dict(include_dirs=snapshot.get('include_dirs', []), defines=snapshot.get('defines', {}))
    skipped = {k for k, m in modules.items() if primitive_module(k, m)}
    maps = {k: local_map(m, source_options=source_options) for k, m in sorted(modules.items()) if k not in skipped}
    entries, disclosures = [], []

    from .regmap_hierarchy import compose
    entries, disclosures = compose(modules, maps, design['top'], skipped)
    decoded_mask = 0
    for entry in entries:
        for key in ('address_mask', 'write_address_mask', 'read_address_mask'):
            decoded_mask |= entry.get(key) or 0
    for entry in entries:
        entry['rtl_offset'] = entry['address']
        entry['rtl_address_mask'] = entry['address_mask']
        entry['address_mask_scope'] = 'rtl_offset'
        entry['bus_base'] = bus_base
        for kind in ('write', 'read'):
            if kind+'_address' in entry:
                entry[kind+'_rtl_offset'] = entry[kind+'_address']
                if bus_base is not None and entry[kind+'_address'] is not None:
                    entry[kind+'_address'] += bus_base
        if bus_base is not None and entry['address'] is not None:
            entry['address'] += bus_base
    if bus_base is None:
        disclosures.append(f'No bus_base supplied: addresses and driver comparison use RTL-decoded bits only (mask {decoded_mask:#x}); PS mapping is not inferred.')
    else:
        disclosures.append(f'User-supplied assumption: bus_base={bus_base:#x}; CPU address = bus_base + RTL offset. Undecoded address bits remain aliases; no mapping-window size is inferred.')
    if skipped:
        disclosures.append(f'{len(skipped)} primitive cell types skipped')
    for key, local in maps.items():
        disclosures.extend(f'{key}: {s}' for s in local['disclosures'])
    report = dict(version=VERSION, modules=maps, entries=entries, disclosures=sorted(set(disclosures)),
                  bus_base=bus_base, rtl_decoded_mask=decoded_mask,
                  assumptions=[] if bus_base is None else [dict(kind='user', setting='regmap.bus_base', value=bus_base)],
                  primitive_types_skipped=len(skipped),
                  based_on_revision=design.get('based_on_revision'),
                  current_revision=design.get('current_revision'),
                  frontend=design.get('frontend'), split_results=design.get('split_results', []))
    report['module_audit'] = [dict(module=key, base_name=modules[key].get('base_name', key),
                                 classification=local['classification'], reason=local['classification_reason'],
                                 bus_ports=local['bus_ports'], entries=len(local['entries']),
                                 reachable=key in reached,
                                 source=(modules[key].get('src') or {}).get('file'))
                              for key, local in sorted(maps.items())]
    audited_bases = {r['base_name'] for r in report['module_audit']}
    audited_sources = {str(Path(r['source']).resolve()) for r in report['module_audit'] if r.get('source')}
    for source in snapshot.get('files', []):
        if Path(source).stem not in audited_bases and str(Path(source).resolve()) not in audited_sources:
            report['module_audit'].append(dict(module=Path(source).stem, base_name=Path(source).stem,
                classification='unsupported pattern', entries=0, bus_ports=[], reachable=False, source=str(source),
                reason='configured source has no corresponding elaborated inventory module; no port/decode facts claimed'))
    report['module_audit'].sort(key=lambda r: r['module'])
    driver_manifest = {}
    if driver_dir is not None:
        from .regmap_driver import parse_drivers, driver_diff
        parsed = parse_drivers(Path(driver_dir))
        driver_manifest = parsed['manifest']
        word_bits = root_word_bits(modules.get(design['top'], {}), entries)
        report['driver_diff'] = driver_diff(entries, parsed, bus_base=bus_base, decoded_mask=decoded_mask,
                                            word_bits=word_bits)
    implementation = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                      for p in (Path(__file__), Path(__file__).with_name('regmap_driver.py'),
                                Path(__file__).with_name('regmap_source.py'),
                                Path(__file__).with_name('regmap_hierarchy.py'),
                                Path(__file__).with_name('regmap_select.py'),
                                Path(__file__).with_name('regmap_memory.py'),
                                Path(__file__).with_name('regmap_read.py'),
                                Path(__file__).with_name('regmap_driver_ast.py'),
                                Path(__file__).with_name('regmap_driver_instances.py'))}
    semantic = dict(version=VERSION, drivers=driver_manifest, implementation=implementation)
    # Strip run/presentation snapshots from the semantic identity. The input
    # IR connectivity is included, allowing honest hand-built IR fixtures too.
    semantic['ir'] = dict(top=design['top'], modules=modules, scope=design.get('scope'),
                          based_on_revision=design.get('based_on_revision'),
                          current_revision=design.get('current_revision'),
                          split_results=design.get('split_results', []))
    semantic['label_sources'] = {p: h for m in maps.values() for p, h in m['label_manifest'].items()}
    semantic['label_options'] = source_options
    semantic['assumptions'] = dict(bus_base=bus_base)
    report['semantic_hash'] = hashlib.sha256(json.dumps(semantic, sort_keys=True, default=str).encode()).hexdigest()
    return report
