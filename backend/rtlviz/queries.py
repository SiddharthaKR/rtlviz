"""v1 signal queries over P5a pin graphs and hierarchical summary edges."""
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
from time import monotonic
from types import SimpleNamespace

import networkx as nx

from .analysis.register_depth import alignment, domain_key, summarize
from .blocks import clean_name
from .diagram_sections import ModuleView, paths_section
from .generate import generate, hashes, publication_lock, semantic_request
from .frontend import FrontendError, digest
from .graph import record
from .mermaid import shorten
from .query_cache import shared_analyzer
from .query_diagram import project_query
from .render import atomic_write, escape, filename, source_link, table


class QueryError(ValueError):
    def __init__(self, message, src=None):
        self.src = src or {}
        super().__init__(f'{self.src.get("file", "query")}:{self.src.get("line", 0)}: {message}')


def query_filename(top, mode, source, target):
    identity = digest([top, mode, source, target])[:12]
    return filename(f'{top}-{mode}-{source or ""}-{target}-{identity}')


class QueryEngine:
    """Open endpoint ancestors only; all other children remain P5a summaries.

    Boundary arcs connect only exact IR instance port bits. No cut is inserted
    into the traversable graph. Child gates/enables retain module-local names,
    matching v1's deliberately unbound parent condition/enable semantics.
    """
    def __init__(self, analyzer, endpoints):
        self.analyzer = analyzer
        self.top = analyzer.design['top']
        self.analysis = analyzer.analyze()
        self.graph = nx.DiGraph()
        self.cuts = []
        self.models = {}
        self.locations = {}
        self.endpoint_specs = {name: self.locate(name) for name in endpoints}
        expanded = {spec[0] for spec in self.endpoint_specs.values()}
        self.add_module(self.top, (), lambda d: d, expanded)

    def locate(self, name):
        def search(key, prefix, remainder):
            module = self.analyzer.modules[key]
            nets = {**module.get('nets', {}), **{p['name']: p for p in module['ports']}}
            if remainder in nets:
                return prefix, key, remainder, nets[remainder]
            for instance in sorted(module['instances'], key=lambda i: (-len(i['name']), i['name'])):
                lead = instance['name'] + '.'
                if remainder.startswith(lead):
                    if instance['blackbox']:
                        port = remainder[len(lead):]
                        if port in instance['connections']:
                            return prefix, key, remainder, dict(
                                bits=instance['connections'][port], src=instance.get('src'),
                                boundary=(instance['name'], port))
                        raise QueryError('unmodeled hierarchy cut at ' + '.'.join((*prefix, instance['name'])) +
                                         ': ' + (instance.get('reason') or 'blackbox'), record(instance.get('src')))
                    return search(instance['module'], (*prefix, instance['name']), remainder[len(lead):])
            raise QueryError('unknown signal ' + name, record(module.get('src')))
        return search(self.top, (), name)

    def add_module(self, key, prefix, bind, expanded):
        shared = self.analyzer._shared(key)
        model = shared['graph']
        self.models[prefix] = model
        module = self.analyzer.modules[key]
        opened = {i['name']: i for i in module['instances'] if not i['blackbox'] and
                  any(p[:len(prefix) + 1] == (*prefix, i['name']) for p in expanded)}
        node = lambda n: (*prefix, *n)
        def bound_route(route):
            return replace(route,
                segments=tuple(replace(s, domain=domain_key(bind(dict(source=s.domain[0], edge=s.domain[1], group=None))))
                               for s in route.segments),
                unordered_domains=frozenset(domain_key(bind(dict(source=d[0], edge=d[1], group=None)))
                                            for d in route.unordered_domains))
        for n, attrs in model.graph.nodes(data=True):
            cell = module.get('cells', {}).get(n[0], {})
            port = next((p for p in module['ports'] if p['name'] == n[1]), {}) if n[0] in {'input', 'output'} else {}
            reg = next((r for r in module['registers'] if r['id'] == n[0]), None)
            # Keep scoped/array register identities intact; name cleanup is only
            # a fallback when no named Q net was retained.
            reg_name = (reg.get('q') or clean_name(n[0]) or n[0]) if reg else n[0]
            label = '.'.join((*prefix, reg_name, n[1]))
            self.graph.add_node(node(n), **attrs, label=label,
                                src=record(cell.get('src') or port.get('src') or module.get('src')))
            self.locations[node(n)] = prefix, n
        for a, b, data in model.graph.edges(data=True):
            if a[0] in opened and b[0] == a[0]:
                continue  # Replace this summary by its exact boundary and child graph.
            data = deepcopy(data)
            if data.get('domain'):
                data['domain'] = bind(data['domain'])
            if data.get('routes'):
                data['routes'] = [bound_route(r) for r in data['routes']]
            if getattr(self.analyzer, 'v2', False):
                # Bind exactly once from the original local arc. The v1 domain
                # transform above remains the established path for v1 queries.
                original = model.graph[a][b]
                data['routes'] = [self.analyzer.bind_query_route(r, prefix)
                                  for r in self.analyzer._edge_routes(original)]
            self.graph.add_edge(node(a), node(b), **data)
        for a, b, cut in model.cuts:
            if a[0] in opened and b[0] == a[0]:
                continue
            cut = deepcopy(cut)
            if cut.get('route'):
                cut['route'] = (self.analyzer.bind_query_route(cut['route'], prefix)
                                if getattr(self.analyzer, 'v2', False) else bound_route(cut['route']))
            cut['element'] = '.'.join((*prefix, cut['element']))
            self.cuts.append((node(a), node(b), cut))
        for name, instance in opened.items():
            child_shared = self.analyzer._shared(instance['module'])
            child_prefix = (*prefix, name)

            def child_bind(domain, shared=child_shared, inst=instance, parent=model, outer=bind):
                source, edge = domain['source'], domain['edge']
                if source in shared['clock_port_sources']:
                    port, position = shared['clock_port_sources'][source]
                    return outer(parent.clock.resolve(inst['connections'].get(port, [])[position:position + 1], edge))
                return dict(source='.'.join((*child_prefix, source)), edge=edge, group=None)

            self.add_module(instance['module'], child_prefix, child_bind, expanded)
            child_model = self.models[child_prefix]
            for port, local in child_model.inputs.items():
                if (name, port) in model.graph:
                    self.graph.add_edge(node((name, port)), (*child_prefix, *local), weight=0)
            for port, local in child_model.outputs.items():
                if (name, port) in model.graph:
                    self.graph.add_edge((*child_prefix, *local), node((name, port)), weight=0)

    def endpoint(self, name, direction):
        if hasattr(self.analyzer, 'invalidate_graph'):
            self.analyzer.invalidate_graph(self.graph)
        prefix, key, net, spec = self.endpoint_specs.get(name) or self.locate(name)
        model = self.models[prefix]
        if spec.get('boundary'):
            node = (*prefix, *spec['boundary'])
            if node not in self.graph:
                raise QueryError('boundary pin direction unavailable for ' + name, record(spec.get('src')))
            return node
        ports = model.inputs if direction == 'from' else model.outputs
        if net in ports:
            return (*prefix, *ports[net])
        node = ('query_' + direction, name)
        registers = self.analyzer.modules[key]['registers']
        is_register = any(set(r['q_bits']) & set(spec['bits']) for r in registers)
        self.graph.add_node(node, kind='register' if is_register else 'signal',
                            src=record(spec.get('src') or self.analyzer.modules[key].get('src')))
        lookup = model.sinks if direction == 'from' else model.sources
        for bit in spec['bits']:
            for pin in lookup.get(bit, []):
                edge = (node, (*prefix, *pin)) if direction == 'from' else ((*prefix, *pin), node)
                self.graph.add_edge(*edge, weight=0, bits=[bit])
        return node

    def run(self, mode, source, target):
        top_model = self.models[()]
        starts = [source] if mode == 'path' else ([target] if mode == 'load' else sorted(top_model.inputs))
        ends = [target] if mode != 'load' else sorted(top_model.outputs)
        start_nodes = {s: self.endpoint(s, 'from') for s in starts}
        end_nodes = {t: self.endpoint(t, 'to') for t in ends}
        # Two aliases of one observed net are a genuine zero-register relation.
        for s, a in start_nodes.items():
            ps, _, _, ss = self.endpoint_specs.get(s) or self.locate(s)
            for t, b in end_nodes.items():
                pt, _, _, ts = self.endpoint_specs.get(t) or self.locate(t)
                live_bits = (set(ss['bits']) & set(ts['bits'])) - {'0', '1', 'x', 'z'} - self.models[ps].reset_bits if ps == pt else set()
                if live_bits:
                    self.graph.add_edge(a, b, weight=0)
        supported = (self.analyzer._supported(SimpleNamespace(graph=self.graph))
                     if getattr(self.analyzer, 'v2', False) else self.graph.copy())
        supported.remove_edges_from([(a, b) for a, b, d in supported.edges(data=True) if d.get('excluded')])
        relation = supported.copy()
        relation.add_edges_from((a, b) for a, b, _ in self.cuts)
        pairs, selected = {}, set()
        deadline = monotonic() + self.analyzer.timeout
        for s, a in start_nodes.items():
            retained = self.analyzer._propagate(supported, a, deadline)
            before = nx.descendants(relation, a) | {a}
            for t, b in end_nodes.items():
                known = (self.analysis['pairs'].get(s + '->' + t)
                         if s in top_model.inputs and t in top_model.outputs else None)
                if b not in before and known is None:
                    continue
                routes = retained.get(b, [])
                cuts = self.analyzer._unsupported(SimpleNamespace(cuts=self.cuts), supported,
                                                 a, b, retained, deadline)
                pair = deepcopy(known) if known is not None else (
                    self.analyzer.context_pair(routes + cuts) if getattr(self.analyzer, 'v2', False)
                    else self.analyzer.summarize(routes + cuts))
                pairs[s + '->' + t] = pair
                selected |= before & (nx.ancestors(relation, b) | {b})
        if mode == 'cone':
            node = end_nodes[target]
            selected |= nx.ancestors(relation, node) | {node}
        elif mode == 'load':
            node = start_nodes[target]
            selected |= nx.descendants(relation, node) | {node}
        if not pairs and (mode == 'path' or len(selected) <= 1):
            spec = self.endpoint_specs.get(target)
            error = QueryError('no path for ' + (source + ' -> ' + target if source else target) +
                              ('; ' + '; '.join(self.boundary_disclosures()) if self.boundary_disclosures() else ''),
                             record(spec[3].get('src')) if spec else None)
            error.disclosures = self.boundary_disclosures()
            raise error
        outputs = alignment(pairs, ends)
        for t in ends:
            if t in self.analysis['outputs']:
                outputs[t] = self.analysis['outputs'][t]
        return pairs, outputs, selected

    def boundary_disclosures(self):
        result = []
        for prefix, model in self.models.items():
            for instance in model.module['instances']:
                if instance['blackbox'] and not instance.get('connections'):
                    result.append('unmodeled hierarchy boundary ' + '.'.join((*prefix, instance['name'])) +
                                  ': ' + (instance.get('reason') or 'blackbox; boundary connectivity unavailable'))
        return sorted(set(result))

    def summary_registers(self, selected):
        """Register membership evidence inside collapsed summary arcs.

        This is a set of structural contributors, never a path ordering or a
        register-count timing algorithm. Timing remains exclusively P5a's DP.
        """
        found = {}
        def visit(key, prefix, source, target):
            model = self.analyzer._shared(key)['graph']
            if source not in model.inputs or target not in model.outputs:
                return
            graph = model.graph.copy()
            graph.remove_edges_from([(a, b) for a, b, d in graph.edges(data=True) if d.get('excluded')])
            a, b = model.inputs[source], model.outputs[target]
            members = (nx.descendants(graph, a) | {a}) & (nx.ancestors(graph, b) | {b})
            module = self.analyzer.modules[key]
            for reg in module['registers']:
                if (reg['id'], 'Q') in members:
                    name = '.'.join((*prefix, reg['q']))
                    found[name] = dict(name=name, register=True, kind='register (inside summary)', src=record(reg.get('src')))
            instances = {i['name']: i for i in module['instances'] if not i['blackbox']}
            for x, y, data in graph.edges(data=True):
                if x in members and y in members and x[0] == y[0] and x[0] in instances and data.get('routes'):
                    visit(instances[x[0]]['module'], (*prefix, x[0]), x[1], y[1])
        for a, b, data in self.graph.edges(data=True):
            if a not in selected or b not in selected or not data.get('routes'):
                continue
            prefix, local_a = self.locations[a]
            _, local_b = self.locations[b]
            model = self.models[prefix]
            instance = next((i for i in model.module['instances'] if i['name'] == local_a[0]), None)
            if instance and local_a[0] == local_b[0]:
                visit(instance['module'], (*prefix, instance['name']), local_a[1], local_b[1])
        return [found[k] for k in sorted(found)]


def render_query(engine, mode, source, target, pairs, outputs, selected, out, config):
    order = sorted(selected)
    view = project_query(engine, selected, config)
    renderer = ModuleView(engine.top, {}, SimpleNamespace(blocks=[]), None,
                          config.get('maxDiagramNodes', 30), {}, out)
    texts, crossing = renderer.emit(view.nodes, view.order, view.edges, 'Query')
    diagram = renderer.fence(texts, crossing)
    nodes = []
    for n in order:
        attrs = engine.graph.nodes[n]
        register = attrs.get('kind') == 'register'
        nodes.append(dict(name='.'.join(n), register=register, kind=attrs.get('kind'), src=attrs.get('src')))
    summary_registers = engine.summary_registers(selected)
    nodes.extend(summary_registers)
    membership = view.membership + [dict(n, scope='', pins=[]) for n in summary_registers]
    membership.sort(key=lambda n: (not n['register'], n['scope'], n['name']))
    disclosures = ['timing assumes reset is deasserted', 'condition timing not analyzed',
                   'parent context not applied; child gates and enables retain module-local names',
                   'P5b blocks restricted to this structural slice; inferred labels have *; hierarchy summaries hide child internals']
    if getattr(engine.analyzer, 'v2', False):
        disclosures[1:3] = ['bounded indexed literal check [v2]; incomplete facts remain provisional',
                            'instance conditions/enables/clocks bound through elaborated parent port bits']
    disclosures.extend(engine.boundary_disclosures())
    if not pairs:
        disclosures.append('no top-port timing pair; showing the local structural cone/load only')
    for pair in pairs.values():
        for cut in pair.get('unmodeled_routes', []):
            disclosures.append(f'{cut["via"]} cut at {cut["element"]}: {cut["reason"]}')
    for a, b, cut in engine.cuts:
        if a in selected or b in selected:
            disclosures.append(f'{cut["via"]} boundary at {cut["element"]}: {cut["reason"]}; no traversable edge')
    if engine.analyzer.design.get('split_results'):
        disclosures.append('design-in-parts frontend provenance; split children remain cuts in the parent')
    disclosures = list(dict.fromkeys(disclosures))
    revision = engine.analyzer.design['based_on_revision']
    name = query_filename(engine.top, mode, source, target)
    page = out / name
    meta = dict(status='fresh', stale=False, based_on_revision=revision,
                current_revision=engine.analyzer.design['current_revision'], changed_files=[],
                scope=engine.analyzer.design.get('scope', 'full'),
                frontend=engine.analyzer.design['frontend'],
                config_snapshot=config)
    header = '---\n' + '\n'.join(f'{k}: {json.dumps(v, sort_keys=True)}' for k, v in meta.items()) + '\n---'
    # Deduplicate pins into source-linked element/register membership. Keep the
    # complete pin list and member set in JSON; the page is for reading.
    rows = [[escape(shorten((n['scope'] + '.' if n['scope'] else '') + n['name'], 72)),
             escape(n['kind']), escape(', '.join(n['pins'][:4]) +
                                     (f'; {len(n["pins"]) - 4} more' if len(n['pins']) > 4 else '') or '-'),
             source_link(n['src'], out, [], revision)] for n in membership[:18]]
    member_table = table(['Element / register', 'Kind', 'Pins', 'Source'], rows)
    if len(membership) > 18:
        member_table += f'\n\n{len(membership) - 18} more elements/registers; complete membership is in the JSON sidecar.'
    shown_pairs = dict(sorted(pairs.items())[:12])
    paths = paths_section(dict(pairs=shown_pairs, outputs=outputs), 'Hierarchy uses P5a summaries.')
    if len(pairs) > len(shown_pairs):
        paths += f'\n\n{len(pairs) - len(shown_pairs)} more pairs; full timing facts are in the JSON sidecar.'
    body = '\n\n'.join([header, '<!-- QUERY FACTS -->', f'# {escape(mode)}: {escape(source + " -> " if source else "")}{escape(target)}',
                         '; '.join(map(escape, disclosures)), diagram, paths,
                         '## Nodes and registers\n\n' + member_table]) + '\n'
    atomic_write(page, body.encode('utf-8'))
    atomic_write(page.with_suffix('.json'), json.dumps(dict(
        input_manifest=engine.analyzer.design['input_manifest'], source_nodes=nodes,
        membership=membership, diagram=view.artifact(), pairs=pairs, outputs=outputs,
        facts=body.split('<!-- QUERY FACTS -->', 1)[1]), sort_keys=True).encode())
    return page, nodes, disclosures


def _query(files, *, top, mode, target=None, source=None, out_dir, scope='full', config_snapshot=None,
          top_selection=None, **options):
    design, _ = generate(files, top=top, out_dir=out_dir, scope=scope,
                         config_snapshot=config_snapshot, top_selection=top_selection,
                         inventory_only=True, **options)
    analyzer = shared_analyzer(design, options.get('cache_dir', '.rtlviz/cache'))
    # Port choices come from elaborated IR, never an extension RTL parser.
    ports = [p['name'] for p in analyzer.modules[top]['ports']]
    if mode == 'ports':
        return dict(status='ok', ports=ports, stale=False,
                    based_on_revision=design['based_on_revision'], current_revision=design['current_revision'],
                    changed_files=[], warnings=design['warnings'], config_snapshot=config_snapshot or {})
    engine = QueryEngine(analyzer, [n for n in (source, target) if n is not None])
    pairs, outputs, selected = engine.run(mode, source, target)
    out = Path(out_dir).resolve() / 'queries'
    with publication_lock(out):
        # Publication is tied to the validated source revision, even on cache hits.
        if hashes(design['input_manifest']) != design['input_manifest']:
            raise QueryError('RTL inputs changed before query publication; retry', record(analyzer.modules[top].get('src')))
        page, nodes, disclosures = render_query(engine, mode, source, target, pairs, outputs, selected,
                                               out, config_snapshot or {})
    return dict(status='ok', primary=str(page), pages={'query': str(page)}, stale=False,
                based_on_revision=design['based_on_revision'], current_revision=design['current_revision'],
                changed_files=[], warnings=design['warnings'], pairs=pairs, outputs=outputs, nodes=nodes,
                delay_sets={k: p['delays'] for k, p in pairs.items()}, kinds={k: p['kind'] for k, p in pairs.items()},
                disclosures=disclosures, frontend=design['frontend'], split_results=design.get('split_results', []),
                config_snapshot=config_snapshot or {}, scope=scope)


def query(files, *, top, mode, target=None, source=None, out_dir, **options):
    """Publish current facts or a located failure; keep prior facts visibly stale."""
    try:
        return _query(files, top=top, mode=mode, source=source, target=target, out_dir=out_dir, **options)
    except (FrontendError, ValueError, TimeoutError, KeyError, RecursionError) as error:
        if mode == 'ports':
            raise
        out = Path(out_dir).resolve() / 'queries'
        page = out / query_filename(top, mode, source, target)
        with publication_lock(out):
            previous, evidence, facts = {}, {}, ''
            if page.is_file():
                text = page.read_text(encoding='utf-8')
                try:
                    header = text.split('---\n', 2)[1]
                    previous = {k: json.loads(v) for k, v in
                                (line.split(': ', 1) for line in header.strip().splitlines())}
                    facts = text.split('<!-- QUERY FACTS -->', 1)[1]
                    evidence = json.loads(page.with_suffix('.json').read_text(encoding='utf-8'))
                except (OSError, ValueError, IndexError):
                    previous = {}
            facts = evidence.get('facts', facts)
            manifest = evidence.get('input_manifest') or {str(Path(p).resolve()): None for p in [*files, *options.get('stubs', [])]}
            current = hashes(manifest)
            changed = sorted(p for p in manifest if manifest[p] != current[p])
            based = previous.get('based_on_revision')
            revision = digest([semantic_request(files, top, options, options.get('scope', 'full')), current])
            replaced = set()
            for n in evidence.get('source_nodes', []):
                old = source_link(n['src'], out, [], based)
                if old != 'unavailable' and old not in replaced:
                    facts = facts.replace(old, source_link(n['src'], out, changed, based))
                    replaced.add(old)
            previous.update(status='stale' if based else 'failed', stale=bool(based),
                            based_on_revision=based, current_revision=revision, changed_files=changed)
            header = '---\n' + '\n'.join(f'{k}: {json.dumps(v, sort_keys=True)}' for k, v in previous.items()) + '\n---\n\n'
            banner = ('Stale: query failed for ' + revision if based else 'Query failed') + ': ' + escape(str(error))
            atomic_write(page, (header + banner + '\n\n<!-- QUERY FACTS -->' + facts).encode())
            error.query_result = dict(primary=str(page), pages={'query': str(page)}, stale=bool(based),
                                      based_on_revision=based, current_revision=revision, changed_files=changed)
        raise
