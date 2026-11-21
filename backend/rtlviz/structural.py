"""Bounded structural inspection of IR, independent of port timing analysis.

Opaque boundary inputs are candidates, explicitly not proven dependencies.
No storage or blackbox cut is converted to a timing edge.
"""
from collections import deque

from .graph import ModuleGraph, record
from .queries import QueryError


def structural_query(design, signal, *, mode='cone', depth=32, max_nodes=1200):
    if mode not in {'cone', 'load'} or not 1 <= depth <= 256:
        raise QueryError('cone/load depth must be in 1..256')
    modules, top = design['modules'], design['top']
    models, contexts = {}, {(): (top, None)}

    def model(prefix):
        if prefix not in models:
            models[prefix] = ModuleGraph(modules[contexts[prefix][0]]).build()
        return models[prefix]

    prefix, key, remainder = (), top, signal.removeprefix(top + '.')
    while remainder not in modules[key].get('nets', {}) and not any(p['name'] == remainder for p in modules[key]['ports']):
        inst = next((i for i in modules[key]['instances'] if remainder.startswith(i['name'] + '.')), None)
        if not inst or inst['blackbox']:
            raise QueryError('unknown signal or opaque boundary ' + signal, record(modules[key].get('src')))
        parent = prefix
        prefix = (*prefix, inst['name'])
        key = inst['module']
        contexts[prefix] = (key, (parent, inst))
        remainder = remainder[len(inst['name']) + 1:]
    m = model(prefix)
    spec = modules[key].get('nets', {}).get(remainder) or next(p for p in modules[key]['ports'] if p['name'] == remainder)
    lookup = m.sources if mode == 'cone' else m.sinks
    starts = sorted({pin for bit in spec['bits'] for pin in lookup.get(bit, [])})
    queue = deque((prefix, pin, 0) for pin in starts)
    visited, edges, domains, drivers = set(), [], set(), {}
    disclosures = ['structural only; timing not computed; no combined clock claim',
        'CDC unknown: structural inspection does not establish clock equivalence; use rtl_warnings for crossing evidence',
        'opaque boundary inputs are candidates, not proven output dependencies',
        'condition timing not analyzed; parent context not applied']
    limited = False
    if not starts:
        disclosures.append('no modeled driver/load pins for this signal; connectivity unavailable or no connected pins')

    def name(p, pin):
        local = model(p)
        cell = local.module.get('cells', {}).get(pin[0])
        if cell and cell['directions'].get(pin[1]) == 'output':
            driver_key = (p, pin[0])
            if driver_key not in drivers:
                drivers[driver_key] = dict(driver='.'.join((*p, pin[0])), type=cell['type'],
                    outputs={n: local.names.text(bits) for n, bits in cell['connections'].items() if cell['directions'].get(n) == 'output'},
                    inputs={n: local.names.text(bits) for n, bits in cell['connections'].items() if cell['directions'].get(n) == 'input'},
                    src=record(cell.get('src')))
        reg = next((r for r in local.module['registers'] if r['id'] == pin[0]), None)
        element = reg['q'] if reg else pin[0]
        return '.'.join((*p, element, pin[1]))

    def emit(p, a, q, b, **attrs):
        cell = model(p).module.get('cells', {}).get(a[0], {})
        item = dict(source=name(p, a), target=name(q, b), **attrs)
        item.setdefault('src', record(cell.get('src') or model(p).module.get('src')))
        edges.append(item)

    while queue and len(visited) < max_nodes:
        p, pin, level = queue.popleft()
        if (p, pin) in visited:
            continue
        visited.add((p, pin))
        local = model(p)
        if level >= depth:
            limited = True
            continue
        forward = mode == 'load'
        adjacent = list(local.graph.successors(pin) if forward else local.graph.predecessors(pin))
        instance = next((i for i in local.module['instances'] if i['name'] == pin[0]), None)
        # Open only a hierarchy output (cone) or input (load), following exact
        # instance-port bit bindings. No child summary computation is involved.
        enters = instance and pin[1] in ((modules.get(instance['module'], {}).get('ports') and
            {x['name'] for x in modules[instance['module']]['ports'] if x['direction'] == ('input' if forward else 'output')}) or set())
        if enters and not instance['blackbox']:
            child = (*p, instance['name'])
            contexts[child] = (instance['module'], (p, instance))
            cm = model(child)
            port = (cm.inputs if forward else cm.outputs).get(pin[1])
            if port:
                if forward:
                    emit(p, pin, child, port, relation='hierarchy port binding', type=instance['module'])
                else:
                    emit(child, port, p, pin, relation='hierarchy port binding', type=instance['module'])
                queue.append((child, port, level + 1))
        elif instance is None or instance['blackbox']:
            for a, b, cut in sorted(local.cuts, key=lambda c: (c[0][1] in {'C', 'CLK', 'CE', 'R', 'S', 'RST'}, c[0])):
                if (a if forward else b) == pin:
                    other = b if forward else a
                    emit(p, a, p, b, relation='opaque boundary candidate; dependency unmodeled',
                         type=local.module.get('cells', {}).get(a[0], {}).get('type'), **{k: v for k, v in cut.items() if k != 'route'})
                    if cut['via'] != 'memory':
                        queue.append((p, other, level + 1))
                    else:
                        disclosures.append('unmodeled memory write-to-read route: ' + cut['element'])
        for other in adjacent:
            a, b = (pin, other) if forward else (other, pin)
            data = local.graph[a][b]
            attrs = {k: v for k, v in data.items() if k in {'net', 'domain', 'enables', 'gates', 'excluded'}}
            if 'bits' in data:
                attrs['width'] = len(data['bits'])
            attrs['type'] = local.module.get('cells', {}).get(pin[0], {}).get('type')
            if data.get('domain'):
                d = data['domain']
                domains.add('.'.join((*p, d['source'])) + ':' + str(d['edge']))
            emit(p, a, p, b, relation='structural', **attrs)
            queue.append((p, other, level + 1))
        if contexts[p][1] and pin[0] == ('output' if forward else 'input'):
            parent, inst = contexts[p][1]
            parent_pin = (inst['name'], pin[1])
            if forward:
                emit(p, pin, parent, parent_pin, relation='hierarchy port binding')
            else:
                emit(parent, parent_pin, p, pin, relation='hierarchy port binding')
            queue.append((parent, parent_pin, level + 1))
    if queue or limited:
        disclosures.append(f'structural traversal truncated at depth={depth}, nodes={max_nodes}; narrow signal or increase depth')
    if len(domains) > 1:
        disclosures.append('CDC unknown: multiple observed capture domains; structural inspection does not establish clock equivalence or combined delay')
    if design.get('split_results'):
        disclosures.append('design-in-parts frontend provenance; split boundaries remain opaque')
    return dict(signal=signal, mode=mode, drivers=list(drivers.values()), edges=edges, observed_domains=sorted(domains),
                disclosures=list(dict.fromkeys(disclosures)), structural_truncated=bool(queue or limited))
