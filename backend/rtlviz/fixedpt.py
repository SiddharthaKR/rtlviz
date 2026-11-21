"""Arithmetic loss analysis over IR, with supplementary syntax-only locations."""
from collections import defaultdict, deque

from .fixedpt_source import AssignmentLocations
from .fixedpt_ranges import ArithmeticRanges, required_width
from .graph import module_record, record
from .regs import integer

ARITHMETIC = {'$mul', '$add', '$sub', '$neg', '$shl', '$sshl', '$shr', '$sshr'}
TRANSFER = {'$pos', '$buf', '$_BUF_', '$mux', '$pmux', '$concat', '$slice'}


def entry(kind, severity, message, src, **details):
    src = record(src) or {}
    return dict(kind=kind, severity=severity, file=src.get('file'),
                line=src.get('line'), message=message, **details)


def constant(bits, signed=False):
    if bits and all(b in ('0', '1') for b in bits):
        value = sum(int(b) << i for i, b in enumerate(bits))
        return value - (1 << len(bits)) if signed and bits[-1] == '1' else value
    return None


def unextend(bits):
    """Remove only explicit repeated sign bits, never distinct wire bits."""
    bits = list(bits)
    while len(bits) > 1 and not isinstance(bits[-1], str) and bits[-1] == bits[-2]:
        bits.pop()
    return bits


def fixed_point_warnings(module, modules=None, *, include_dirs=(), defines=None):
    m = module_record(module)
    if m.get('blackbox'):
        return []
    modules = modules or {}
    regs = {r['id']: r for r in m.get('registers', [])}
    # Instances/vendor primitives are boundaries, not arithmetic operators.
    cells = {n: c for n, c in m.get('cells', {}).items() if c['type'].startswith('$') and c['type'] not in modules}
    named = {n: s for n, s in sorted(m.get('nets', {}).items()) if not n.startswith('$')}
    locations = AssignmentLocations(m, include_dirs=include_dirs, defines=defines)
    ranges = ArithmeticRanges(cells)
    warnings, seen = [], set()
    alias_owners = {}
    loads, drivers = defaultdict(list), defaultdict(list)

    def data_pins(name, cell):
        if name in regs:
            return ['D']
        if cell['type'] in ARITHMETIC | TRANSFER:
            return [p for p in ('A', 'B') if p in cell['connections'] and
                    not (p == 'B' and cell['type'] in {'$shr', '$sshr', '$shl', '$sshl'})]
        return []

    def outputs(cell):
        return [cell['connections'].get(p, []) for p, d in cell['directions'].items() if d == 'output']

    derived = set()
    for name, cell in cells.items():
        for pin in data_pins(name, cell):
            for bit in set(cell['connections'][pin]):
                if not isinstance(bit, str):
                    loads[bit].append((name, pin))
        for vector in outputs(cell):
            for bit in set(vector):
                if not isinstance(bit, str):
                    drivers[bit].append(name)
                    if cell['type'] in ARITHMETIC:
                        derived.add(bit)
    # Bit-position transfer keeps configuration/bus fields independent. Mux
    # select bits and clock/reset/control pins never confer arithmetic lineage.
    changed = True
    while changed:
        changed = False
        for name, cell in cells.items():
            if name not in regs and cell['type'] not in TRANSFER:
                continue
            cc = cell['connections']
            source = cc.get('D', []) if name in regs else cc.get('A', [])
            branches = [source]
            if cell['type'] in {'$mux', '$pmux'}:
                width = len(cc.get('Y', []))
                branches += [cc.get('B', [])[i:i + width] for i in range(0, len(cc.get('B', [])), max(1, width))]
            elif cell['type'] == '$concat':
                branches = [cc.get('A', []) + cc.get('B', [])]
            elif cell['type'] == '$slice':
                branches = [source[integer(cell['parameters'].get('OFFSET')):]]
            for out in outputs(cell):
                for position, bit in enumerate(out):
                    if not isinstance(bit, str) and bit not in derived and any(
                            position < len(branch) and branch[position] in derived for branch in branches):
                        derived.add(bit)
                        changed = True

    def arithmetic_value(bits):
        signal_bits = {bit for bit in bits if not isinstance(bit, str)}
        return bool(signal_bits) and signal_bits <= derived

    whole = defaultdict(set)
    starts = defaultdict(list)
    for name, spec in named.items():
        bits = unextend(spec['bits'])
        whole[tuple(bits)].add(name)
        for low, bit in enumerate(bits):
            if not isinstance(bit, str):
                starts[bit].append((name, bits, low))

    def consumers(bits):
        return sorted({item for bit in bits if not isinstance(bit, str) for item in loads[bit]})

    def numeric_use(bits, initial=None):
        if any(p['direction'] == 'output' and len(unextend(p['bits'])) > 1 and
               unextend(p['bits']) == list(bits) for p in m['ports']):
            return True
        pending = deque([(initial, list(bits))] if initial else [(c, list(bits)) for c in consumers(bits)])
        visited = set()
        while pending:
            (name, pin), vector = pending.popleft()
            if (name, pin) in visited:
                continue
            visited.add((name, pin))
            cell = cells[name]
            if initial is None and unextend(cell['connections'][pin]) != vector:
                continue
            if len(unextend(cell['connections'][pin])) <= 1:
                continue
            if name in regs or cell['type'] in ARITHMETIC:
                return True
            for out in outputs(cell):
                if any(p['direction'] == 'output' and len(unextend(p['bits'])) > 1 and
                       unextend(p['bits']) == unextend(out) for p in m['ports']):
                    return True
                pending.extend((c, unextend(out)) for c in consumers(out))
        return False

    def destinations(bits, initial=None):
        targets = set(whole.get(tuple(unextend(bits)), ()))
        if targets:
            return targets
        pending = deque([initial] if initial else consumers(bits))
        visited = set()
        while pending:
            name, pin = pending.popleft()
            if name in visited:
                continue
            visited.add(name)
            cell = cells[name]
            for out in outputs(cell):
                aliases = whole.get(tuple(unextend(out)), set())
                if aliases:
                    targets.update(aliases)
                elif name in regs:
                    targets.add(regs[name]['q'])
                else:
                    pending.extend(consumers(out))
        return targets

    def forced_literals(bits, value):
        """Literal implications only, e.g. OR(a,b)=0 forces a=0 and b=0."""
        if len(bits) != 1:
            return {}
        pending, facts = [(bits[0], value)], {}
        while pending and len(facts) <= 256:
            bit, expected = pending.pop()
            if isinstance(bit, str):
                if bit not in {'0', '1'} or int(bit) != expected:
                    return {}
                continue
            if bit in facts:
                if facts[bit] != expected:
                    return {}
                continue
            facts[bit] = expected
            if len(drivers[bit]) != 1:
                continue
            cell = cells[drivers[bit][0]]
            cc, kind = cell['connections'], cell['type']
            if kind in {'$not', '$_NOT_'}:
                if len(cc.get('A', [])) == len(cc.get('Y', [])) and bit in cc.get('Y', []):
                    pending.append((cc['A'][cc['Y'].index(bit)], 1 - expected))
                continue
            if cc.get('Y') != [bit]:
                continue  # Remaining rules concern a complete scalar predicate.
            if kind == '$logic_not' and (len(cc.get('A', [])) == 1 or expected == 1):
                pending.extend((b, 1 - expected) for b in cc.get('A', []))
            elif kind in {'$buf', '$_BUF_', '$pos'} and len(cc.get('A', [])) == 1:
                pending.append((cc['A'][0], expected))
            elif kind in {'$reduce_or', '$reduce_bool'} and expected == 0:
                pending.extend((b, 0) for b in cc.get('A', []))
            elif kind == '$reduce_and' and expected == 1:
                pending.extend((b, 1) for b in cc.get('A', []))
            elif (kind in {'$or', '$logic_or'} and expected == 0 or
                  kind in {'$and', '$logic_and'} and expected == 1):
                if len(cc.get('A', [])) == len(cc.get('B', [])) == 1:
                    pending.extend((cc[p][0], expected) for p in ('A', 'B'))
        return facts if not pending else {}

    def folded_captures(parent, low, width, initial):
        """Prove a retained mux slice bypassed by opt_dff's reset absorption.

        This attaches provenance to an existing slice, without adding a data
        edge. SDFF data, reset value and inactive-reset implication must agree
        exactly with the source mux's data/constant choice.
        """
        consumer_name, consumer_pin = initial
        consumer = cells[consumer_name]
        pc = consumer['connections']
        if (consumer['type'] != '$mux' or consumer_pin not in {'A', 'B'} or
                pc.get(consumer_pin) != parent[low:low + width] or len(pc.get('S', [])) != 1):
            return []
        process_reset = pc.get('B' if consumer_pin == 'A' else 'A', [])
        common = set.intersection(*(set(drivers[b]) for b in parent if not isinstance(b, str))) if any(
            not isinstance(b, str) for b in parent) else set()
        if len(common) != 1:
            return []
        mux_name = next(iter(common))
        mux = cells[mux_name]
        mc = mux['connections']
        if mux['type'] != '$mux' or unextend(mc.get('Y', [])) != parent or len(mc.get('S', [])) != 1:
            return []
        results = []
        for data_pin, reset_pin in [('A', 'B'), ('B', 'A')]:
            data = mc.get(data_pin, [])[low:low + width]
            reset = mc.get(reset_pin, [])[low:low + width]
            if len(data) != width or len(reset) != width or any(b not in {'0', '1'} for b in reset):
                continue
            for name, reg in regs.items():
                cc, params = cells[name]['connections'], cells[name]['parameters']
                if reg['reset_kind'] != 'sync' or reg.get('reset_active') not in {0, 1} or cc.get('D') != data:
                    continue
                value = params.get('SRST_VALUE')
                if value is None or isinstance(value, str) and set(value) - {'0', '1'}:
                    continue
                reset_bits = [str((integer(value) >> i) & 1) for i in range(width)]
                if reset_bits != reset or process_reset != reset:
                    continue
                facts = forced_literals(cc.get('SRST', []), 1 - reg['reset_active'])
                if facts.get(mc['S'][0]) != int(data_pin == 'B'):
                    continue
                if facts.get(pc['S'][0]) != int(consumer_pin == 'B'):
                    continue
                results.append(dict(target=reg['q'], register=name, source_mux=mux_name,
                    retained_process_mux=consumer_name,
                    source_slice_bits=parent[low:low + width], capture_data_bits=data,
                    reset_bits=reset, inactive_reset_implies_select=int(data_pin == 'B')))
        return results

    def bias(bits, k, visited=None):
        if k <= 0 or k > len(bits):
            return False
        bits = unextend(bits)
        if len(bits) < k:
            return False
        if all(b == '0' for b in bits[:k]):
            return 'discarded_bits_zero'
        visited = set() if visited is None else visited
        key = tuple(bits)
        if key in visited:
            return False
        visited = visited | {key}
        candidates = set.intersection(*(set(drivers[b]) for b in bits if not isinstance(b, str))) if any(
            not isinstance(b, str) for b in bits) else set()
        if len(candidates) != 1:
            return False
        for name in candidates:
            cell, cc = cells[name], cells[name]['connections']
            if not any(unextend(out)[:len(bits)] == bits for out in outputs(cell)):
                continue
            effective_signed = bool(integer(cell['parameters'].get('A_SIGNED')) and integer(cell['parameters'].get('B_SIGNED')))
            if cell['type'] == '$add' and any(constant(cc.get(pin, []), effective_signed) == 1 << (k - 1) for pin in ('A', 'B')):
                return 'half_lsb_constant'
            if name in regs:
                evidence = bias(cc.get('D', [])[:len(bits)], k, visited)
                if evidence:
                    return evidence
            if cell['type'] in {'$pos', '$buf', '$_BUF_'}:
                evidence = bias(cc.get('A', [])[:len(bits)], k, visited)
                if evidence:
                    return evidence
            if cell['type'] == '$mux':
                evidence = [bias(cc.get(pin, [])[:len(bits)], k, visited) for pin in ('A', 'B')]
                if all(evidence):
                    return evidence[0] if evidence[0] == evidence[1] else 'half_lsb_constant_or_exact_zero'
        return False

    def guard_condition(bits, desired, required, top, signed, visited=frozenset()):
        """Recognize sign-extension tests, respecting mux branch polarity.

        Return (proved representable, excluded overflow polarities, witnesses).
        The two PID checks exclude upper-sign=0/mixed and upper-sign=1/mixed.
        Both exclusions are needed; parity of an arbitrary wide bus is not proof.
        """
        if len(bits) != 1 or bits[0] in visited:
            return False, set(), set()
        if len(drivers[bits[0]]) != 1:
            return False, set(), set()
        visited = visited | {bits[0]}
        for name in drivers[bits[0]]:
            cell, cc = cells[name], cells[name]['connections']
            kind = cell['type']
            if kind in {'$not', '$logic_not'}:
                if kind == '$logic_not' and desired == 1 and required <= set(cc.get('A', [])):
                    return True, set(), {name}
                safe, excluded, ops = guard_condition(cc.get('A', []), 1 - desired, required, top, signed, visited)
                return safe, excluded, ops | {name}
            if (kind in {'$logic_or', '$or'} and desired == 0 or
                    kind in {'$logic_and', '$and'} and desired == 1):
                parts = [guard_condition(cc.get(pin, []), desired, required, top, signed, visited) for pin in ('A', 'B')]
                return any(p[0] for p in parts), set().union(*(p[1] for p in parts)), {name}.union(*(p[2] for p in parts))
            if kind in {'$reduce_or', '$reduce_bool', '$reduce_and', '$reduce_xor'}:
                data = cc.get('A', [])
                if set(data) == required and ((kind in {'$reduce_or', '$reduce_bool'} and desired == 0) or
                        (signed and kind == '$reduce_and' and desired == 1) or
                        (signed and kind == '$reduce_xor' and len(data) == len(required) == 2 and desired == 0)):
                    return True, set(), {name}
                if (kind in {'$reduce_or', '$reduce_bool'} and desired == 0 or kind == '$reduce_and' and desired == 1):
                    parts = [guard_condition([b], desired, required, top, signed, visited) for b in data]
                    return any(p[0] for p in parts), set().union(*(p[1] for p in parts)), {name}.union(*(p[2] for p in parts))
            if kind not in {'$eq', '$ne', '$eqx', '$nex'}:
                continue
            equality = desired == (0 if kind in {'$ne', '$nex'} else 1)
            for data_pin, literal_pin in [('A', 'B'), ('B', 'A')]:
                data, literal = cc.get(data_pin, []), cc.get(literal_pin, [])
                value = constant(literal)
                if value is None:
                    continue
                if equality and required <= set(data) and (value == 0 or signed and value == (1 << len(data)) - 1):
                    return True, set(), {name}
                if not signed or equality or len(data) != 2 or data[1] != top or value not in {1, 2}:
                    continue
                polarity = 0 if value == 1 else 1
                if len(required) == 2 and set(data) == required:
                    return False, {polarity}, {name}
                for reduction in drivers[data[0]]:
                    reduced = cells[reduction]
                    expected = '$reduce_or' if polarity == 0 else '$reduce_and'
                    if reduced['type'] == expected and set(reduced['connections'].get('A', [])) == required - {top}:
                        return False, {polarity}, {name, reduction}
        return False, set(), set()

    def guarded(parent, low, width, initial, source):
        if initial is None:
            return []  # A separately assigned alias may also have unguarded uses.
        kept = parent[low:low + width]
        signed = named.get(source, {}).get('signed')
        if signed is None and source in locations.signed_names:
            signed = True
        required = set(parent[low + width - (0 if signed is False else 1):])
        pending = deque([(initial, kept, frozenset(), frozenset())])
        visited = set()
        while pending:
            (name, pin), vector, excluded, witnesses = pending.popleft()
            state = name, pin, excluded
            if state in visited:
                continue
            visited.add(state)
            cell, cc = cells[name], cells[name]['connections']
            if name in regs and pin == 'D' and unextend(cc.get('D', [])) == vector:
                reg = regs[name]
                if reg['reset_kind'] == 'sync' and reg.get('reset_active') in {0, 1}:
                    safe, rules, ops = guard_condition(cc.get('SRST', []), 1 - reg['reset_active'], required, parent[-1], signed)
                    if safe or (excluded | rules) == {0, 1}:
                        return sorted(witnesses | ops | {name})
                continue
            if cell['type'] != '$mux' or pin not in {'A', 'B'} or unextend(cc.get(pin, [])) != vector:
                continue
            other = unextend(cc.get('B' if pin == 'A' else 'A', []))
            if other == vector:
                continue
            safe, rules, ops = guard_condition(cc.get('S', []), int(pin == 'B'), required, parent[-1], signed)
            excluded = excluded | rules
            witnesses = witnesses | ops | {name}
            if safe or excluded == {0, 1}:
                return sorted(witnesses)
            for out in outputs(cell):
                for consumer in consumers(out):
                    pending.append((consumer, unextend(out), excluded, witnesses))
        return []

    def located(src, origin, targets, source):
        exact = locations.find(targets, source)
        if exact:
            return dict(file=exact['file'], line=exact['line']), dict(location='exact',
                location_origin='source assignment', location_source_hash=exact['source_hash'])
        return src, dict(location=f'approximate ({origin})', location_origin=origin)

    def annotate(parent, low, width, src, origin, *, source=None, targets=(), initial=None,
                 output_width=None, natural_width=None, folded_capture=None):
        if width <= 1 or not arithmetic_value(parent):
            return
        src, location = located(src, origin, targets, source)
        details = dict(input_net=source, output_nets=sorted(targets), shift=low,
                       output_width=output_width or width, retained_width=width, **location)
        if natural_width is not None:
            details['natural_width'] = natural_width
        if folded_capture:
            details['folded_capture_witness'] = folded_capture
        def emit(kind, severity, message, **extra):
            value = entry(kind, severity, message, src, **details, **extra)
            key = (kind, value['file'], value['line'], source, tuple(sorted(targets)), low, width, natural_width)
            if key not in seen:
                seen.add(key)
                warnings.append(value)
        if low > 0:
            rounded = bias(parent, low)
            rounding = rounded or 'not_evidenced'
            emit('fixed_point', 'info', f'x2^-{low}; arithmetic LSB drop, output width {details["output_width"]}',
                 scale=f'x2^-{low}', rounding=rounding)
            if not rounded:
                emit('truncation', 'warning', f'arithmetic LSB drop x2^-{low} without evidenced rounding',
                     scale=f'x2^-{low}', rounding=rounding)
        if low + width < (natural_width or len(parent)):
            guards = guarded(parent, low, width, initial, source) if natural_width is None else []
            emit('msb_drop', 'info' if guards else 'warning',
                 'arithmetic MSB drop; ' + ('source overflow/saturation guard selects another value' if guards else 'overflow guard not evidenced'),
                 guard_cells=guards, dropped_msb_bits=(natural_width or len(parent)) - low - width)

    def slices(bits, src, origin, *, destination=None, initial=None):
        meaningful = unextend(bits)
        if len(meaningful) <= 1:
            return
        if destination is None and tuple(meaningful) in whole:
            return
        pos = 0
        while pos < len(meaningful):
            if isinstance(meaningful[pos], str):
                pos += 1
                continue
            candidates = []
            for source, parent, low in starts[meaningful[pos]]:
                if source == destination:
                    continue
                if destination is not None and parent == meaningful:
                    continue  # Parallel aliases cannot hide their common slice.
                length = 0
                while pos + length < len(meaningful) and low + length < len(parent) and meaningful[pos + length] == parent[low + length]:
                    length += 1
                if length > 1 and arithmetic_value(parent):
                    candidates.append((length, len(parent), source, parent, low))
            if not candidates:
                pos += 1
                continue
            complete = [v for v in candidates if v[4] == 0 and v[0] == len(v[3])]
            if complete:
                # A complete alias embedded in a readback/concatenation is a
                # routed field, not another application of its original slice.
                pos += max(v[0] for v in complete)
                continue
            length, _, source, parent, low = max(candidates, key=lambda v: (v[0], v[1], v[2]))
            kept = parent[low:low + length]
            aliases = whole.get(tuple(meaningful), set())
            if destination and len(aliases) > 1 and pos == 0 and length == len(meaningful):
                identity = tuple(meaningful), source
                if identity not in alias_owners:
                    exact = sorted(n for n in aliases if locations.find({n}, source))
                    alias_owners[identity] = (exact or sorted(aliases))[0]
                if destination != alias_owners[identity]:
                    pos += length
                    continue
            if numeric_use(meaningful if destination else kept, initial):
                targets = {destination} if destination else destinations(kept, initial)
                annotate(parent, low, length, src, origin, source=source, targets=targets,
                         initial=initial, output_width=len(bits) if destination else length)
            elif initial:
                for capture in folded_captures(parent, low, length, initial):
                    target = capture['target']
                    annotate(parent, low, length, src, origin, source=source, targets={target},
                             initial=initial, folded_capture={k: v for k, v in capture.items() if k != 'target'})
            pos += length

    for name, spec in named.items():
        slices(spec['bits'], spec.get('src'), 'net declaration: ' + name, destination=name)
    for name, cell in sorted(cells.items()):
        cc, params, src = cell['connections'], cell['parameters'], cell.get('src')
        if cell['type'] in {'$shr', '$sshr', '$slice'}:
            k = (integer(params.get('OFFSET')) if cell['type'] == '$slice' else
                 constant(cc.get('B', []), bool(integer(params.get('B_SIGNED')))))
            source_bits = unextend(cc.get('A', []))
            source = next(iter(sorted(whole.get(tuple(source_bits), ()))), None)
            if k is not None and k >= 0:
                annotate(source_bits, k, min(len(cc.get('Y', [])), max(0, len(source_bits) - k)),
                         src, 'shift/slice cell: ' + name, source=source,
                         targets=destinations(cc.get('Y', [])), output_width=len(cc.get('Y', [])))
            elif k is None and any(bit in derived for bit in source_bits):
                warnings.append(entry('fixed_point', 'info', 'arithmetic right shift x2^-k; k is dynamic or unknown', src,
                    cell=name, scale='x2^-k', shift=None, location='approximate (shift cell)', location_origin='shift cell'))
        for pin in data_pins(name, cell):
            slices(cc[pin], src, 'cell input: ' + name + '.' + pin, initial=(name, pin))
            bits = cc[pin]
            for net, spec in named.items():
                nb = spec['bits']
                if not nb or spec.get('signed') is not True:
                    continue
                if nb[-1] != '0' and len(bits) > len(nb) and bits[:len(nb)] == nb and bits[len(nb):] == ['0'] * (len(bits) - len(nb)):
                    warnings.append(entry('sign_extension', 'warning', f'signed {net} is zero extended at {name}.{pin}; sign extension gap',
                        src, input_net=net, location=f'approximate (cell input: {name}.{pin})'))
                if bits == nb and params.get(pin + '_SIGNED') is not None and not integer(params[pin + '_SIGNED']):
                    warnings.append(entry('signed_to_unsigned', 'warning', f'signed {net} used as unsigned at {name}.{pin}',
                        src, input_net=net, location=f'approximate (cell input: {name}.{pin})'))
        for pin, direction in cell['directions'].items():
            if pin + '_WIDTH' in params and len(cc.get(pin, [])) != integer(params[pin + '_WIDTH']):
                warnings.append(entry('port_width', 'warning', f'{name}.{pin}: connected width {len(cc.get(pin, []))}, declared width {integer(params[pin + "_WIDTH"])}',
                    src, connected_width=len(cc.get(pin, [])), declared_width=integer(params[pin + '_WIDTH']), location='approximate (cell port)'))
        if cell['type'] in {'$add', '$sub', '$mul'}:
            bounds = ranges.operation(cell)
            if bounds is None:
                warnings.append(entry('arithmetic_unknown', 'info',
                    'arithmetic operand has X/Z bits; significant result width unavailable', src,
                    cell=name, location='approximate (arithmetic cell)', location_origin='arithmetic cell'))
                continue
            signed = bool(integer(params.get('A_SIGNED')) and integer(params.get('B_SIGNED')))
            natural = required_width(bounds, signed)
            out = cc.get('Y', [])
            if len(out) < natural:
                annotate(out, 0, len(out), src, 'arithmetic cell: ' + name,
                         targets=destinations(out), natural_width=natural)
    for port in m['ports']:
        if port['direction'] != 'output':
            continue
        for net, spec in named.items():
            nb, bits = spec['bits'], port['bits']
            if (spec.get('signed') is True and nb and nb[-1] != '0' and len(bits) > len(nb) and
                    bits[:len(nb)] == nb and bits[len(nb):] == ['0'] * (len(bits) - len(nb))):
                warnings.append(entry('sign_extension', 'warning', f'signed {net} is zero extended at port {port["name"]}; sign extension gap',
                    port.get('src'), input_net=net, location='approximate (output port)'))
            if spec.get('signed') is True and spec['bits'] == bits and port.get('signed') is False:
                warnings.append(entry('signed_to_unsigned', 'warning', f'signed {net} drives unsigned port {port["name"]}',
                    port.get('src'), input_net=net, location='approximate (output port)'))
    for instance in m['instances']:
        target = modules.get(instance['module'])
        if target is None or module_record(target).get('blackbox') or instance.get('blackbox'):
            continue
        for port in module_record(target)['ports']:
            bits = instance['connections'].get(port['name'])
            if bits is not None and len(bits) != port['width']:
                warnings.append(entry('port_width', 'warning', f'{instance["name"]}.{port["name"]}: connected width {len(bits)}, declared width {port["width"]}',
                    instance.get('src'), connected_width=len(bits), declared_width=port['width'], location='approximate (instance port)'))
    return warnings
