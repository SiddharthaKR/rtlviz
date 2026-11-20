"""Presentation-only projection of a P7 pin slice onto accepted P5b blocks.

Partition the complete module first to preserve the architecture page's names
and grouping. Then retain only selected elements and observed wiring edges.
Pin identities and complete membership remain in the query's JSON sidecar.
"""
from collections import defaultdict
from dataclasses import replace
from pathlib import Path

import networkx as nx

from .blocks import Builder, _order, build_blocks, clean_name, control_pin
from .diagram_sections import ModuleView
from .mermaid import shorten


def location(src):
    return f' @{Path(src["file"]).name}:{src["line"]}' if src else ' (source unavailable)'


def element_label(element):
    """No generated cell identifiers or pin suffixes in diagram labels."""
    if '$' not in element.name and clean_name(element.name):
        return element.name
    operator = (element.base or 'instance') if element.kind == 'instance' else element.type.lstrip('$')
    return (operator if '$' not in operator else element.kind) + location(element.src)


def net_label(model, bits, supplied=None):
    if supplied and '$' not in supplied and not supplied.startswith('{'):
        return supplied
    wanted = set(bits)
    aliases = [(len(net['bits']), name) for name, net in model.module.get('nets', {}).items()
               if '$' not in name and clean_name(name) and wanted and wanted <= set(net['bits'])]
    return min(aliases)[1] if aliases else 'internal net'


class QueryView:
    def __init__(self):
        self.nodes = {}
        self.order = []
        self.edges = []
        self.membership = []
        self.evidence = {}
        self.block_origins = {}

    def artifact(self):
        return dict(nodes=[dict(id=n, label=self.nodes[n][1], shape=self.nodes[n][0],
                                **self.block_origins.get(n, {})) for n in self.order],
                    edges=[dict(source=a, target=b, label=label, dotted=dotted,
                                evidence=self.evidence[a, b]) for a, b, label, dotted in self.edges])


def project_query(engine, selected, config):
    """Collapse pins into blocks without adding any relation to the slice."""
    view = QueryView()
    pin_nodes, descriptions, member_rows, block_origins = {}, {}, {}, {}
    base_names = {k: m.get('base_name') or k for k, m in engine.analyzer.modules.items()}

    for prefix, graph in sorted(engine.models.items()):
        module = graph.module
        key = module['name']
        shared = engine.analyzer._shared(key)
        builder = Builder(module, graph, shared['sccs'])
        model = build_blocks(key, module, graph, shared['sccs'], config.get('blocks') or {}, base_names)
        labels = ModuleView(key, module, model, None, 30, {}, Path('.'))
        local_pins = {n: local for n, (scope, local) in engine.locations.items()
                      if scope == prefix and n in selected}
        elements = {builder.element_of(local) for local in local_pins.values()}
        tokens = {}
        for block in model.blocks:
            members = [e for e in block.elements if e in elements]
            if not members:
                continue
            clipped = replace(block, elements=members, operators='',
                              control=[e for e in block.control if e in elements],
                              recurrences=[[e for e in r if e in elements] for r in block.recurrences
                                           if any(e in elements for e in r)])
            token = prefix, 'block', block.name
            shape, classes = labels.block_shape(clipped)
            lines = labels.block_lines(clipped)
            # The architecture page owns named block labels, including inferred
            # markers. Anonymous member cells do not make their block unnamed.
            # Element/operator fallback belongs only to the ungrouped case below.
            lines[0] = labels.block_lines(block)[0]
            if prefix:
                lines.insert(1, 'instance: ' + '.'.join(prefix))
            descriptions[token] = shape, lines, classes
            block_origins[token] = dict(module=key, block=block.name, instance=list(prefix))
            tokens.update((e, token) for e in members)

        # P5b omits dead local logic from a whole-module overview. A cone/load
        # may select it explicitly: retain it, collapsing its accepted SCCs too.
        for scc_index, scc in enumerate(shared['sccs']):
            if not scc.get('recurrent'):
                continue
            members = sorted(({builder.element_of(tuple(n)) for n in scc['nodes']} & elements) - set(tokens))
            if not members:
                continue
            token = prefix, 'recurrence', str(scc_index)
            regs = [element_label(model.elements[e]) for e in members if model.elements[e].kind == 'register']
            descriptions[token] = 'recurrence', ['recurrence: ' + ', '.join(regs[:3])], ('recurrent',)
            tokens.update((e, token) for e in members)

        for eid in sorted(elements):
            element = model.elements[eid]
            if eid not in tokens:
                token = prefix, 'element', eid
                name = element_label(element)
                if prefix:
                    name = '.'.join(prefix) + ': ' + name
                shape = 'port' if element.kind in {'input', 'output'} else \
                    'register' if element.kind == 'register' else 'rect'
                descriptions[token] = shape, [name], ()
                tokens[eid] = token
            member_rows[prefix, eid] = dict(name=element.name, kind=element.kind,
                                           register=element.kind == 'register', src=element.src,
                                           scope='.'.join(prefix), pins=sorted({local[1] for local in local_pins.values()
                                                                               if builder.element_of(local) == eid}))
        pin_nodes.update((n, tokens[builder.element_of(local)]) for n, local in local_pins.items())

    # An opened instance is represented by its child's ports/blocks, not a
    # second opaque box joining its input and output boundaries.
    for n, (prefix, local) in engine.locations.items():
        if n not in selected:
            continue
        child = engine.models.get((*prefix, local[0]))
        if child is None:
            continue
        port = child.inputs.get(local[1]) or child.outputs.get(local[1])
        child_pin = (*prefix, local[0], *port) if port else None
        if child_pin in pin_nodes:
            pin_nodes[n] = pin_nodes[child_pin]

    for n in sorted(selected - pin_nodes.keys()):
        attrs = engine.graph.nodes[n]
        token = (), 'signal', n[1]
        name = n[1] if '$' not in n[1] else 'signal' + location(attrs.get('src'))
        descriptions[token] = 'port', [name], ()
        pin_nodes[n] = token
        member_rows[(), 'signal:' + n[1]] = dict(name=n[1], kind='signal', register=attrs.get('kind') == 'register',
                                                src=attrs.get('src'), scope='', pins=[])

    projected = defaultdict(list)
    for a, b, data in sorted(engine.graph.edges(data=True)):
        if a not in selected or b not in selected or data.get('excluded'):
            continue
        left, right = pin_nodes[a], pin_nodes[b]
        if left == right:
            continue
        bits = data.get('bits', [])
        dotted = False
        if a in engine.locations and b in engine.locations:
            prefix, local_a = engine.locations[a]
            other, local_b = engine.locations[b]
            if prefix != other:
                continue  # Exact hierarchy boundaries were identified above.
            if not bits:
                continue  # Operator and hierarchy-summary arcs are not wires.
            graph = engine.models[prefix]
            label = net_label(graph, bits, data.get('net'))
            dotted = control_pin(local_b, graph.module.get('cells', {}))
        else:
            anchor = a if a not in engine.locations else b
            spec = engine.endpoint_specs[anchor[1]]
            if not bits:
                # The only non-pin arc is the engine's observed alias tap.
                second = engine.endpoint_specs.get(b[1] if anchor == a else a[1])
                bits = sorted(set(spec[3]['bits']) & set(second[3]['bits']), key=str) if second else []
            label = net_label(engine.models[spec[0]], bits, anchor[1])
        if not bits:
            continue
        projected[left, right].append(dict(source=list(a), target=list(b), bits=list(bits),
                                           net=label, control=dotted))

    used = set(pin_nodes.values())
    topology = nx.DiGraph()
    topology.add_nodes_from(sorted(used))
    topology.add_edges_from(projected)
    ranks = _order(topology)
    ordered = sorted(used, key=ranks.get)
    ids = {token: f'n{i}' for i, token in enumerate(ordered)}
    view.order = [ids[token] for token in ordered]
    view.nodes = {ids[token]: descriptions[token] for token in ordered}
    view.block_origins = {ids[token]: block_origins[token] for token in ordered if token in block_origins}
    for (a, b), evidence in sorted(projected.items()):
        names = sorted({e['net'] for e in evidence})
        label = ', '.join(shorten(n, 48) for n in names[:2])
        if len(names) > 2:
            label += f'; {len(names) - 2} more'
        view.edges.append((ids[a], ids[b], label, all(e['control'] for e in evidence)))
        view.evidence[ids[a], ids[b]] = evidence
    view.membership = sorted(member_rows.values(), key=lambda m: (not m['register'], m['scope'], m['kind'], m['name']))
    return view
