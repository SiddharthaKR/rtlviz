"""Word-level IR graph with pin boundaries and explicit unsupported relations.

Pin boundaries retain mux branches and memory ports without making a memory
storage edge traversable. Wire edges retain the exact intersecting net bits.
"""
from collections import defaultdict
from dataclasses import asdict, is_dataclass

import networkx as nx

from .regs import Names, integer


def record(value):
    return asdict(value) if is_dataclass(value) else value


def module_record(module):
    module = record(module)
    return {**module, 'ports': [record(p) for p in module.get('ports', [])],
            'registers': [record(r) for r in module.get('registers', [])],
            'instances': [record(i) for i in module.get('instances', [])]}


class ClockResolver:
    def __init__(self, module):
        self.module = module
        self.names = Names(dict(netnames=module.get('nets', {}),
                                ports={p['name']: p for p in module['ports']}))
        self.drivers = {}
        self.used_ports = set()
        self.port_sources = {}
        self.warnings = []
        for cell in module.get('cells', {}).values():
            for pin, direction in cell['directions'].items():
                if direction == 'output':
                    for bit in cell['connections'].get(pin, []):
                        self.drivers[bit] = cell

    def resolve(self, bits, edge, seen=None):
        seen = set() if seen is None else seen
        if len(bits) != 1 or edge not in {'pos', 'neg'}:
            self.warnings.append('clock source/active edge unavailable: ' + self.names.text(bits))
            return dict(source=self.names.text(bits), edge=None, group=None)
        bit = bits[0]
        if bit in seen:
            return dict(source=self.names.text(bits), edge=edge, group=None)
        seen = seen | {bit}
        source_port = None
        for port in self.module['ports']:
            if port['direction'] == 'input' and bit in port['bits']:
                self.used_ports.add(port['name'])
                source_port = source_port or port
        cell = self.drivers.get(bit)
        if cell:
            kind, c = cell['type'], cell['connections']
            if kind in {'$not', '$_NOT_'} and len(c.get('A', [])) == 1:
                return self.resolve(c['A'], 'neg' if edge == 'pos' else 'pos', seen)
            if kind in {'$buf', '$_BUF_', 'BUFG', 'IBUF', 'OBUF'}:
                return self.resolve(c.get('A', c.get('I', [])), edge, seen)
            if kind == 'BUFGCE' and c.get('CE') == ['1']:
                return self.resolve(c.get('I', []), edge, seen)
            if kind == 'BUFGCE' or kind in {'$and', '$logic_and'}:
                self.warnings.append('gated clock starts a new source: ' + self.names.text(bits))
        if isinstance(bit, str):
            self.warnings.append('constant clock: capture edges not established')
            return dict(source='constant clock ' + self.names.text(bits), edge=None, group=None)
        if source_port:
            position = source_port['bits'].index(bit)
            source = source_port['name']
            if len(source_port['bits']) > 1:
                index = (source_port['right'] + position if source_port['left'] >= source_port['right']
                         else source_port['right'] - position)
                source += '[' + str(index) + ']'
            self.port_sources[source] = source_port['name'], position
            return dict(source=source, edge=edge, group=None)
        return dict(source=self.names.text(bits), edge=edge, group=None)


class ModuleGraph:
    def __init__(self, module):
        self.module = module_record(module)
        self.graph = nx.DiGraph()
        self.cuts = []
        self.clock = ClockResolver(self.module)
        self.names = self.clock.names
        self.sources, self.sinks = defaultdict(list), defaultdict(list)
        self.inputs, self.outputs = {}, {}
        self.reset_bits = set()
        self.clock_provenance = {}
        self.exclusions = []
        self.absorbed_gates = absorbed_mux_gates(self.module)
        for reg in self.module['registers']:
            c = self.module['cells'][reg['id']]['connections']
            self.reset_bits.update(c.get('ARST', []))
            if reg['id'] not in self.absorbed_gates:
                self.reset_bits.update(c.get('SRST', []))
        for memory in self.module.get('memories', []):
            for port in memory['ports']:
                for bits in port['reset_init'].get('connections', {}).values():
                    self.reset_bits.update(bits)

    def pin(self, node, bits, direction, **attrs):
        self.graph.add_node(node, **attrs)
        for bit in bits:
            if not isinstance(bit, str) and bit not in self.reset_bits:
                (self.sources if direction == 'output' else self.sinks)[bit].append(node)
        return node

    def arc(self, start, end, *, weight=0, domain=None, enables=(), gates=(),
            excluded=None, routes=None, terms=(), literal_terms=()):
        self.graph.add_edge(start, end, weight=weight, domain=domain,
                            enables=tuple(enables), gates=tuple(gates),
                            excluded=excluded, routes=routes, terms=tuple(terms),
                            literal_terms=tuple(literal_terms))

    def literal(self, bits, value):
        # Literal refinement may use the select itself, never the names of
        # leaves of a logic cone (those remain unindexed gate annotations).
        if len(bits) != 1 or isinstance(bits[0], str):
            return ()
        return ((self.names.text(bits), str(value), 0),)

    def term(self, bits, value):
        name = self.names.text(bits)
        original_bits = bits
        seen = set()
        while len(bits) == 1 and bits[0] not in seen:
            seen.add(bits[0])
            driver = self.clock.drivers.get(bits[0])
            if not driver or driver['type'] not in {'$buf', '$_BUF_'}:
                break
            bits = driver['connections'].get('A', [])
        # Only literal module-local constants; never infer alias contradictions.
        if bits and all(b in ('0', '1') for b in bits):
            actual = sum(int(b) << i for i, b in enumerate(bits))
            aliases = [(n, s) for n, s in self.module.get('nets', {}).items()
                       if s['bits'] == original_bits and not n.startswith('$')]
            source = record(self.module.get('src'))
            if aliases:
                name, spec = sorted(aliases)[0]
                source = record(spec.get('src')) or source
            location = f'{source["file"]}:{source["line"]}' if source else 'source unavailable'
            return (), (None if actual == value else dict(net=name, value=str(value),
                evidence=f"{name} tied {len(bits)}'b{''.join(reversed(bits))} at {location}"))
        return self.gate_names(original_bits), None

    # Cells whose select/control cones may be traced back to named RTL signals.
    TRACE = {'$not', '$_NOT_', '$buf', '$_BUF_', '$pos', '$and', '$or', '$xor', '$xnor',
             '$logic_not', '$logic_and', '$logic_or', '$reduce_and', '$reduce_or',
             '$reduce_bool', '$reduce_xor', '$reduce_xnor', '$eq', '$ne', '$eqx', '$nex',
             '$lt', '$le', '$gt', '$ge'}

    def _named_bits(self):
        if not hasattr(self, '_named'):
            self._named = {}
            for name in self.names.ordered:
                if name.startswith('$'):
                    continue
                for bit in self.names.nets[name]['bits']:
                    if not isinstance(bit, str):
                        self._named.setdefault(bit, name)
        return self._named

    def _leaves(self, bits, budget):
        """Named RTL signals feeding `bits` through simple combinational cells."""
        named, leaves, opaque = self._named_bits(), set(), False
        stack, seen = [b for b in bits if not isinstance(b, str)], set()
        while stack:
            bit = stack.pop()
            if bit in seen:
                continue
            seen.add(bit)
            if bit in named:
                leaves.add(named[bit])
                continue
            driver = self.clock.drivers.get(bit)
            if not driver or driver['type'] not in self.TRACE or len(seen) > budget:
                opaque = True
                continue
            for pin, direction in driver['directions'].items():
                if direction == 'input':
                    stack.extend(b for b in driver['connections'].get(pin, []) if not isinstance(b, str))
        return leaves, opaque

    def reset_names(self):
        # Reset sources under the documented reset-deasserted assumption. Registers
        # whose SRST is an absorbed data select are excluded via reset_bits.
        if not hasattr(self, '_reset_names'):
            self._reset_names = self._leaves(sorted(self.reset_bits, key=str), 256)[0]
        return self._reset_names

    def gate_names(self, bits):
        """Unindexed gate terms (D3 v1): named signals, reset sources removed.

        Yosys-internal nets are never presented as gate names; an untraceable cone
        becomes a single `derived logic` term.
        """
        direct = self.names.text(bits)
        if not direct.startswith('$') and '$' not in direct:
            leaves, opaque = {direct}, False
        else:
            leaves, opaque = self._leaves(bits, 64)
        leaves -= self.reset_names()
        terms = sorted(leaves)
        if opaque:
            terms.append('derived logic')
        if not terms and not opaque:
            return ()
        return tuple(terms)

    def build(self, child_routes=None):
        m = self.module
        hold_muxes = {}
        for reg in m['registers']:
            if reg.get('enabled'):
                continue
            rc = m['cells'][reg['id']]['connections']
            for candidate in m['cells'].values():
                cc = candidate['connections']
                if candidate['type'] != '$mux' or cc.get('Y') != rc.get('D') or len(cc.get('S', [])) != 1:
                    continue
                if cc.get('A') == rc.get('Q'):
                    hold_muxes[reg['id']] = cc.get('B', []), cc['S'], 1
                elif cc.get('B') == rc.get('Q'):
                    hold_muxes[reg['id']] = cc.get('A', []), cc['S'], 0
        for port in m['ports']:
            direction = port['direction']
            if direction in {'input', 'inout'}:
                node = self.pin(('input', port['name']), port['bits'], 'output', kind='port')
                if any(b not in self.reset_bits for b in port['bits']):
                    self.inputs[port['name']] = node
            if direction in {'output', 'inout'}:
                self.outputs[port['name']] = self.pin(('output', port['name']), port['bits'], 'input', kind='port')
        registers = {r['id']: r for r in m['registers']}
        instances = {i['name']: i for i in m['instances']}
        for name, cell in m.get('cells', {}).items():
            kind, c, p = cell['type'], cell['connections'], cell['parameters']
            if kind.startswith('$mem'):
                continue
            if name in registers:
                r = registers[name]
                held = hold_muxes.get(name)
                data_bits = held[0] if held else c.get('D', [])
                enabled = r['enabled'] or held is not None
                enable_bits = held[1] if held else c.get('EN', [])
                active = held[2] if held else r['enable_active']
                d = self.pin((name, 'D'), data_bits, 'input', kind='register')
                q = self.pin((name, 'Q'), c.get('Q', []), 'output', kind='register')
                domain = self.clock.resolve(c.get('CLK', []), r['edge'])
                self.clock_provenance[name] = dict(clock=r['clock'], edge=r['edge'], resolved=domain)
                enables, excluded = (), None
                gates, terms = (), ()
                absorbed = self.absorbed_gates.get(name)
                if absorbed:
                    gates, excluded = self.term(absorbed['bits'], absorbed['value'])
                    terms = tuple((g, str(absorbed['value'])) for g in gates)
                if enabled:
                    if active is None:
                        self.cuts.append((d, q, dict(via='blackbox', element=name,
                                                    reason='register enable polarity unavailable')))
                        continue
                    enables, enable_excluded = self.term(enable_bits, active)
                    excluded = excluded or enable_excluded
                self.arc(d, q, weight=1, domain=domain, enables=enables, excluded=excluded,
                         gates=gates, terms=terms,
                         literal_terms=(self.literal(absorbed['bits'], absorbed['value']) if absorbed else ()) +
                                       (self.literal(enable_bits, active) if enabled else ()))
                if absorbed and gates:
                    select = self.pin((name, 'gate'), absorbed['bits'], 'input', kind='control')
                    self.arc(select, q, weight=1, domain=domain, enables=enables)
                # Enable-origin influence is control data; it is not conditioned
                # on its own value. Reset and clock pins have no data arc.
                if enabled and enables:
                    en = self.pin((name, 'EN'), enable_bits, 'input', kind='control')
                    self.arc(en, q, weight=1, domain=domain)
                continue
            directions = cell['directions']
            if c and not directions:
                raise ValueError(f'{name}: cell port directions unavailable; connectivity cannot be inferred')
            pins = {pin: self.pin((name, pin), bits, directions[pin], kind='instance' if name in instances else 'cell')
                    for pin, bits in c.items() if pin in directions and directions[pin] in {'input', 'output'}}
            ins = [pin for pin in pins if directions[pin] == 'input']
            outs = [pin for pin in pins if directions[pin] == 'output']
            if name in instances:
                instance = instances[name]
                if child_routes is not None and not instance['blackbox']:
                    for (a, b), routes in child_routes(instance, self.clock).items():
                        if a in pins and b in pins:
                            supported = [r for r in routes if not r.cuts]
                            if supported:
                                self.arc(pins[a], pins[b], routes=supported)
                            for route in routes:
                                if route.cuts:
                                    self.cuts.append((pins[a], pins[b], dict(
                                        via=route.cuts[0].via, element=name + '.' + route.cuts[0].element,
                                        reason=route.cuts[0].reason, route=route)))
                else:
                    via = 'split' if instance.get('reason') and 'split' in instance['reason'].lower() else 'blackbox'
                    for a in ins:
                        for b in outs:
                            self.cuts.append((pins[a], pins[b], dict(via=via, element=name,
                                reason=instance.get('reason') or 'blackbox implementation unavailable')))
                continue
            # Only known combinational Yosys cells get traversable operator arcs.
            # Unknown/vendor/sequential cells remain explicit cuts.
            comb = kind in COMBINATIONAL
            for a in ins:
                for b in outs:
                    if not comb:
                        self.cuts.append((pins[a], pins[b], dict(via='blackbox', element=name,
                            reason='unsupported cell ' + kind)))
                        continue
                    gates, excluded = (), None
                    terms = ()
                    if kind == '$mux' and a in {'A', 'B'}:
                        gates, excluded = self.term(c.get('S', []), int(a == 'B'))
                        terms = tuple((g, str(int(a == 'B'))) for g in gates)
                    elif kind == '$pmux' and a in {'A', 'B'}:
                        # A requires all select bits low; B can be any selected
                        # slice. Retain unindexed gates without literal inference.
                        if a == 'A':
                            gates, excluded = self.term(c.get('S', []), 0)
                        elif c.get('S') and all(x == '0' for x in c['S']):
                            gates, excluded = self.term(c['S'], 1)
                        else:
                            gates = self.gate_names(c.get('S', []))
                    self.arc(pins[a], pins[b], gates=gates, excluded=excluded, terms=terms,
                             literal_terms=self.literal(c.get('S', []), int(a == 'B'))
                             if kind == '$mux' and a in {'A', 'B'} else ())
        self.add_memories()
        wiring = defaultdict(set)
        for bit in sorted(self.sources):
            for source in self.sources[bit]:
                for sink in self.sinks[bit]:
                    wiring[source, sink].add(bit)
        for (source, sink), bits in sorted(wiring.items()):
            ordered = sorted(bits)
            self.arc(source, sink)
            self.graph[source][sink].update(bits=ordered, net=self.names.text(ordered),
                                           width=len(bits), signed=self.net_signed(ordered))
        return self

    def net_signed(self, bits):
        matches = [n.get('signed') for n in self.module.get('nets', {}).values() if n['bits'] == bits]
        return matches[0] if matches else None

    def add_memories(self):
        for mem in self.module.get('memories', []):
            writes, reads = [], []
            for port in mem['ports']:
                node = (port['id'], 'data')
                if port['kind'] == 'write':
                    self.pin(node, port['address_bits'] + port['data_bits'] + port['enable_bits'], 'input', kind='memory_write')
                    writes.append(node)
                else:
                    addr = self.pin((port['id'], 'addr'), port['address_bits'], 'input', kind='memory_read')
                    self.pin(node, port['data_bits'], 'output', kind='memory_read')
                    reads.append(node)
                    if port['async'] is None:
                        self.cuts.append((addr, node, dict(via='blackbox', element=mem['id'], reason='memory read clock mode unavailable')))
                        continue
                    sync = not port['async']
                    domain = self.clock.resolve(port['clock_bits'], port['edge']) if sync else None
                    if sync:
                        self.clock_provenance[port['id']] = dict(
                            clock=self.names.text(port['clock_bits']), edge=port['edge'], resolved=domain)
                    enables, excluded = self.term(port['enable_bits'], 1) if sync and port['enable_bits'] else ((), None)
                    self.arc(addr, node, weight=int(sync), domain=domain, enables=enables, excluded=excluded,
                             literal_terms=self.literal(port['enable_bits'], 1) if sync else ())
                    if sync and enables:
                        en = self.pin((port['id'], 'en'), port['enable_bits'], 'input', kind='control')
                        self.arc(en, node, weight=1, domain=domain)
            for write in writes:
                for read in reads:
                    self.cuts.append((write, read, dict(via='memory', element=mem['id'], reason='write-to-read not modeled')))


COMBINATIONAL = {
    '$not', '$pos', '$neg', '$and', '$or', '$xor', '$xnor', '$reduce_and',
    '$reduce_or', '$reduce_xor', '$reduce_xnor', '$reduce_bool', '$logic_not',
    '$logic_and', '$logic_or', '$shl', '$shr', '$sshl', '$sshr', '$shift',
    '$shiftx', '$lt', '$le', '$eq', '$ne', '$eqx', '$nex', '$ge', '$gt',
    '$add', '$sub', '$mul', '$div', '$mod', '$divfloor', '$modfloor', '$pow',
    '$mux', '$pmux', '$bmux', '$demux', '$concat', '$slice', '$buf',
    '$_BUF_', '$_NOT_', 'BUFG', 'BUFGCE', 'IBUF', 'OBUF',
}


def build_graph(module):
    """Return the supported local graph; unsupported relations live in cuts."""
    return ModuleGraph(module).build()


def absorbed_mux_gates(module):
    """Recover data mux annotations folded into SRST by opt_dff.

    Opposite synchronous polarities on one control have no common deasserted
    value. Recover only when *every* affected register has a retained mux
    witnessing exactly its D/constant selection, including polarity and width.
    Do not guess from signal names or reinterpret ordinary reset inventories.
    Single-polarity resets and asynchronous resets keep their exclusion policy.
    """
    groups = defaultdict(list)
    asynchronous = set()
    for reg in module['registers']:
        connections = module['cells'][reg['id']]['connections']
        asynchronous.update(connections.get('ARST', []))
        if reg['reset_kind'] == 'sync':
            groups[tuple(connections.get('SRST', []))].append(reg)
    recovered = {}
    for bits, registers in groups.items():
        if len(bits) != 1 or bits[0] in asynchronous or {r['reset_active'] for r in registers} != {0, 1}:
            continue
        candidates = {}
        for reg in registers:
            cell = module['cells'][reg['id']]
            data = cell['connections'].get('D', [])
            value = cell['parameters'].get('SRST_VALUE')
            if value is None or (isinstance(value, str) and set(value) - {'0', '1'}):
                continue
            reset = [str((integer(value) >> i) & 1) for i in range(len(data))]
            selected = 1 - reg['reset_active']
            for name, mux in module['cells'].items():
                c = mux['connections']
                if mux['type'] != '$mux' or tuple(c.get('S', [])) != bits:
                    continue
                data_pin, constant_pin = ('B', 'A') if selected else ('A', 'B')
                if data and c.get(data_pin, [])[:len(data)] == data and c.get(constant_pin, [])[:len(data)] == reset:
                    candidates[reg['id']] = dict(bits=list(bits), value=selected, witness=name)
                    break
        if len(candidates) == len(registers):
            recovered.update(candidates)
    return recovered
