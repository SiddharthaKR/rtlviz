"""P5b page sections: block diagram, blocks with sub-diagrams, and path table.

Facts come only from the serialized IR through the P5a analysis (`Analyzer`)
and its word-level graph. Rendering is deterministic: no timestamps, sorted
iteration, stable IDs. Deferred v2 features are labeled unavailable.
"""
from collections import defaultdict
from pathlib import Path

from .blocks import build_blocks, clean_name, undriven_positions
from . import mermaid

CONDITION_LABEL = 'condition timing not analyzed'
DEFAULT_ANALYSIS_TIMEOUT = 30.0


def esc(value):
    from .render import escape
    return escape(value)


def timing_label(pair, diagram=False):
    """Section 8.3 labels: `1 clk`, `{1,2}`, `>=2 (en: v)`, `⟲ >=1`, `fsm`, reasons."""
    kind = pair['kind']
    modeled = pair.get('modeled_delays') or []
    if kind == 'exact':
        text = f'{modeled[0]} clk' if modeled else 'exact'
    elif kind == 'multi':
        text = '{' + ','.join(map(str, modeled)) + '}'
    elif kind == 'conditional':
        low = min(modeled) if modeled else pair.get('first_influence')
        text = f'≥{low} (en: {", ".join(pair.get("enables", []))})'
    elif kind == 'recurrent':
        text = f'⟲ ≥{pair.get("first_influence")}'
    elif kind == 'fsm':
        text = 'fsm' + (f' {pair["timing_formula"]}' if pair.get('timing_formula') else '')
    elif kind == 'unknown':
        text = pair.get('label') if pair.get('label') not in (None, 'unknown') else \
            'unknown: ' + (pair.get('reason') or 'unmodeled route')
        if text and not text.startswith(('unknown', 'CDC')):
            text = 'unknown: ' + text
    elif kind == 'none_feasible':
        text = 'none feasible'
    elif kind == 'unavailable':
        text = 'unavailable: memory write→read not modeled'
    else:
        text = kind
    if pair.get('unmodeled_routes') and modeled and kind in {'unknown', 'unavailable'}:
        text += '; modeled: bypass ' + ','.join(map(str, modeled)) + ' clk'
    if pair.get('gated'):
        text += ' | gated' if diagram else ''
    if pair.get('kind_provisional') or pair.get('delays_provisional'):
        text += ' (provisional; conditions incomplete)'
    if pair.get('assumptions'):
        text += ' — ' + '; '.join(pair['assumptions'])
    return text


def edge_text(nets, extra=None):
    first = nets[0]
    name = (first['net'] or '').lstrip('\\')
    if not name or '$' in name:
        name = 'internal'
    width = first.get('width') or 0
    sign = {True: 's', False: 'u'}.get(first.get('signed'), '?')
    text = f'{mermaid.shorten(name, 32)} [{width - 1}:0] {sign}' if width else mermaid.shorten(name, 32)
    if first.get('clock'):
        text += ' clock'
    if len(nets) > 1:
        text += f' +{len(nets) - 1}'
    return text


def pair_rows(analysis):
    rows = []
    for key in sorted(analysis['pairs']):
        source, target = key.split('->', 1)
        rows.append((source, target, analysis['pairs'][key]))
    return rows


def output_summary(analysis, output, primary=()):
    """Output-node timing lines; data-path inputs are listed before bus inputs."""
    facts = analysis['outputs'].get(output, {})
    lines = []
    if facts.get('alignment') == 'misaligned':
        lines.append('⚠ misaligned')
    if facts.get('marker'):
        lines.append(facts['marker'])
    if facts.get('alignment_provisional'):
        lines.append('alignment provisional')
    pairs = sorted(((s, p) for s, t, p in pair_rows(analysis) if t == output),
                   key=lambda item: (item[0] not in primary, item[0]))
    for source, pair in pairs[:3]:
        lines.append(mermaid.shorten(f'{source}: {timing_label(pair, diagram=True)}', 44))
    if len(pairs) > 3:
        lines.append(f'+{len(pairs) - 3} more inputs (see Paths)')
    classes = ('misaligned',) if facts.get('alignment') == 'misaligned' else \
        ('incomplete',) if facts.get('marker') else ()
    return lines, classes


class ModuleView:
    def __init__(self, key, module, model, analysis, limit, pages, out, large_designs=False):
        self.key, self.module, self.model, self.analysis = key, module, model, analysis
        self.limit, self.pages, self.out = limit, pages, out
        self.large_designs = large_designs
        self.blocks = {b.name: b for b in model.blocks}
        self.block_ids = {b.name: f'b{i}' for i, b in enumerate(model.blocks)}

    # ----- top diagram -------------------------------------------------
    def block_lines(self, block):
        star = '*' if block.confidence == 'inferred' else ''
        lines = [block.label + star]
        if block.kind == 'array':
            lines.append('identical module + parameters; ' + str(len(block.elements)) + ' instances')
        if block.dead_end:
            lines.append('no path to a module output')
        if block.kind in {'trunk', 'branch', 'merge', 'stage'} and block.operators:
            lines.append(block.operators)
        if block.recurrences:
            names = sorted({clean_name(self.model.elements[e].name) or 'loop' for r in block.recurrences
                            for e in r if self.model.elements[e].kind == 'register'})
            lines.append('⟲ recurrence: ' + mermaid.shorten(', '.join(names) or 'loop', 40))
        element = self.model.elements[block.elements[0]]
        if block.kind == 'blackbox':
            lines.append('cut: ' + mermaid.shorten(element.reason, 40))
        if block.kind == 'memory':
            lines[0] = f'{element.name} {element.depth if element.depth is not None else "?"}×{element.width}'
            lines.append('write→read: not modeled')
        if block.kind == 'config':
            lines.append(f'{sum(self.model.elements[e].kind == "register" for e in block.elements)} registers')
        return lines

    def block_shape(self, block):
        if block.kind == 'memory':
            return 'memory', ()
        classes = []
        if block.kind == 'blackbox':
            classes.append('blackbox')
        if block.recurrences:
            classes.append('recurrent')
        if block.kind == 'config':
            classes.append('side')
        return 'rect', tuple(classes)

    def top(self):
        model = self.model
        nodes, edges = {}, defaultdict(list)
        port_ids = {}
        for i, (eid, element) in enumerate(sorted(model.elements.items())):
            if element.kind in {'input', 'output'}:
                port_ids[eid] = f'p{i}'

        def endpoint(eid):
            if eid in port_ids:
                return port_ids[eid]
            if eid in model.owner:
                return self.block_ids[model.owner[eid]]
            return None
        control = {e for b in model.blocks for e in b.control}
        for (a, b), nets in sorted(model.edges.items()):
            src, dst = endpoint(a), endpoint(b)
            array_internal = (src == dst and a != b and a in model.owner and
                              self.blocks[model.owner[a]].kind == 'array')
            if not src or not dst or (src == dst and not array_internal):
                continue
            side = a in model.owner and self.blocks[model.owner[a]].kind == 'config'
            dotted = all(n['control'] for n in nets) or a in control or side
            edges[src, dst].append((dotted, nets))
        used = {n for pair in edges for n in pair}
        primary = {model.elements[eid].name for eid, pid in port_ids.items()
                   if any(s == pid and not dotted for (s, _), items in edges.items() for dotted, _ in items)}
        for eid, pid in port_ids.items():
            element = model.elements[eid]
            if pid not in used:
                continue
            if element.kind == 'output':
                lines, classes = output_summary(self.analysis, element.name, primary) \
                    if self.analysis else ([], ())
                nodes[pid] = ('port', [element.name] + lines, classes)
            else:
                nodes[pid] = ('port', [element.name], ())
        for block in model.blocks:
            shape, classes = self.block_shape(block)
            nodes[self.block_ids[block.name]] = (shape, self.block_lines(block), classes)
        # Order: each block preceded by its not-yet-placed input ports and
        # followed by the output ports it drives, so chunks keep neighbours.
        order, placed = [], set()
        preds, succs = defaultdict(list), defaultdict(list)
        for (s, d) in sorted(edges):
            preds[d].append(s)
            succs[s].append(d)
        for block in model.blocks:
            bid = self.block_ids[block.name]
            for p in preds[bid]:
                if p.startswith('p') and p not in placed and p in nodes:
                    order.append(p)
                    placed.add(p)
            order.append(bid)
            placed.add(bid)
            for s in succs[bid]:
                if s.startswith('p') and s not in placed and s in nodes and \
                        all(x in placed for x in preds[s]):
                    order.append(s)
                    placed.add(s)
        order += [n for n in sorted(nodes) if n not in placed]
        merged = []
        for (s, d), items in sorted(edges.items()):
            dotted = all(x[0] for x in items)
            nets = [n for _, ns in items for n in ns]
            merged.append((s, d, self.edge_label(nets), dotted))
        return nodes, order, merged

    def edge_label(self, nets):
        if not self.large_designs:
            return edge_text(nets)
        # One edge per pair; list distinct observed nets, keeping long bundles
        # bounded. Complete names/membership remain in the IR and Blocks.
        unique = {n.get('net') or 'internal': n for n in nets}
        labels = [edge_text([unique[n]]) for n in sorted(unique)]
        return '; '.join(labels[:3]) + (f'; +{len(labels) - 3} nets' if len(labels) > 3 else '')

    def emit(self, nodes, order, edges, title, subgraph=None):
        """Render one or more Mermaid parts within the node budget."""
        # Config accepts a budget of one. A grouping frame would itself consume
        # that node; omit only the frame and retain every element/connection.
        if self.limit == 1:
            subgraph = None
        limit = self.limit - (1 if subgraph else 0)
        parts, cross = mermaid.split(order, edges, max(1, limit))
        texts = []
        for index, (members, internal) in enumerate(parts):
            diagram = mermaid.Diagram()
            for n in members:
                shape, lines, classes = nodes[n]
                diagram.node(n, shape, lines, classes)
            if subgraph:
                inner = [n for n in members if n in subgraph[1]]
                if inner:
                    diagram.subgraphs.append((subgraph[0], subgraph[2], inner))
            for s, d, text, dotted in internal:
                diagram.edge(s, d, text, dotted)
            source = diagram.render()
            problems = mermaid.validate(source, self.limit)
            if problems:
                raise ValueError('internal Mermaid validation failed: ' + '; '.join(problems[:3]))
            heading = f'{title} (part {index + 1}/{len(parts)})' if len(parts) > 1 else None
            texts.append((heading, source))
        names = {n: (nodes[n][1][0] if nodes[n][1] else n) for n in order}
        crossing = [f'- part {a + 1} `{esc(names[e[0]])}` → part {b + 1} `{esc(names[e[1]])}`: {esc(e[2])}'
                    for a, b, e in cross]
        return texts, crossing

    @staticmethod
    def fence(texts, crossing, note=None):
        out = []
        for heading, source in texts:
            if heading:
                out.append(f'**{esc(heading)}**')
            out.append('```mermaid\n' + source + '\n```')
        if crossing:
            out.append(f'Connections between diagram parts ({len(crossing)}; split at '
                       f'maxDiagramNodes):\n\n' + '\n'.join(crossing))
        if note:
            out.append(note)
        return '\n\n'.join(out)

    # ----- block sub-diagrams -------------------------------------------
    def sub(self, block):
        model = self.model
        members = set(block.elements)
        unit_of = {}
        for i, recurrence in enumerate(block.recurrences):
            for e in recurrence:
                unit_of[e] = f'r{i}'
        control = set(block.control) - set(unit_of)
        if block.kind == 'config':
            # Bus write/decode logic is summarized; side-input registers stay visible.
            control |= {e for e in block.elements if model.elements[e].kind == 'cell'} - set(unit_of)
        nodes, ids = {}, {}
        for e in block.elements:
            if e in unit_of:
                ids[e] = unit_of[e]
            elif e in control:
                ids[e] = 'k0'
            else:
                ids[e] = f'e{len([x for x in ids.values() if x.startswith("e")])}'
        for i, recurrence in enumerate(block.recurrences):
            regs = sorted({clean_name(model.elements[e].name) or model.elements[e].name for e in recurrence
                           if model.elements[e].kind == 'register'})
            nodes[f'r{i}'] = ('recurrence', ['⟲ recurrence', mermaid.shorten(', '.join(regs), 40),
                                              f'{len(recurrence)} elements collapsed'], ('recurrent',))
        if control:
            types = sorted({model.elements[e].type.lstrip('$') for e in control})
            title = 'bus write/decode logic' if block.kind == 'config' else 'control logic'
            nodes['k0'] = ('control', [f'{title}: {len(control)} elements',
                                       mermaid.shorten(', '.join(types), 40)], ())
        for e in block.elements:
            if ids[e].startswith('e'):
                element = model.elements[e]
                nodes[ids[e]] = self.element_node(element)
        boundary = {}

        def outside(eid):
            if eid in model.owner:
                name = model.owner[eid]
                key = 'block:' + name
                text = self.blocks[name].label
            else:
                key = 'port:' + eid
                text = model.elements[eid].name
            if key not in boundary:
                boundary[key] = f'q{len(boundary)}'
                nodes[boundary[key]] = ('port' if key.startswith('port:') else 'rect', [text],
                                        ('side',) if key.startswith('block:') and
                                        self.blocks[key[6:]].kind == 'config' else ())
            return boundary[key]
        edges = defaultdict(list)
        for (a, b), nets in sorted(model.edges.items()):
            if a not in members and b not in members:
                continue
            src = ids[a] if a in members else outside(a)
            dst = ids[b] if b in members else outside(b)
            if src == dst:
                continue
            edges[src, dst].append(nets)
        ins = [n for n in sorted(set(nodes) - set(ids.values()), key=lambda x: int(x[1:]))
               if any(s == n for s, _ in edges)]
        outs = [n for n in sorted(set(nodes) - set(ids.values()), key=lambda x: int(x[1:])) if n not in ins]
        inner = []
        for e in block.elements:
            if ids[e] not in inner:
                inner.append(ids[e])
        order = ins + inner + outs
        merged = []
        for (s, d), groups in sorted(edges.items()):
            nets = [n for g in groups for n in g]
            dotted = all(n['control'] for n in nets) or s == 'k0' or nodes[s][2] == ('side',)
            merged.append((s, d, edge_text(nets), dotted))
        return nodes, order, merged, set(inner)

    def element_node(self, element):
        name = mermaid.shorten(element.name, 40)
        if element.kind == 'register':
            return 'register', [name, f'reg {element.type.lstrip("$")}'], ()
        if element.kind == 'memory':
            return 'memory', [f'{name} {element.depth if element.depth is not None else "?"}×{element.width}',
                              'write→read: not modeled'], ()
        if element.kind == 'instance':
            lines = [name, mermaid.shorten(element.base or element.module, 40)]
            if element.reason:
                lines.append('cut: ' + mermaid.shorten(element.reason, 40))
                return 'rect', lines, ('blackbox',)
            return 'rect', lines, ()
        op = element.type.lstrip('$')
        clean = clean_name(element.name)
        lines = [op + (f' → {clean}' if clean else '')]
        if element.reason:
            lines.append('cut: ' + mermaid.shorten(element.reason, 40))
            return 'rect', lines, ('blackbox',)
        return 'rect', lines, ()


def source_link(src, out, link):
    return link(src) if src else 'unavailable'


def undriven_details(view, link):
    """Source-linked diagnostics from distinct IR nets and actual sink pins.

    A same-leaf scoped net is reported only if it has its own real driver;
    it never supplies a driver or diagram edge for the module-level net.
    """
    module, model = view.module, view.model
    nets = module.get('nets', {})
    driven = {bit for cell in module.get('cells', {}).values()
              for pin, direction in cell.get('directions', {}).items() if direction == 'output'
              for bit in cell.get('connections', {}).get(pin, []) if not isinstance(bit, str)}
    driven |= {bit for port in module.get('ports', []) if port['direction'] in {'input', 'inout'}
               for bit in port.get('bits', []) if not isinstance(bit, str)}
    rows, lost_consumers = [], False
    positions = undriven_positions(module)
    for name in model.undriven:
        net = nets[name]
        affected = positions.get(name, [])
        missing = {net['bits'][i] for i in affected if not isinstance(net['bits'][i], str)}
        undefined = {net['bits'][i] for i in affected if net['bits'][i] in {'x', 'z'}}
        indices = sorted({net.get('offset', 0) + (len(net['bits']) - 1 - i if net.get('upto') else i)
                          for i in affected}, reverse=True)
        ranges = []
        for index in indices:
            if ranges and index == ranges[-1][1] - 1:
                ranges[-1][1] = index
            else:
                ranges.append([index, index])
        bit_text = ', '.join(f'[{hi}:{lo}]' if hi != lo else f'[{hi}]' for hi, lo in ranges[:10])
        if len(ranges) > 10:
            bit_text += f'; {len(ranges) - 10} more ranges'
        consumers = []
        for cell_name, cell in sorted(module.get('cells', {}).items()):
            pins = [pin for pin, direction in cell.get('directions', {}).items()
                    if direction == 'input' and missing.intersection(cell['connections'].get(pin, []))]
            if pins:
                block = model.owner.get('c:' + cell_name)
                title = f'{block or cell_name} ({", ".join(sorted(pins))})'
                consumers.append(f'{esc(title)} — {link(cell.get("src")) if cell.get("src") else "source unavailable"}')
        reason = 'driverless read bits' if missing else 'undefined constant bits; source read verified'
        if missing and undefined:
            reason += ' and source-read undefined constant bits'
        description = f'Undriven input `{esc(name)}` ({reason}); bits `{esc(bit_text)}`; declaration: ' + (
            link(net.get('src')) if net.get('src') else 'source unavailable')
        if consumers:
            description += '. Used by: ' + '; '.join(consumers[:2])
            if len(consumers) > 2:
                description += f'; {len(consumers) - 2} more exact consumers'
        if undefined:
            lost_consumers = True
        shadowed = [(other, spec) for other, spec in sorted(nets.items())
                    if '.' not in name and '.' in other and not other.lstrip('\\').startswith('$')
                    and clean_name(other) == clean_name(name)
                    and driven.intersection(spec['bits']) and not missing.intersection(spec['bits'])]
        for other, spec in shadowed[:1]:
            description += (f'. The module-level `{esc(name)}` is shadowed by the separately driven '
                            f'generate/local declaration `{esc(other)}` — ' +
                            (link(spec.get('src')) if spec.get('src') else 'source unavailable') +
                            '; these are distinct nets. No connection to the undriven input is inferred')
        if len(shadowed) > 1:
            description += f'; {len(shadowed) - 1} more same-leaf scoped declarations'
        rows.append('- ' + description + '.')
    if lost_consumers:
        rows.append('consumers not recoverable: the frontend replaced this undriven net with undefined constants')
    return rows


def undefined_operands(view, link):
    """Cell-local facts only: never match x/z operands to a named source net."""
    from .graph import COMBINATIONAL
    operators = COMBINATIONAL - {'$mux', '$pmux', '$bmux', '$demux', '$concat', '$slice',
                                 '$buf', '$_BUF_', 'BUFG', 'BUFGCE', 'IBUF', 'OBUF'}
    module, model = view.module, view.model
    driven = {bit for cell in module.get('cells', {}).values()
              for pin, direction in cell.get('directions', {}).items() if direction == 'output'
              for bit in cell.get('connections', {}).get(pin, []) if not isinstance(bit, str)}
    driven |= {bit for port in module.get('ports', []) if port['direction'] in {'input', 'inout'}
               for bit in port.get('bits', []) if not isinstance(bit, str)}
    rows = []
    for name, cell in sorted(module.get('cells', {}).items()):
        if cell.get('type') not in operators:
            continue
        operands = []
        for pin, direction in sorted(cell.get('directions', {}).items()):
            bits = cell.get('connections', {}).get(pin, [])
            if direction != 'input' or not bits:
                continue
            if not all(bit in {'x', 'z'} if isinstance(bit, str) else bit not in driven for bit in bits):
                continue
            kinds = sorted({bit if isinstance(bit, str) else 'undriven' for bit in bits})
            operands.append(f'{pin} is entirely undefined ({"/".join(kinds)})')
        if operands:
            block = model.owner.get('c:' + name, name)
            src = link(cell.get('src')) if cell.get('src') else 'source unavailable'
            rows.append(f'- {esc(block)} operand ' + '; '.join(map(esc, operands)) + f' — {src}.')
    return rows


def connectivity_diagnostics(view, link):
    """One bounded diagnostic list: at most ten lines and under four KiB."""
    # Operator facts and named declarations remain separate, never a guessed
    # relationship between an undefined literal and a named operand.
    named = undriven_details(view, link)
    rows = undefined_operands(view, link) + [row for row in named if row.startswith('- ')]
    if not rows:
        return ''
    header = '### Connectivity diagnostics\n\n'
    notice = [row for row in named if not row.startswith('- ')]
    if notice:
        header += '\n'.join(notice) + '\n'
    selected = []
    # Reserve room for the truncation count, including long UTF-8 source paths.
    for row in rows[:10]:
        if len((header + '\n'.join(selected + [row])).encode()) > 3700:
            break
        selected.append(row)
    if len(selected) < len(rows):
        selected.append(f'- {len(rows) - len(selected)} more diagnostics omitted.')
    return header + '\n'.join(selected)


def render_sections(view, link, display_depth, scope_note):
    model, analysis = view.model, view.analysis
    nodes, order, edges = view.top()
    texts, crossing = view.emit(nodes, order, edges, 'Block diagram') if nodes else ([], [])
    notes = ['Edge labels: `net [msb:0] s|u` (`?` = signedness unavailable for this bit range); '
             'dotted edges are control (select/enable) or side-input connections. '
             '`*` marks an inferred label. ⟲ marks a register recurrence collapsed to one node.',
             'Timing assumes reset is deasserted; gates are unindexed and ' + CONDITION_LABEL + '. ' +
             scope_note]
    if view.large_designs:
        notes[1] = ('Timing assumes reset is deasserted. Hierarchical indexed literal checks [v2]; '
                    'provisional facts retain incomplete-condition labels. ' + scope_note)
    if model.unattached_ports:
        notes.append('Ports without data-path edges (clock, reset or unused): ' +
                     ', '.join(f'`{esc(p)}`' for p in model.unattached_ports) + '.')
    if model.omitted:
        notes.append(f'{len(model.omitted)} element(s) with no path to any output are not drawn '
                     '(listed in Blocks).')
    if model.undriven:
        notes.append('Undriven inputs: ' + ', '.join(f'`{esc(n)}`' for n in model.undriven[:10]) +
                     (f'; {len(model.undriven) - 10} more' if len(model.undriven) > 10 else '') +
                     '. See Blocks for declaration/consumer source links and scoped-name diagnostics.')
    if display_depth != 1:
        notes.append(f'display_depth={display_depth}: inline expansion of child instances is unavailable '
                     'in this build; child instances link to their own pages. Facts are unaffected.')
    misaligned = sorted(o for o, f in (analysis or {}).get('outputs', {}).items()
                        if f.get('alignment') == 'misaligned')
    if misaligned:
        notes.append('⚠ Misaligned outputs (marked in the diagram): ' +
                     ', '.join(f'`{esc(o)}`' for o in misaligned) + '.')
    if not nodes:
        notes.insert(0, 'No drawable logic: this module has no data-path connections.')
    diagram = '## Block diagram\n\n' + view.fence(texts, crossing, '\n\n'.join(notes))
    # Blocks section.
    rows = []
    for block in model.blocks:
        star = '*' if block.confidence == 'inferred' else ''
        elements = [model.elements[e] for e in block.elements]
        regs = [e for e in elements if e.kind == 'register']
        srcs = sorted((e.src for e in elements if e.src), key=lambda s: (s['file'], s['line']))
        widths = sorted({e.width for e in regs if e.width})
        details = []
        if block.dead_end:
            details.append('no path to a module output; retained scoped branch')
        if block.recurrences:
            details.append('⟲ recurrence (' + ', '.join(sorted({clean_name(model.elements[x].name) or '?'
                for r in block.recurrences for x in r if model.elements[x].kind == 'register'})) + ')')
        if block.side_inputs:
            details.append('side inputs: ' + ', '.join(block.side_inputs[:12]) +
                           (f' +{len(block.side_inputs) - 12}' if len(block.side_inputs) > 12 else ''))
        shifts = []
        for eid in block.elements:
            cell = view.module.get('cells', {}).get(eid[2:], {})
            if cell.get('type') in {'$shl', '$shr', '$sshl', '$sshr', '$shift', '$shiftx'}:
                bits = cell.get('connections', {}).get('B', [])
                if bits and all(b in ('0', '1') for b in bits):
                    amount = sum(int(b) << i for i, b in enumerate(bits))
                    from .regs import integer
                    if integer(cell.get('parameters', {}).get('B_SIGNED', 0)) and bits[-1] == '1':
                        amount -= 1 << len(bits)
                    shifts.append(f'{cell["type"].lstrip("$")} {amount}')
                else:
                    shifts.append(cell['type'].lstrip('$') + ' (variable)')
        if shifts:
            details.append('shifts: ' + ', '.join(sorted(set(shifts))))
        if block.kind == 'blackbox':
            details.append('cut: ' + elements[0].reason)
        if block.kind == 'memory':
            details.append(f'{elements[0].depth if elements[0].depth is not None else "unknown"}×'
                           f'{elements[0].width}; write→read: not modeled')
        details = [esc(d) for d in details]
        if block.kind in {'instance', 'blackbox', 'array'}:
            page = view.pages.get(elements[0].module)
            target = f'[{esc(elements[0].module)}]({Path(page).name})' if page else esc(elements[0].module)
            details.append('module: ' + target)
        rows.append([f'`{esc(block.name)}`', esc(block.label + star), esc(block.kind), esc(block.confidence),
                     f'{len(regs)} reg / {len(elements) - len(regs)} other',
                     esc(block.operators or '-'), esc(', '.join(map(str, widths)) or '-'),
                     '; '.join(details) or '-', link(srcs[0]) if srcs else 'unavailable'])
    from .render import table
    body = ['## Blocks', 'Grouping is presentation only (PLAN 8.2 cone partitioning): trunk = shared fan-in '
            'cone of a merge, branch = cone exclusive to one merge input, merge = the combining operator, '
            'stage = remaining logic. Config `blocks:` entries rename blocks or move elements.',
            table(['Block', 'Label', 'Kind', 'Confidence', 'Elements', 'Operators', 'Register widths',
                   'Details', 'Source'], rows)]
    extra = []
    diagnostics = connectivity_diagnostics(view, link)
    if diagnostics:
        extra.append(diagnostics)
    if model.omitted:
        counts = defaultdict(int)
        for e in model.omitted:
            element = model.elements[e]
            counts[element.type.lstrip('$') if element.kind == 'cell' else element.kind] += 1
        extra.append(f'Not drawn: {len(model.omitted)} element(s) with no path to any output (e.g. hold '
                     'multiplexers left after enable normalization, or unused logic): ' +
                     ', '.join(f'{esc(t)} ×{n}' for t, n in sorted(counts.items())) + '.')
    for warning in model.override_warnings:
        extra.append('⚠ ' + esc(warning))
    if extra:
        body.append('\n\n'.join(extra))
    for block in model.blocks:
        if len(block.elements) == 1 and block.kind in {'instance', 'blackbox', 'memory'}:
            continue
        nodes, order, edges, inner = view.sub(block)
        sub_label = block.label + ('*' if block.confidence == 'inferred' else '')
        texts, crossing = view.emit(nodes, order, edges, f'{block.name}', ('s0', inner, sub_label))
        body.append(f'### {esc(sub_label)}\n\n' + view.fence(texts, crossing))
    blocks = '\n\n'.join(body)
    return diagram, blocks


def paths_section(analysis, scope_note):
    from .render import table
    if analysis is None:
        return None
    rows = []
    for source, target, pair in pair_rows(analysis):
        facts = analysis['outputs'].get(target, {})
        alignment = facts.get('alignment', 'unavailable')
        if alignment == 'misaligned':
            alignment = '⚠ misaligned'
        elif alignment == 'not_applicable' and facts.get('reason'):
            alignment = f'not applicable ({facts["reason"]})'
        notes = []
        if pair.get('analysis_incomplete'):
            notes.append('incomplete: ' + pair['analysis_incomplete']['reason'])
        notes.extend(pair.get('assumptions', []))
        for condition in pair.get('conditions', [])[:4]:
            if condition.get('terms'):
                notes.append(' ∧ '.join(f'{t["net"]}@{t["offset"] if t["offset"] is not None else "?"}={t["value"]}'
                                       for t in condition['terms']))
        if pair['kind'] == 'recurrent' or pair.get('recurrent'):
            if pair.get('first_influence') is not None:
                notes.append(f'first influence {pair["first_influence"]} clk, unbounded history')
            if pair.get('acyclic_delays'):
                notes.append('acyclic alternatives {' + ','.join(map(str, pair['acyclic_delays'])) + '}')
        for text in pair.get('required_text', []):
            notes.append(text)
        for route in pair.get('unmodeled_routes', []):
            notes.append(f'{route["via"]} cut at {route["element"]}: {route["reason"]}' +
                         (f' (entry depth {route["entry_depth"]})' if route.get('entry_depth') is not None else ''))
        for route in pair.get('excluded_routes', []):
            notes.append(f'{route["via"]} route via {route["element"]} excluded: ' + '; '.join(route['evidence']))
        for item in pair.get('local_exclusions', []):
            notes.append('path excluded: ' + item['evidence'])
        if pair.get('structural_delays') not in (None, pair.get('delays')) and pair.get('delays') is not None:
            notes.append('structural {' + ','.join(map(str, pair['structural_delays'])) + '}')
        delays = pair.get('delays')
        domains = ', '.join(f'{d["source"]}:{d["edge"]}' for d in pair.get('domains', [])) or '-'
        rows.append([esc(f'{source} → {target}'), esc(pair['kind']), esc(timing_label(pair)),
                     esc('{' + ','.join(map(str, delays)) + '}' if delays is not None else 'null'),
                     esc(', '.join(pair.get('gates', [])) + ' (' + pair.get('condition_timing_label', CONDITION_LABEL) + ')'
                         if pair.get('gates') else '-'),
                     esc(', '.join(pair.get('enables', [])) or '-'), esc(domains), esc(alignment),
                     esc('; '.join(dict.fromkeys(notes)) or '-')])
    header = ('Timing assumes reset is deasserted. Delays are register depths (PLAN 8.3); kinds use the '
              'Decision 7 precedence. Gate names are unindexed structural annotations: ' + CONDITION_LABEL +
              ' (stage-indexed conditions unavailable in v1). ' + scope_note)
    if analysis.get('summary_mode') == 'hierarchical-v2' or any('conditions_complete' in p for p in analysis['pairs'].values()):
        header = ('Timing assumes reset is deasserted. Hierarchical summaries [v2]; '
                  'indexed literal checks are not SAT proofs. Incomplete facts are provisional. ' + scope_note)
    misaligned = [o for o, f in sorted(analysis['outputs'].items()) if f.get('alignment') == 'misaligned']
    lines = ['## Paths', header]
    if misaligned:
        lines.append('⚠ Misaligned outputs: ' + ', '.join(f'`{esc(o)}`' for o in misaligned) +
                     ' — structural input delays differ; there is no single structural sample age.')
    lines.append(table(['Path', 'Kind', 'Timing', 'Delays', 'Gated by', 'Enables', 'Domains', 'Alignment',
                        'Notes'], rows))
    return '\n\n'.join(lines)


def module_sections(design, analyzer, key, module, pages, out, link, failures, blocked=None):
    """Return {'diagram', 'blocks', 'paths'} text for one module page.

    `blocked` names a failed descendant analysis: the parent summary needs it,
    so timing is reported unavailable without re-running (and re-timing-out)."""
    config = design.get('config_snapshot') or {}
    limit = config.get('maxDiagramNodes') or 30
    display_depth = config.get('display_depth', 1)
    overrides = config.get('blocks') or {}
    scope_note = ('Module view: clock domains are symbolic (this module\'s clock ports); timing that '
                  'requires instance binding depends on clock binding; parent context not applied.')
    if design.get('scope') == 'standalone':
        scope_note += ' Scope: standalone.'
    if module.get('blackbox'):
        reason = 'blackbox interface; implementation unavailable, no diagram or timing.'
        return {'diagram': '## Block diagram\n\nUnavailable: ' + reason,
                'blocks': '## Blocks\n\nUnavailable: ' + reason,
                'paths': '## Paths\n\nUnavailable: ' + reason}, set()
    if not module.get('connectivity_available'):
        reason = 'connectivity IR unavailable for this module; regenerate from the elaborated netlist.'
        return {'diagram': '## Block diagram\n\nUnavailable: ' + reason,
                'blocks': '## Blocks\n\nUnavailable: ' + reason,
                'paths': '## Paths\n\nUnavailable: ' + reason}, set()
    analysis, graph, failure = None, None, blocked
    try:
        if blocked:
            raise ValueError(blocked)
        analysis = analyzer.analyze(key)
        graph = analyzer._shared(key)['graph']
        sccs = analysis['sccs']
    except (ValueError, TimeoutError, KeyError, RecursionError) as error:
        failure = str(error)
        failures[key] = failure
        from .graph import ModuleGraph
        from .analysis.loops import classify_sccs
        try:
            graph = ModuleGraph(analyzer.modules[key]).build()
            supported = graph.graph.copy()
            supported.remove_edges_from([(a, b) for a, b, d in supported.edges(data=True) if d.get('excluded')])
            condensed, recurrent = classify_sccs(supported)
            sccs = [dict(nodes=[list(n) for n in sorted(c)], recurrent=True) for c in recurrent]
        except (ValueError, KeyError) as second:
            text = 'Unavailable: ' + esc(str(second))
            return {'diagram': '## Block diagram\n\n' + text, 'blocks': '## Blocks\n\n' + text,
                    'paths': '## Paths\n\nTiming unavailable: ' + esc(failure)}, set()
    base_names = {k: m.get('base_name') or k for k, m in design['modules'].items()}
    model = build_blocks(key, analyzer.modules[key], graph, sccs, overrides, base_names)
    if config.get('large_designs'):
        from .summary import collapse_arrays, collapse_crossbars
        collapse_arrays(model, analyzer.modules[key], analyzer)
        collapse_crossbars(model, analyzer.modules[key])
    view = ModuleView(key, module, model, analysis, limit, pages, out, bool(config.get('large_designs')))
    diagram, blocks = render_sections(view, link, display_depth, scope_note)
    if failure:
        diagram += f'\n\nTiming unavailable: {esc(failure)} (diagram drawn from local connectivity only; ' \
                   'child instance relations are cuts).'
        paths = '## Paths\n\nTiming unavailable: ' + esc(failure)
    else:
        paths = paths_section(analysis, scope_note)
    return {'diagram': diagram, 'blocks': blocks, 'paths': paths}, model.matched_overrides


def design_analyzer(design):
    """One analyzer per render: module sections and instance views share its work."""
    from .summary import SummaryAnalyzer
    v2 = bool(design.get('config_snapshot', {}).get('large_designs'))
    if all(k in design for k in ('semantic_request', 'input_manifest', 'inventory_environment')):
        from .query_cache import shared_analyzer
        try:
            return shared_analyzer(design, design.get('summary_cache_dir', '.rtlviz/cache'),
                                   timeout=DEFAULT_ANALYSIS_TIMEOUT, reuse=True)
        except (ValueError, TimeoutError, KeyError):
            pass
    return SummaryAnalyzer(design, timeout=DEFAULT_ANALYSIS_TIMEOUT, v2=v2)


def design_sections(design, pages, out, link_for, analyzer=None):
    """Compute P5b sections, with local-connectivity fallback on timing failure.

    Programming/validation errors still abort assembly before publication.
    """
    result, matched = {}, set()
    try:
        analyzer = analyzer or design_analyzer(design)
    except (ValueError, KeyError) as error:
        text = 'Unavailable: ' + esc(str(error))
        return {k: {'diagram': '## Block diagram\n\n' + text, 'blocks': '## Blocks\n\n' + text,
                    'paths': '## Paths\n\n' + text} for k in pages}, []
    modules = design['modules']
    order, seen = [], set()

    def visit(key):  # children before parents
        if key in seen or key not in modules:
            return
        seen.add(key)
        for instance in sorted(modules[key].get('instances', []), key=lambda i: i['name']):
            visit(instance['module'])
        order.append(key)
    for key in sorted(pages):
        visit(key)
    failures = {}
    for key in order:
        module = modules[key]
        children = sorted({i['module'] for i in module.get('instances', []) if not i.get('blackbox')})
        blocked = next((failures[c] if failures[c].startswith('child ') else
                        f'child {modules[c].get("base_name") or c} analysis failed: {failures[c]}'
                        for c in children if c in failures), None)
        if key not in pages:
            if blocked:
                failures[key] = blocked
            continue
        result[key], found = module_sections(design, analyzer, key, module, pages, out, link_for(key),
                                             failures, blocked)
        matched |= found
    overrides = (design.get('config_snapshot') or {}).get('blocks') or {}
    unmatched = sorted(k for k, spec in overrides.items() if k not in matched and not spec.get('cells'))
    return result, [f'blocks override {k}: no block with this name in any generated module' for k in unmatched]


def module_blocks(design, key, overrides=None, timeout=DEFAULT_ANALYSIS_TIMEOUT):
    """Block model and P5a analysis for one module (tests and evidence tools)."""
    from .summary import SummaryAnalyzer
    analyzer = SummaryAnalyzer(design, timeout=timeout, v2=bool(design.get('config_snapshot', {}).get('large_designs')))
    analysis = analyzer.analyze(key)
    base_names = {k: m.get('base_name') or k for k, m in analyzer.modules.items()}
    model = build_blocks(key, analyzer.modules[key], analyzer._shared(key)['graph'], analysis['sccs'],
                         overrides or {}, base_names)
    return model, analysis


def block_flow(model):
    """Block-level edges (source block, destination block) from real wiring."""
    flow = set()
    for (a, b) in model.edges:
        x, y = model.owner.get(a), model.owner.get(b)
        if x and y and x != y:
            flow.add((x, y))
    return flow
