"""P10 warnings over IR graphs; no changes to v1 timing claims or caches."""
from collections import deque
from dataclasses import asdict, is_dataclass

import networkx as nx

from .analysis.loops import classify_sccs
from .config import ConfigError, clock_group_members
from .fixedpt import entry, fixed_point_warnings
from .graph import build_graph, module_record


def combinational_graph(graph):
    """Keep wire/alias bit identity when applying P5a SCCs across hierarchy.

    Operator hubs retain P5a's word-level dependency semantics in linear space;
    they do not create connectivity between disjoint bits of plain wires.
    """
    comb = nx.DiGraph()
    for start, end, arc in graph.edges(data=True):
        if arc.get('weight', 0) > 0:
            continue
        a_bits = graph.nodes[start].get('signal_bits', set())
        b_bits = graph.nodes[end].get('signal_bits', set())
        if 'bit_map' in arc:
            pairs = [(a, b) for a, b in arc['bit_map'] if a in a_bits and b in b_bits]
        elif 'bits' in arc:
            pairs = [(b, b) for b in arc['bits'] if b in a_bits and b in b_bits]
        else:
            hub = (start[0], (start[1][0], start[1][1] + '->' + end[1][1]), -1)
            comb.add_edges_from([((*start, bit), hub) for bit in a_bits])
            comb.add_edges_from([(hub, (*end, bit)) for bit in b_bits])
            continue
        comb.add_edges_from([((*start, a), (*end, b)) for a, b in pairs])
    return comb


def validate_groups(groups, available, location):
    memberships = {}
    for name, net, edge in clock_group_members(groups, location):
        if net not in available:
            raise ConfigError(f'{location}: clock_groups unknown net {net}')
        resolved = available[net](edge)
        if resolved[1] is None:
            raise ConfigError(f'{location}: clock_groups capture edge unavailable for {net}:{edge}')
        previous = memberships.get(resolved)
        if previous and previous != name:
            raise ConfigError(f'{location}: clock_groups conflicting groups for {net}:{edge}')
        memberships[resolved] = name
    return memberships


def warnings_report(design, *, clock_groups=None, config_location='clock_groups', include_dirs=(), defines=None):
    design = asdict(design) if is_dataclass(design) else design
    modules = {k: module_record(m) for k, m in design['modules'].items()}
    graph, registers, available, warnings = nx.DiGraph(), {}, {}, []
    contexts, resolvers = {}, {}
    fixed_cache = {}

    def visit(key, path, parent=None, instance=None, ancestors=()):
        if key in ancestors:
            raise ValueError('recursive hierarchy: ' + path)
        module = modules[key]
        local = build_graph(module)
        contexts[path] = (key, local)

        def resolve(bits, edge, seen=None):
            seen = set() if seen is None else seen
            marker = (path, tuple(bits), edge)
            if marker in seen:
                return (path + '.' if path else '') + local.names.text(bits), None
            seen = seen | {marker}
            domain = local.clock.resolve(bits, edge)
            source, active = domain['source'], domain['edge']
            if source in local.clock.port_sources:
                port, pos = local.clock.port_sources[source]
                if parent:
                    return parent(instance['connections'].get(port, [])[pos:pos + 1], active, seen)
                return source, active
            # Continue through an implemented child's declared output port.
            # ClockResolver deliberately leaves blackbox/vendor outputs opaque.
            for child in module['instances']:
                child_path = path + '.' + child['name'] if path else child['name']
                if child['blackbox'] or child_path not in resolvers:
                    continue
                for port in modules[child['module']]['ports']:
                    if port['direction'] != 'output':
                        continue
                    for position, bit in enumerate(child['connections'].get(port['name'], [])):
                        if not isinstance(bit, str) and local.names.text([bit]) == source:
                            return resolvers[child_path](port['bits'][position:position + 1], active, seen)
            return (path + '.' + source if path else source), active

        resolvers[path] = resolve

        # Qualify hierarchical internals, keeping top-level names convenient.
        for name, net in module.get('nets', {}).items():
            qualified = path + '.' + name if path else name
            available[qualified] = lambda edge, bits=net['bits'], fn=resolve: fn(bits, edge)
        for port in module['ports']:
            qualified = path + '.' + port['name'] if path else port['name']
            available[qualified] = lambda edge, bits=port['bits'], fn=resolve: fn(bits, edge)
        qualify = lambda node: (path, node)
        graph.update(nx.relabel_nodes(local.graph, qualify))
        for mapping in (local.sources, local.sinks):
            for bit, nodes in mapping.items():
                for node in nodes:
                    graph.nodes[qualify(node)].setdefault('signal_bits', set()).add(bit)
        for reg in module['registers']:
            cell = module['cells'][reg['id']]
            rid = path + '.' + reg['id'] if path else reg['id']
            registers[rid] = dict(id=rid, module=key, instance_path=path, q_net=reg['q'],
                clock=reg['clock'], edge=reg['edge'],
                src=reg.get('src'), cell=cell, register=reg,
                d=qualify((reg['id'], 'D')), q=qualify((reg['id'], 'Q')))
        if key not in fixed_cache:
            fixed_cache[key] = fixed_point_warnings(module, modules, include_dirs=include_dirs, defines=defines)
        for warning in fixed_cache[key]:
            warnings.append(dict(warning, module=key, instance_path=path))
        for child in module['instances']:
            if child['blackbox'] or child['module'] not in modules:
                continue
            child_path = path + '.' + child['name'] if path else child['name']
            visit(child['module'], child_path, resolve, child, (*ancestors, key))
            for port in modules[child['module']]['ports']:
                outer = qualify((child['name'], port['name']))
                if port['direction'] == 'input':
                    inner = (child_path, ('input', port['name']))
                    if outer in graph and inner in graph:
                        connected = child['connections'].get(port['name'], [])
                        if len(connected) == len(port['bits']):
                            graph.add_edge(outer, inner, weight=0,
                                           bit_map=list(zip(connected, port['bits'])))
                elif port['direction'] == 'output':
                    inner = (child_path, ('output', port['name']))
                    if outer in graph and inner in graph:
                        connected = child['connections'].get(port['name'], [])
                        if len(connected) == len(port['bits']):
                            graph.add_edge(inner, outer, weight=0,
                                           bit_map=list(zip(port['bits'], connected)))
        for message in sorted(set(local.clock.warnings)):
            warnings.append(entry('clock', 'warning', message, None, module=key, instance_path=path))
        for port in sorted(local.clock.used_ports):
            node = ('input', port)
            data_targets = list(local.outputs.values()) + [(r['id'], 'D') for r in module['registers']]
            if node in local.graph and any(target in local.graph and nx.has_path(local.graph, node, target)
                                           for target in data_targets):
                src = next(p.get('src') for p in module['ports'] if p['name'] == port)
                warnings.append(entry('clock_data', 'warning', f'port {port} used as both clock and data', src,
                                      module=key, instance_path=path))

    visit(design['top'], '')
    # Split children remain independent roots with explicit source provenance.
    for split in design.get('split_results', []):
        child = split.get('child_key')
        if child in modules:
            visit(child, 'design-in-parts:' + child)
    groups = validate_groups({} if clock_groups is None else clock_groups, available, config_location)
    for reg in registers.values():
        source, edge = resolvers[reg['instance_path']](reg['cell']['connections'].get('CLK', []), reg['edge'])
        d = reg['source_domain'] = dict(source=source, edge=edge, group=None)
        d['group'] = groups.get((d['source'], d['edge']))

    # Reuse P5a's SCC rule on the zero-register graph. Removing register arcs
    # also detects a combinational subloop inside a larger recurrent component.
    comb = combinational_graph(graph)
    for component in sorted(nx.strongly_connected_components(comb), key=lambda c: repr(sorted(c))):
        subgraph = comb.subgraph(component)
        try:
            classify_sccs(subgraph)
        except ValueError:
            nodes = sorted(component)
            locations = []
            for path, (name, pin), bit in nodes:
                key, local = contexts[path]
                src = local.module.get('cells', {}).get(name, {}).get('src')
                if src:
                    locations.append(src)
            warnings.append(entry('comb_loop', 'error', 'combinational loop: ' + ', '.join(map(str, nodes)),
                                  locations[0] if locations else None, nodes=nodes))

    # Traverse each register's output cone, stopping at the first destination
    # register/control pin. Multiple reconvergent paths produce one pair entry.
    destinations = {}
    for rid, reg in registers.items():
        destinations[reg['d']] = rid
        for pin in ('EN', 'gate'):
            destinations[(reg['instance_path'], (reg['register']['id'], pin))] = rid
    crossings = set()

    def propagate(node, target, bits):
        arc = graph[node][target]
        if 'bit_map' in arc:
            return {b for a, b in arc['bit_map'] if a in bits and not isinstance(b, str)}
        if 'bits' in arc:
            return set(bits).intersection(arc['bits'])
        return graph.nodes[target].get('signal_bits', set())

    for rid, reg in registers.items():
        pending = deque([(reg['q'], graph.nodes[reg['q']].get('signal_bits', set()))])
        seen = {}
        while pending:
            node, bits = pending.popleft()
            fresh = set(bits) - seen.get(node, set())
            if not fresh:
                continue
            seen.setdefault(node, set()).update(fresh)
            if node in destinations:
                crossings.add((rid, destinations[node]))
                continue
            for target in graph.successors(node):
                propagated = propagate(node, target, fresh)
                if propagated:
                    pending.append((target, propagated))

    def synchronizer(destination):
        first = registers[destination]
        r = first['register']
        if r.get('enabled') or r.get('enable') or first['source_domain']['edge'] is None:
            return []
        node, seen = first['q'], set()
        bits = graph.nodes[node].get('signal_bits', set())
        while node not in seen:
            seen.add(node)
            successors = list(graph.successors(node))
            if len(successors) != 1:
                return []
            target = successors[0]
            arc = graph[node][target]
            bits = propagate(node, target, bits)
            if len(bits) != r['width']:
                return []
            if 'bits' in arc and len(arc['bits']) != r['width']:
                return []
            if target in destinations:
                second = registers[destinations[target]]
                first_domain, second_domain = first['source_domain'], second['source_domain']
                same_domain = ((first_domain['source'], first_domain['edge']) == (second_domain['source'], second_domain['edge']) or
                               first_domain['group'] is not None and first_domain['group'] == second_domain['group'])
                if (target == second['d'] and second['id'] != destination and same_domain and
                        second_domain['edge'] is not None and
                        second['register']['width'] == r['width'] and
                        not second['register'].get('enabled') and not second['register'].get('enable')):
                    return [destination, second['id']]
                return []
            # Only exact wires and hierarchy port bindings are allowed between
            # stages. A combinational operator edge is never a synchronizer.
            if 'bits' not in arc and not (node[0] != target[0] and
                    graph.nodes[node].get('kind') in {'port', 'instance'} and
                    graph.nodes[target].get('kind') in {'port', 'instance'}):
                return []
            node = target
        return []

    for source, destination in sorted(crossings):
        a, b = registers[source], registers[destination]
        ad, bd = a['source_domain'], b['source_domain']
        if (ad['source'], ad['edge']) == (bd['source'], bd['edge']):
            continue
        assumptions = [f'assumed (clock_groups: {g})' for g in sorted({d['group'] for d in (ad, bd) if d['group']})]
        equivalent = ad['group'] is not None and ad['group'] == bd['group']
        pattern = synchronizer(destination) if not equivalent else []
        message = (f'{a["q_net"]} -> {b["q_net"]}: ' +
                   ('equivalent active edges' if equivalent else
                    'two consecutive destination flops (structural pattern; metastability safety not proved)' if pattern else
                    'timing-domain crossing without two consecutive destination flops'))
        if assumptions:
            message += '; ' + '; '.join(assumptions)
        warnings.append(entry('clock_group' if equivalent else 'cdc', 'info' if equivalent or pattern else 'warning',
            message, b['src'], source_register=source, destination_register=destination,
            source_domain=ad, destination_domain=bd, synchronizer=pattern, assumptions=assumptions,
            module=b['module'], instance_path=b['instance_path']))
    tags = []
    for reg in registers.values():
        tag = {k: reg[k] for k in ('id', 'module', 'instance_path', 'q_net', 'clock', 'edge', 'source_domain', 'src')}
        group = tag['source_domain']['group']
        tag['assumptions'] = [f'assumed (clock_groups: {group})'] if group else []
        tags.append(tag)
    from .frontend import digest
    disclosures = ['Structural warnings only; unknown source locations remain null.',
                   'Unsupported cells, blackboxes and memory write-to-read relations remain analysis cuts.']
    if design.get('split_results'):
        disclosures.append('Split-derived summaries use design-in-parts frontend provenance.')
    from .warning_report import group_warnings, warning_totals
    warnings = group_warnings(warnings, modules)
    return dict(status='ok', warnings=warnings, totals=warning_totals(warnings), registers=tags,
                based_on_revision=design.get('current_revision'),
                assumptions_hash=digest([sorted((str(k), v) for k, v in groups.items())]),
                frontend=design.get('frontend'), split_results=design.get('split_results', []),
                disclosures=disclosures)
