"""Cone partitioning (PLAN 8.2) of a module's P5a word-level graph.

Presentation only: blocks group elements that already exist in the P5a graph.
Every drawn edge is a real wiring edge (actual net bits); nothing here creates
timing or connectivity facts. Unsupported relations (blackbox/split instances,
memory storage) stay opaque elements whose cut is reported, never traversed for
timing.

Terminology:
- element: a port, cell, register, child instance or memory (pins collapsed).
- unit: an element, or a register-containing recurrent SCC collapsed to one node
  (taken from the P5a SCC classification, never recomputed differently).
- control: units whose outputs only reach mux selects / register enables.
- side inputs: bus/config registers (enabled registers fed only by module
  inputs) and logic derived only from them. Cones stop at side inputs, control
  and module ports (PLAN 8.2).
"""
from collections import defaultdict, deque
from dataclasses import dataclass, field
import re

import networkx as nx

from .regs import integer

MUXES = {'$mux', '$pmux', '$bmux'}
ARITH = {'$add', '$sub', '$neg', '$pos'}
COMPARE = {'$lt', '$le', '$gt', '$ge', '$eq', '$ne', '$eqx', '$nex'}
MIN_BRANCH = 2  # a merge must separate at least two branches of >= 2 units
OP_WORDS = [
    ({'$mul'}, 'multiply'), ({'$add', '$sub', '$neg'}, 'add/sub'), (MUXES, 'select'),
    (COMPARE | {'$reduce_or', '$reduce_and', '$reduce_bool'}, 'compare'),
    ({'$shl', '$shr', '$sshl', '$sshr', '$shift', '$shiftx'}, 'shift'),
    ({'$and', '$or', '$xor', '$xnor', '$not', '$logic_and', '$logic_or', '$logic_not'}, 'logic'),
    ({'$div', '$mod', '$divfloor', '$modfloor'}, 'divide'),
]


@dataclass
class Element:
    id: str
    kind: str  # input | output | register | cell | instance | memory
    type: str
    name: str
    width: int | None = None
    src: dict | None = None
    module: str | None = None  # instance target (module key)
    base: str | None = None  # instance target base name (display)
    reason: str | None = None  # blackbox/split/memory cut reason
    depth: int | None = None  # memory
    enabled: bool = False


@dataclass
class Block:
    name: str
    label: str
    kind: str  # trunk | branch | merge | stage | recurrence | instance | blackbox | memory | config
    confidence: str  # inferred | confirmed
    elements: list = field(default_factory=list)  # ordered element ids (data + control)
    control: list = field(default_factory=list)  # attached control element ids
    recurrences: list = field(default_factory=list)  # [[element ids]] collapsed SCCs
    side_inputs: list = field(default_factory=list)  # side-input display names
    operators: str = ''
    saturation: bool = False
    override: bool = False
    dead_end: bool = False  # retained scoped cone with no path to a module output


@dataclass
class BlockModel:
    module: str
    elements: dict
    blocks: list
    edges: dict  # (src element, dst element) -> [net dicts]
    owner: dict  # element id -> block name
    omitted: list  # dead elements outside retained scoped cones (not drawn)
    undriven: list  # named nets feeding cells without any driver
    unattached_ports: list  # ports without data-graph edges (clock/reset/unused)
    notes: list
    override_warnings: list
    matched_overrides: set = field(default_factory=set)


def clean_name(text):
    """A readable base name, or None for Yosys-internal names."""
    if not text:
        return None
    text = text.lstrip('\\')
    match = re.fullmatch(r'\$([A-Za-z_][\w.]*)\$\d+', text)
    if match:
        text = match.group(1)
    if '$' in text or text.startswith('{'):
        return None
    text = re.sub(r'\[[^\]]*\]', '', text).split('.')[-1]
    return text or None


def control_pin(node, cells):
    name, pin = node
    if pin in {'EN', 'gate', 'en'} and name not in ('input', 'output'):
        return pin != 'en' or ':' in str(name)
    return pin == 'S' and cells.get(name, {}).get('type') in MUXES | {'$demux'}


class Builder:
    def __init__(self, module, graph, sccs, overrides=None, base_names=None):
        self.module = module
        self.model = graph
        self.cells = module.get('cells', {})
        self.registers = {r['id']: r for r in module.get('registers', [])}
        self.instances = {i['name']: i for i in module.get('instances', [])}
        self.memport = {p['id']: m['id'] for m in module.get('memories', []) for p in m['ports']}
        self.memories = {m['id']: m for m in module.get('memories', [])}
        self.sccs = [s for s in sccs if s.get('recurrent')]
        self.overrides = overrides or {}
        self.base_names = base_names or {}

    def element_of(self, node):
        a, b = node
        if a == 'input':
            return 'i:' + b
        if a == 'output':
            return 'o:' + b
        if a in self.memport:
            return 'm:' + self.memport[a]
        return 'c:' + a

    def describe(self, eid):
        kind, name = eid[:1], eid[2:]
        ports = {p['name']: p for p in self.module.get('ports', [])}
        if kind in 'io':
            port = ports.get(name, {})
            return Element(eid, 'input' if kind == 'i' else 'output', 'port', name,
                           port.get('width'), port.get('src'))
        if kind == 'm':
            memory = self.memories[name]
            return Element(eid, 'memory', 'memory', name, memory.get('width'), memory.get('src'),
                           depth=memory.get('depth'), reason='write→read: not modeled')
        cell = self.cells.get(name, {})
        if name in self.instances:
            instance = self.instances[name]
            opaque = instance.get('blackbox')
            return Element(eid, 'instance', instance['module'], name, None, instance.get('src'),
                           module=instance['module'], base=self.base_names.get(instance['module'], instance['module']),
                           reason=(instance.get('reason') or 'blackbox implementation unavailable') if opaque else None)
        if name in self.registers:
            reg = self.registers[name]
            arc = self.model.graph.get_edge_data((name, 'D'), (name, 'Q')) or {}
            return Element(eid, 'register', cell.get('type', 'register'), reg['q'], reg.get('width'),
                           reg.get('src'), enabled=bool(reg.get('enabled') or arc.get('enables')
                                                        or self.model.graph.has_node((name, 'EN'))))
        outputs = [b for p, d in cell.get('directions', {}).items() if d == 'output'
                   for b in cell['connections'].get(p, [])]
        net = self.model.names.text(outputs) if outputs else None
        from .graph import COMBINATIONAL
        reason = None if cell.get('type') in COMBINATIONAL else 'unsupported cell ' + str(cell.get('type'))
        return Element(eid, 'cell', cell.get('type', '?'), net or name, len(outputs) or None,
                       cell.get('src'), reason=reason)

    def build(self):
        g = self.model.graph
        edges = defaultdict(list)
        elements = {}
        for node in g.nodes:
            eid = self.element_of(node)
            if eid not in elements:
                elements[eid] = self.describe(eid)
        for port in self.module.get('ports', []):
            for prefix, direction in (('i:', {'input', 'inout'}), ('o:', {'output', 'inout'})):
                if port['direction'] in direction and prefix + port['name'] not in elements:
                    elements[prefix + port['name']] = self.describe(prefix + port['name'])
        declared = {}
        for port in self.module.get('ports', []):
            bits = port.get('bits', [])
            if bits and not any(isinstance(b, str) for b in bits) and port.get('signed') is not None:
                declared.setdefault(frozenset(bits), port['signed'])
        for name, net in sorted(self.module.get('nets', {}).items(), key=lambda kv: (kv[0].startswith('$'), kv[0])):
            bits = net.get('bits', [])
            if bits and not any(isinstance(b, str) for b in bits) and net.get('signed') is not None:
                declared.setdefault(frozenset(bits), net.get('signed'))
        clocks = set(self.model.clock.used_ports)
        for u, v, data in g.edges(data=True):
            if 'bits' not in data:
                continue  # internal arcs; wiring edges carry actual net bits
            a, b = self.element_of(u), self.element_of(v)
            clock = u[0] == 'input' and u[1] in clocks and v[0] in self.instances
            edges[a, b].append(dict(net=data.get('net'), width=data.get('width'),
                                    bits=list(data['bits']), source=list(u), target=list(v),
                                    signed=self.signedness(u, v, data, declared),
                                    control=control_pin(v, self.cells) or clock, clock=clock))
        for key in edges:
            edges[key].sort(key=lambda e: (e['control'], str(e['net'])))
        return elements, dict(edges)

    def signedness(self, u, v, data, declared):
        """Declared net signedness for an exact net; otherwise how the consuming
        arithmetic operand is interpreted; else unknown."""
        exact = declared.get(frozenset(data['bits']))
        if exact is not None:
            return exact
        cell = self.cells.get(v[0], {})
        params = cell.get('parameters', {})
        key = v[1] + '_SIGNED'
        if key in params and v[0] not in self.instances:
            try:
                return bool(integer(params[key]))
            except (TypeError, ValueError):
                return None
        # Output interpretation is not generally the A operand's signedness
        # (comparisons, for example, produce an unsigned one-bit result).
        return None


def _order(graph):
    """Deterministic topological order; cycles broken by condensation."""
    condensed = nx.condensation(graph)
    members = {n: sorted(condensed.nodes[n]['members']) for n in condensed}
    order = []
    for n in nx.lexicographical_topological_sort(condensed, key=lambda n: members[n][0]):
        order.extend(members[n])
    return {node: i for i, node in enumerate(order)}


def popcount(x):
    return bin(x).count('1')


class Partitioner:
    def __init__(self, dag, order, types):
        self.dag = dag
        self.order = order
        self.types = types
        nodes = sorted(dag.nodes, key=order.get)
        self.index = {n: i for i, n in enumerate(nodes)}
        self.nodes = nodes
        self.anc = {}
        for n in nx.topological_sort(dag):
            mask = 0
            for p in dag.predecessors(n):
                mask |= self.anc[p] | (1 << self.index[p])
            self.anc[n] = mask

    def mask(self, nodes):
        m = 0
        for n in nodes:
            m |= 1 << self.index[n]
        return m

    def unmask(self, m):
        out = []
        while m:
            low = m & -m
            out.append(self.nodes[low.bit_length() - 1])
            m ^= low
        return out

    def clusters(self, nodes):
        candidates = [n for n in nodes if self.types.get(n) and
                      len([p for p in self.dag.predecessors(n) if p in nodes]) >= 2]
        seen, result = set(), []
        for n in sorted(candidates, key=self.order.get):
            if n in seen:
                continue
            cluster = {n}
            if self.types[n] in ARITH:
                stack = [n]
                while stack:
                    x = stack.pop()
                    for y in list(self.dag.predecessors(x)) + list(self.dag.successors(x)):
                        if y in nodes and y not in cluster and self.types.get(y) in ARITH:
                            cluster.add(y)
                            stack.append(y)
            seen |= cluster
            result.append(cluster)
        return result

    def partition(self, nodes, role='stage'):
        nodes = set(nodes)
        if len(nodes) <= 1:
            return [(role, nodes)] if nodes else []
        components = list(nx.weakly_connected_components(self.dag.subgraph(nodes)))
        if len(components) > 1:
            return [g for c in sorted(components, key=lambda c: min(map(self.order.get, c)))
                    for g in self.partition(c, role)]
        within = self.mask(nodes)
        best = None
        for cluster in self.clusters(nodes):
            preds = sorted({p for k in cluster for p in self.dag.predecessors(k)
                            if p in nodes and p not in cluster}, key=self.order.get)
            if len(preds) < 2:
                continue
            cones = [(self.anc[p] | (1 << self.index[p])) & within for p in preds]
            once = twice = 0
            shared = cones[0]
            for cone in cones:
                shared &= cone
                twice |= once & cone
                once |= cone
            branches = [c & ~twice for c in cones]
            branches = [b for b in branches if b]
            sizes = sorted((popcount(b) for b in branches), reverse=True)
            if len(sizes) < 2 or sizes[1] < MIN_BRANCH:
                continue
            key = (sizes[1], sum(sizes), -min(map(self.order.get, cluster)))
            if best is None or key > best[0]:
                best = key, cluster, shared, branches
        if best is None:
            return [(role, nodes)]
        _, cluster, shared, branches = best
        merge = set(cluster)
        grown = True
        while grown:
            grown = False
            for x in sorted({s for m in merge for s in self.dag.successors(m)} - merge, key=self.order.get):
                if x in nodes and self.types.get(x) in ARITH and all(
                        p in merge for p in self.dag.predecessors(x) if p in nodes):
                    merge.add(x)
                    grown = True
        trunk = set(self.unmask(shared)) - merge
        groups = self.partition(trunk, 'trunk')
        taken = trunk | merge
        for b in sorted(branches, key=lambda b: min(self.order[n] for n in self.unmask(b))):
            members = set(self.unmask(b)) - taken
            taken |= members
            groups += self.partition(members, 'branch')
        groups.append(('merge', merge))
        groups += self.partition(nodes - taken, 'stage')
        return groups


def build_blocks(module_key, module, graph, sccs, overrides=None, base_names=None):
    builder = Builder(module, graph, sccs, overrides, base_names)
    elements, edges = builder.build()
    eg = nx.DiGraph()
    eg.add_nodes_from(elements)
    for (a, b), nets in edges.items():
        if a != b:
            eg.add_edge(a, b, control=all(n['control'] for n in nets))
    # Units: P5a recurrent SCCs collapse to one unit (union-find over elements).
    parent = {e: e for e in elements}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for scc in builder.sccs:
        members = sorted({builder.element_of(tuple(n)) for n in scc['nodes']} & elements.keys())
        for m in members[1:]:
            parent[find(m)] = find(members[0])
    unit_members = defaultdict(list)
    for e in sorted(elements):
        unit_members[find(e)].append(e)
    recurrent_elements = {builder.element_of(tuple(n)) for s in builder.sccs for n in s['nodes']}
    recurrent_units = {find(e) for e in recurrent_elements if e in elements}
    unit = {e: find(e) for e in elements}
    ports = {e for e in elements if elements[e].kind in {'input', 'output'}}
    # Observable: elements with a path to an output port. Source-named scoped
    # declarations are also inspection roots: an enabled generate branch may
    # be disconnected by a real RTL bug and must remain visible as such.
    outputs = [e for e in elements if elements[e].kind == 'output']
    observable = set(outputs)
    for o in outputs:
        observable |= nx.ancestors(eg, o)
    scoped_bits = {bit for name, net in module.get('nets', {}).items()
                   if '.' in name and not name.lstrip('\\').startswith('$')
                   for bit in net['bits'] if not isinstance(bit, str)}
    seeds = {builder.element_of(node) for bit in scoped_bits for node in graph.sources.get(bit, [])}
    seeds -= observable | ports
    retained = set(seeds)
    for seed in sorted(seeds):
        retained |= nx.ancestors(eg, seed)
    live = observable | retained | ports
    dead = live - observable - ports
    omitted = sorted(e for e in elements if e not in live)
    # Control (element level): greatest fixpoint; every live outgoing edge is a
    # select/enable pin or feeds another control element.
    ctl = {e for e in observable if e not in ports}
    pending = deque(sorted(ctl))
    while pending:
        e = pending.popleft()
        if e in ctl and any(not d['control'] and f not in ctl
                            for _, f, d in eg.out_edges(e, data=True) if f in live):
            ctl.discard(e)
            pending.extend(p for p in sorted(eg.predecessors(e)) if p in ctl)
    ug = nx.DiGraph()
    for e in sorted(live):
        ug.add_node(unit[e])
    for a, b, data in eg.edges(data=True):
        if a not in live or b not in live:
            continue
        ua, ub = unit[a], unit[b]
        if ua == ub:
            continue
        flag = data['control'] or b in ctl
        if ug.has_edge(ua, ub):
            ug[ua][ub]['control'] = ug[ua][ub]['control'] and flag
        else:
            ug.add_edge(ua, ub, control=flag)
    order = _order(ug)
    port_units = {unit[p] for p in ports}
    control = {u for u in ug if u not in port_units and all(m in ctl for m in unit_members[u])}
    data_units = set(ug) - control - port_units

    def single(u):
        return elements[unit_members[u][0]] if len(unit_members[u]) == 1 else None

    # Side inputs: enabled registers whose data cone (through combinational
    # cells, stopping at registers) holds only module inputs (bus registers).
    config = set()
    for u in sorted(data_units, key=order.get):
        element = single(u)
        if not element or element.kind != 'register' or not element.enabled or u in recurrent_units:
            continue
        stack, seen, ok = [u], {u}, True
        while stack and ok:
            x = stack.pop()
            for p, _, d in ug.in_edges(x, data=True):
                if d['control'] or p in seen:
                    continue
                seen.add(p)
                pe = single(p)
                if p in port_units:
                    continue
                if pe is None or pe.kind != 'cell' or p in recurrent_units:
                    ok = False
                    break
                stack.append(p)
        if ok:
            config.add(u)
    # Logic derived only from side inputs, and bus logic feeding only side
    # inputs, belongs to them as well.
    changed = True
    while changed:
        changed = False
        for u in sorted(data_units - config, key=order.get):
            element = single(u)
            if not element or element.kind != 'cell':
                continue
            preds, succs = list(ug.predecessors(u)), list(ug.successors(u))
            derived = preds and all(p in config or p in control for p in preds) and \
                any(p in config for p in preds)
            feeding = succs and all(v in config or v in control for v in succs) and \
                any(v in config for v in succs)
            if derived or feeding:
                config.add(u)
                changed = True
    core = data_units - config
    # Partition the data units on their (condensed) data-edge DAG.
    dg = nx.DiGraph()
    dg.add_nodes_from(core)
    for a, b, d in ug.edges(data=True):
        if a in core and b in core and not d['control']:
            dg.add_edge(a, b)
    condensed = nx.condensation(dg)
    super_of = condensed.graph['mapping']
    super_members = {n: sorted(condensed.nodes[n]['members'], key=order.get) for n in condensed}
    super_order = {n: order[super_members[n][0]] for n in condensed}
    types = {}
    for n in condensed:
        ms = super_members[n]
        element = single(ms[0]) if len(ms) == 1 else None
        if element and element.kind == 'cell' and not element.reason:
            types[n] = element.type
    dead_units = {u for u in core if all(e in dead for e in unit_members[u])}
    dead_supers = {s for s, units in super_members.items() if all(u in dead_units for u in units)}
    groups = Partitioner(condensed, super_order, types).partition(set(condensed) - dead_supers)
    # Do not fold a disconnected parameter-enabled cone into the shared trunk
    # or pretend it merges with the output path. Its real incoming edges remain.
    groups += [('branch', set(component)) for component in sorted(
        nx.weakly_connected_components(condensed.subgraph(dead_supers)),
        key=lambda c: min(super_order[n] for n in c))]
    # Expand to elements; opaque/hierarchical elements become their own blocks.
    raw = []
    for role, supers in groups:
        units = sorted((u for s in supers for u in super_members[s]), key=order.get)
        rest = []
        for u in units:
            element = single(u)
            if element and element.kind in {'instance', 'memory'}:
                if element.kind == 'memory':
                    kind = 'memory'
                else:
                    kind = 'blackbox' if element.reason else 'instance'
                raw.append([kind, [u]])
            else:
                rest.append(u)
        if rest:
            raw.append([role, rest])
    if config:
        raw.append(['config', sorted(config, key=order.get)])
    owner_unit = {}
    for i, (_, units) in enumerate(raw):
        for u in units:
            owner_unit[u] = i
    # Attach control units to the nearest non-control unit they control.
    for c in sorted(control, key=order.get):
        queue, seen, found = deque([c]), {c}, None
        while queue and found is None:
            x = queue.popleft()
            for y in sorted(ug.successors(x), key=order.get):
                if y in seen:
                    continue
                seen.add(y)
                if y in owner_unit:
                    found = owner_unit[y]
                    break
                queue.append(y)
        if found is None:
            raw.append(['stage', [c]])
            found = len(raw) - 1
        owner_unit[c] = found
    members = defaultdict(list)
    controls = defaultdict(list)
    recurrences = defaultdict(list)
    for u, i in owner_unit.items():
        members[i].extend(unit_members[u])
        if u in control:
            controls[i].extend(unit_members[u])
        if u in recurrent_units:
            recurrences[i].append(sorted(unit_members[u]))
    # Element order for deterministic output.
    elem_order = {}
    for u, i in sorted(order.items(), key=lambda kv: kv[1]):
        for e in unit_members.get(u, []):
            elem_order.setdefault(e, len(elem_order))
    blocks = []
    for i, (role, _) in enumerate(raw):
        ids = sorted(members[i], key=elem_order.get)
        confidence = 'confirmed' if role in {'instance', 'blackbox', 'memory'} else 'inferred'
        blocks.append(Block('', '', role, confidence, ids, sorted(controls[i], key=elem_order.get),
                            sorted(recurrences[i])))
    blocks = [b for b in blocks if b.elements]
    owner = {e: b for b in blocks for e in b.elements}
    override_warnings = apply_overrides(module_key, blocks, elements, owner, overrides or {},
                                        module.get('base_name'))
    blocks = [b for b in blocks if b.elements]
    owner = {e: b for b in blocks for e in b.elements}
    # Block order: topological over block edges (condensed), by first element.
    bg = nx.DiGraph()
    bg.add_nodes_from(range(len(blocks)))
    index = {id(b): i for i, b in enumerate(blocks)}
    for (a, b), nets in edges.items():
        if a in owner and b in owner and owner[a] is not owner[b]:
            bg.add_edge(index[id(owner[a])], index[id(owner[b])])
    first = {i: min(elem_order.get(e, 1 << 30) for e in b.elements) for i, b in enumerate(blocks)}
    config_last = {i: (b.kind == 'config', first[i]) for i, b in enumerate(blocks)}
    cond = nx.condensation(bg)
    ordered = []
    for n in nx.lexicographical_topological_sort(
            cond, key=lambda n: min(config_last[m] for m in cond.nodes[n]['members'])):
        ordered.extend(sorted(cond.nodes[n]['members'], key=config_last.get))
    blocks = [blocks[i] for i in ordered]
    name_blocks(blocks, elements, edges, owner)
    owner_names = {e: b.name for b in blocks for e in b.elements}
    config_elements = {e for b in blocks if b.kind == 'config' for e in b.elements}
    side = defaultdict(set)
    for (x, y) in edges:
        if x in config_elements and y in owner_names and y not in config_elements:
            side[owner_names[y]].add(clean_name(elements[x].name) or elements[x].name)
    for b in blocks:
        b.side_inputs = sorted(side[b.name])
        b.dead_end = b.kind != 'config' and any(e in dead for e in b.elements) and all(
            e not in observable for e in b.elements if e not in b.control)
    matched = set()
    for key in sorted(overrides or {}):
        spec = overrides[key]
        target_module, _, block_name = key.rpartition('/')
        if target_module and target_module not in {module_key, module.get('base_name')}:
            continue
        for b in blocks:
            if b.name == block_name:
                matched.add(key)
                if 'label' in spec:
                    b.label, b.confidence = spec['label'], 'confirmed'
    drawn = set(owner_names) | ports
    undriven = undriven_nets(module, graph)
    attached = {e for (a, b) in edges for e in (a, b)}
    unattached = sorted(elements[p].name for p in ports if p not in attached)
    return BlockModel(module_key, elements, blocks,
                      {k: v for k, v in edges.items() if k[0] in drawn and k[1] in drawn and k[0] != k[1]},
                      owner_names, omitted, undriven, sorted(set(unattached)), [], override_warnings,
                      matched)


def undriven_positions(module, graph=None):
    """Read driverless/undefined positions, using P2 integer/string bit encoding.

    x/z literals have no wire identity. Named constant positions require
    declaration-level source-read evidence; constant values never establish
    reads or consumer identities. 0/1 are never missing drivers.
    Positions are LSB-first offsets in the IR bit vector, not declared indices.
    """
    reads = {bit for cell in module.get('cells', {}).values()
             for pin, direction in cell.get('directions', {}).items() if direction == 'input'
             for bit in cell.get('connections', {}).get(pin, [])}
    reads |= {bit for port in module.get('ports', []) if port['direction'] in {'output', 'inout'}
              for bit in port.get('bits', [])}
    if graph is not None:
        missing = set(graph.sinks) - set(graph.sources)
    else:
        driven = {bit for cell in module.get('cells', {}).values()
                  for pin, direction in cell.get('directions', {}).items() if direction == 'output'
                  for bit in cell.get('connections', {}).get(pin, [])}
        driven |= {bit for port in module.get('ports', []) if port['direction'] in {'input', 'inout'}
                   for bit in port.get('bits', [])}
        missing = {bit for bit in reads - driven if not isinstance(bit, str)}
    result = {}
    for name, net in sorted(module.get('nets', {}).items()):
        if name.lstrip('\\').startswith('$'):
            continue
        positions = [i for i, bit in enumerate(net['bits'])
                     if (bit in {'x', 'z'} and net.get('source_read') is True
                         if isinstance(bit, str) else bit in missing)]
        if positions:
            result[name] = positions
    return result


def undriven_nets(module, graph):
    """Read named nets with driverless bits or source-proven undefined bits."""
    return sorted(undriven_positions(module, graph))


def apply_overrides(module_key, blocks, elements, owner, overrides, base_name=None):
    """YAML `blocks:` overrides. Keys: `<block>` or `<module>/<block>`."""
    warnings = []
    lookup = {}
    for eid, element in elements.items():
        for alias in {eid[2:], element.name, clean_name(element.name)}:
            if alias:
                lookup.setdefault(alias, []).append(eid)
    for key in sorted(overrides):
        spec = overrides[key]
        target_module, _, block_name = key.rpartition('/')
        if target_module and target_module not in {module_key, base_name}:
            continue
        cells = spec.get('cells')
        if not cells:
            continue  # label-only overrides apply after naming
        moved = []
        for cell in cells:
            ids = [e for e in lookup.get(cell, []) if e in owner and elements[e].kind not in {'input', 'output'}]
            if not ids:
                warnings.append(f'blocks override {key}: {cell} not found in {module_key}')
                continue
            moved.extend(ids)
        if not moved:
            continue
        # A collapsed recurrence moves as a whole; it is one node, never split.
        recurrences = []
        for b in blocks:
            for r in list(b.recurrences):
                if set(r) & set(moved):
                    b.recurrences.remove(r)
                    recurrences.append(r)
                    moved.extend(r)
        moved = sorted(set(moved))
        controls = []
        for e in moved:
            if e in owner:
                owner[e].elements.remove(e)
                if e in owner[e].control:
                    owner[e].control.remove(e)
                    controls.append(e)
        block = Block(block_name, spec.get('label', block_name), 'stage', 'confirmed',
                      moved, controls, recurrences, override=True)
        blocks.append(block)
        for e in block.elements:
            owner[e] = block
    return warnings


def name_blocks(blocks, elements, edges, owner):
    outgoing, incoming = defaultdict(list), defaultdict(list)
    for (a, b), nets in edges.items():
        outgoing[a].append(nets)
        incoming[b].append((a, nets))
    used = set()
    side = {e for b in blocks if b.kind == 'config' for e in b.elements}
    for block in blocks:
        names = []
        for e in block.elements:
            if e in block.control:
                continue
            element = elements[e]
            candidates = [element.name if element.kind in {'register', 'instance', 'memory'} else None]
            candidates += [n['net'] for nets in outgoing[e] for n in nets]
            for c in candidates:
                c = clean_name(c)
                if c and c not in names:
                    names.append(c)
        types = [elements[e].type for e in block.elements if elements[e].kind == 'cell']
        words = []
        for kinds, word in OP_WORDS:
            count = sum(t in kinds for t in types)
            if count:
                words.append((count, word))
        regs = sum(elements[e].kind == 'register' for e in block.elements)
        ops = ', '.join(w for _, w in sorted(words, key=lambda x: (-x[0], x[1]))[:3])
        if regs:
            ops = (ops + ', ' if ops else '') + (f'{regs} reg' if regs == 1 else f'{regs} regs')
        block.operators = ops
        block.saturation = block.kind in {'stage', 'merge'} and detect_saturation(block, elements, incoming, side)
        single = elements[block.elements[0]] if len(block.elements) == 1 else None
        if block.override:
            base, label = block.name, block.label
        elif block.kind in {'instance', 'blackbox', 'memory'}:
            base = elements[block.elements[0]].name
            label = base + (f': {elements[block.elements[0]].base}' if block.kind != 'memory' else '')
        elif block.kind == 'config':
            base, label = 'config', 'side inputs: bus/config registers'
        else:
            prefix = majority(names)
            base = prefix or (ops.split(',')[0].replace('/', '_') if ops else 'logic')
            role = 'saturation' if block.saturation else block.kind
            label = f'{prefix or ops or "logic"} {role}'
            if single and single.kind == 'register' and block.kind == 'stage':
                label = f'{single.name} register'
        slug = re.sub(r'[^A-Za-z0-9_]+', '_', base.replace('_*', '')).strip('_') or 'block'
        if block.kind not in {'instance', 'blackbox', 'memory', 'config'} and not block.override:
            slug += '_' + ('saturation' if block.saturation else block.kind)
        name, n = slug, 2
        while name in used:
            name, n = f'{slug}_{n}', n + 1
        used.add(name)
        block.name = name
        block.label = label


def majority(names):
    """Majority net-name prefix (PLAN 8.2), e.g. kp_reg, kp_mult -> kp_*."""
    if not names:
        return None
    tokens = defaultdict(list)
    for n in names:
        tokens[n.split('_')[0] if '_' in n else n].append(n)
    ranked = sorted(tokens.items(), key=lambda kv: (-len(kv[1]), names.index(kv[1][0])))
    token, members = ranked[0]
    if len(members) * 2 <= len(names) and len(names) > 1:
        return ' / '.join(names[:2])
    if len(set(members)) == 1:
        return members[0]
    return token + '_*'


def detect_saturation(block, elements, incoming, side):
    """Compare-select clamp: comparison logic on datapath values (not only on
    ports/side inputs, unlike an address decode) plus a mux whose alternative is
    a constant or a side input. Inferred label only."""
    members = set(block.elements)
    kinds = COMPARE | {'$reduce_or', '$reduce_and'}
    if not any(elements[e].type in kinds and any(
            a not in side and elements[a].kind not in {'input', 'output'} for a, _ in incoming[e])
            for e in members):
        return False
    for e in members:
        if elements[e].type not in MUXES:
            continue
        data_preds = [a for a, nets in incoming[e] if not all(n['control'] for n in nets)]
        if len(data_preds) < 2 or any(p in side for p in data_preds):
            return True
    return False
