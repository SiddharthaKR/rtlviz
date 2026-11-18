"""Phase 5a v1 structural timing library.

Finite delay sets use topological DP, not path enumeration. Gate names are
unioned annotations; they are deliberately not a feasibility or delivery proof.
Recurrent SCCs use shortest internal transfers and retain unbounded history.
"""
from collections import defaultdict
from copy import deepcopy
from dataclasses import dataclass, replace
from math import isfinite
from time import monotonic

import networkx as nx

from ..graph import ClockResolver, ModuleGraph, module_record, record
from .loops import classify_sccs
from .identity import StructuralIdentity


def domain_key(domain):
    return domain['source'], domain['edge']


def domain_json(domain):
    return dict(source=domain[0], edge=domain[1], group=None)


@dataclass(frozen=True)
class Segment:
    domain: tuple
    depth: int
    recurrent: bool = False
    enables: frozenset = frozenset()
    boundary: bool = False  # a modeling cut, not a clock-domain crossing


@dataclass(frozen=True)
class Cut:
    via: str
    element: str
    entry_depth: int | None
    reason: str


@dataclass(frozen=True)
class Route:
    depth: int = 0
    segments: tuple = ()
    recurrent: bool = False
    gates: frozenset = frozenset()
    enables: frozenset = frozenset()
    cuts: tuple = ()
    terms: frozenset = frozenset()
    unordered_domains: frozenset = frozenset()


def join(left, right):
    segments = list(left.segments)
    for segment in right.segments:
        if segments and not segment.boundary and segments[-1].domain == segment.domain:
            old = segments.pop()
            segment = Segment(segment.domain, old.depth + segment.depth,
                              old.recurrent or segment.recurrent, old.enables | segment.enables, old.boundary)
        segments.append(segment)
    cuts = left.cuts + tuple(replace(c, entry_depth=(None if left.recurrent or c.entry_depth is None
                                                   else left.depth + c.entry_depth)) for c in right.cuts)
    return Route(left.depth + right.depth, tuple(segments), left.recurrent or right.recurrent,
                 left.gates | right.gates, left.enables | right.enables, cuts,
                 left.terms | right.terms, left.unordered_domains | right.unordered_domains)


def coalesce(routes):
    """Merge equal DP states, unioning gates instead of enumerating conditions."""
    merged = {}
    for route in routes:
        # Enables are unioned structural annotations, like gates. Keeping an
        # enable subset in the DP key would enumerate 2**N branch choices even
        # when every choice has the same delay/domain sequence.
        signature = tuple((s.domain, s.depth, s.recurrent, s.boundary) for s in route.segments)
        key = route.depth, signature, route.recurrent, route.cuts, route.unordered_domains
        old = merged.get(key)
        merged[key] = (replace(route, gates=old.gates | route.gates,
                               enables=old.enables | route.enables, terms=old.terms | route.terms,
                               segments=tuple(replace(s, enables=s.enables | previous.enables)
                                              for s, previous in zip(route.segments, old.segments))) if old else route)
    return list(merged.values())


def edge_routes(data):
    if data.get('routes') is not None:
        return data['routes']
    if data.get('excluded'):
        return []
    domain, weight = data.get('domain'), data.get('weight', 0)
    enables = frozenset(data.get('enables', ()))
    segments = (Segment(domain_key(domain), weight, False, enables),) if domain else ()
    return [Route(weight, segments, gates=frozenset(data.get('gates', ())), enables=enables,
                  terms=frozenset(data.get('terms', ())))]


class Analyzer:
    """Cache symbolic analyses by proved body/parameter identity and revision.

    Binding transforms immutable route facts; it never reruns a child's graph,
    binds data constants, or mutates the shared cache. Construct a new Analyzer
    for a new design revision.
    """
    def __init__(self, design, *, timeout=5.0):
        self.design = record(design)
        self.modules = {k: module_record(v) for k, v in self.design['modules'].items()}
        self.timeout = timeout
        if not isfinite(timeout) or timeout < 0:
            raise ValueError('analysis timeout must be a finite nonnegative number')
        self.cache = {}
        self.identities = StructuralIdentity(self.modules, self.design.get('based_on_revision'))
        self.analysis_runs = defaultdict(int)
        self.active = set()

    def check(self, deadline):
        if monotonic() >= deadline:
            raise TimeoutError('module analysis timeout; timing unavailable')

    def _shared(self, key):
        module = self.modules[key]
        if not module.get('connectivity_available'):
            raise ValueError('P5a connectivity IR unavailable; reload the elaborated netlist')
        identity = self.shared_analysis_key(key)
        if identity in self.cache:
            return self.cache[identity]
        if key in self.active:
            raise ValueError('recursive hierarchy is unsupported: ' + key)
        self.active.add(key)
        try:
            # Child work has its own per-module deadline.
            for instance in module['instances']:
                if not instance['blackbox']:
                    self._shared(instance['module'])
            deadline = monotonic() + self.timeout
            self.check(deadline)
            instance_results = {}

            def child_routes(instance, clock):
                child = self._shared(instance['module'])
                bound = self._bind(child, instance, clock)
                instance_results[instance['name']] = dict(module=instance['module'],
                    shared_analysis_module=child['module'],
                    label='parent context not applied', pairs={a + '->' + b: summarize(rs)
                        for (a, b), rs in bound.items()})
                return bound

            graph = ModuleGraph(module).build(child_routes)
            supported = graph.graph.copy()
            # Excluded arcs remain inspectable in graph.graph, but not in the
            # retained graph or its SCCs.
            supported.remove_edges_from([(a, b) for a, b, d in supported.edges(data=True) if d.get('excluded')])
            self.check(deadline)
            structural = graph.graph.copy()
            for _, _, data in structural.edges(data=True):
                data['excluded'] = None
            routes = {}
            structural_routes = {}
            exclusions = {}
            local_exclusions = {}
            for input_name, start in graph.inputs.items():
                retained = self._propagate(supported, start, deadline)
                topology = self._propagate(structural, start, deadline)
                for output_name, end in graph.outputs.items():
                    rs = retained.get(end, [])
                    sr = topology.get(end, [])
                    # Discover unsupported dependencies independently. No
                    # storage edge is admitted to supported SCCs or delay DP.
                    cut_routes = self._unsupported(graph, supported, start, end, retained, deadline)
                    excluded = self._excluded_cuts(graph, start, end)
                    if rs or sr or cut_routes or excluded:
                        routes[input_name, output_name] = coalesce(rs + cut_routes)
                        structural_routes[input_name, output_name] = sr
                        exclusions[input_name, output_name] = excluded
                        before = nx.descendants(structural, start) | {start}
                        after = nx.ancestors(structural, end) | {end}
                        local_exclusions[input_name, output_name] = [deepcopy(data['excluded'])
                            for u, v, data in graph.graph.edges(data=True)
                            if data.get('excluded') and u in before and v in after]
            condensed, recurrent = classify_sccs(supported)
            result = dict(module=key, graph=graph, routes=routes, structural=structural_routes,
                          instances=instance_results, exclusions=exclusions, local_exclusions=local_exclusions,
                          sccs=[dict(nodes=[list(n) for n in sorted(c)], recurrent=c in recurrent)
                                for c in (condensed.nodes[n]['members'] for n in condensed)],
                          symbolic_clock_ports=sorted(graph.clock.used_ports))
            result['clock_port_sources'] = dict(graph.clock.port_sources)
            self.check(deadline)
            self.cache[identity] = result
            self.analysis_runs[key] += 1
            return result
        finally:
            self.active.remove(key)

    def shared_analysis_key(self, module):
        """Return the conservative base/parameter/body/revision sharing key."""
        return self.identities.key(module)

    def _bind(self, child, instance, clock):
        def bind_domain(domain):
            source, edge = domain
            if source in child['clock_port_sources']:
                port, position = child['clock_port_sources'][source]
                bits = instance['connections'].get(port, [])[position:position + 1]
                resolved = clock.resolve(bits, edge)
                return domain_key(resolved)
            return instance['name'] + '.' + source, edge

        result = {}
        for pair, routes in child['routes'].items():
            bound = []
            for route in routes:
                segments = ()
                for segment in route.segments:
                    r = Route(segments=(replace(segment, domain=bind_domain(segment.domain)),))
                    segments = join(Route(segments=segments), r).segments
                bound.append(replace(route, segments=segments,
                    unordered_domains=frozenset(bind_domain(d) for d in route.unordered_domains)))
            result[pair] = coalesce(bound)
        return result

    def bind_instance_clocks(self, module, *, parent, connections, instance_name):
        """Rebind cached symbolic timing after only a parent clock change.

        Data constants, enables and gates intentionally stay module-local.
        The caller supplies actual IR pin connections, never inferred nets.
        """
        shared = self._shared(module)
        instance = dict(name=instance_name, connections=connections)
        bound = self._bind(shared, instance, ClockResolver(self.modules[parent]))
        pairs = {a + '->' + b: summarize(routes) for (a, b), routes in bound.items()}
        for pair in pairs.values():
            scope_domains(pair, parent)
        return dict(module=module, label='parent context not applied', pairs=pairs)

    def _propagate(self, graph, start, deadline):
        condensed, recurrent = classify_sccs(graph)
        mapping = condensed.graph['mapping']
        states = defaultdict(list)
        states[start] = [Route()]
        for component_id in nx.topological_sort(condensed):
            self.check(deadline)
            component = condensed.nodes[component_id]['members']
            entries = [(n, list(states[n])) for n in sorted(component) if states[n]]
            if not entries:
                continue
            cyclic = component in recurrent
            if cyclic:
                internal = graph.subgraph(component).copy()
                for _, _, data in internal.edges(data=True):
                    options = edge_routes(data)
                    data['cost'] = min((r.depth for r in options), default=0)
                transfers = defaultdict(list)
                for entry, values in entries:
                    self.check(deadline)
                    _, paths = nx.single_source_dijkstra(internal, entry, weight='cost')
                    for exit_node, path in paths.items():
                        additions = [Route()]
                        for a, b in zip(path, path[1:]):
                            options = edge_routes(internal[a][b])
                            minimum = min((r.depth for r in options), default=0)
                            additions = coalesce(join(l, r) for l in additions for r in options if r.depth == minimum)
                        # All registers/conditions in a recurrent SCC can
                        # participate in its history even when absent from the
                        # shortest entry/exit traversal.
                        local = [r for _, _, d in internal.edges(data=True) for r in edge_routes(d)]
                        domains = {s.domain for r in local for s in r.segments}
                        gates = frozenset(g for r in local for g in r.gates)
                        enables = frozenset(e for r in local for e in r.enables)
                        terms = frozenset(t for r in local for t in r.terms)
                        for value in values:
                            for addition in additions:
                                segments = list(addition.segments)
                                for domain in (sorted(domains, key=str) if len(domains) == 1 else []):
                                    if not any(s.domain == domain for s in segments):
                                        segments.append(Segment(domain, 0))
                                segments = tuple(replace(s, recurrent=True,
                                    enables=s.enables | frozenset(e for r in local for ds in r.segments
                                                                  if ds.domain == s.domain for e in ds.enables))
                                                 for s in segments)
                                addition = replace(addition, segments=segments, recurrent=True,
                                                   gates=addition.gates | gates, enables=addition.enables | enables,
                                                   terms=addition.terms | terms)
                                if len(domains) > 1:
                                    # An SCC can repeat a domain order without
                                    # bound. Preserve shortest-route segments,
                                    # list other domains without inventing an
                                    # ordered walk or a combined clock claim.
                                    addition = replace(addition, unordered_domains=frozenset(domains),
                                        cuts=addition.cuts + (Cut('cdc', 'recurrent SCC', None,
                                                                 'recurrence spans different timing domains'),))
                                transfers[exit_node].append(join(value, addition))
                for node, values in transfers.items():
                    states[node] = coalesce(values)
            for node in sorted(component):
                states[node] = coalesce(states[node])
                for successor, data in graph[node].items():
                    if mapping[successor] == component_id:
                        continue
                    states[successor] = coalesce(states[successor] +
                        [join(left, right) for left in states[node] for right in edge_routes(data)])
        return states

    def _unsupported(self, model, graph, start, end, prefixes, deadline):
        if not model.cuts:
            return []
        # Reachability closure includes unsupported relations solely to detect
        # dependencies through multiple cuts. It is never used for timing/SCC.
        relation = graph.copy()
        for a, b, _ in model.cuts:
            relation.add_edge(a, b)
        before = nx.descendants(relation, start) | {start}
        after = nx.ancestors(relation, end) | {end}
        result = []
        for a, b, cut in model.cuts:
            self.check(deadline)
            if a not in before or b not in after:
                continue
            heads = prefixes.get(a, [])
            unknown_prefix = not heads
            heads = heads or [Route()]
            tails = self._propagate(graph, b, deadline).get(end, [])
            if not tails:
                # There is another cut before the output; do not fabricate a
                # timed suffix or a finite total through either missing region.
                tails = [Route()]
            for head in heads:
                marker = Cut(cut['via'], cut['element'], None if head.recurrent or unknown_prefix else head.depth, cut['reason'])
                for tail in tails:
                    if tail.segments:
                        tail = replace(tail, segments=(replace(tail.segments[0], boundary=True),) + tail.segments[1:])
                    child = cut.get('route')
                    if child:
                        result.append(join(join(head, child), tail))
                    else:
                        result.append(replace(join(head, tail), cuts=head.cuts + (marker,) + tail.cuts))
        return coalesce(result)

    def _excluded_cuts(self, model, start, end):
        """Local constant evidence only; never infer contradictory aliases."""
        if not model.cuts:
            return []
        relation = model.graph.copy()
        for a, b, _ in model.cuts:
            relation.add_edge(a, b)
        retained = relation.copy()
        retained.remove_edges_from([(a, b) for a, b, d in retained.edges(data=True) if d.get('excluded')])
        before = nx.descendants(relation, start) | {start}
        after = nx.ancestors(relation, end) | {end}
        kept_before = nx.descendants(retained, start) | {start}
        kept_after = nx.ancestors(retained, end) | {end}
        result = []
        for a, b, cut in model.cuts:
            if a not in before or b not in after or (a in kept_before and b in kept_after):
                continue
            contradictions = []
            evidence = []
            prefix_after = nx.ancestors(relation, a) | {a}
            suffix_before = nx.descendants(relation, b) | {b}
            for u, v, data in model.graph.edges(data=True):
                term = data.get('excluded')
                if term and ((u in before and v in prefix_after) or (u in suffix_before and v in after)):
                    contradictions.append(dict(net=term['net'], value=term['value']))
                    evidence.append(term['evidence'])
            if contradictions:
                result.append(dict(via=cut['via'], element=cut['element'], contradiction=contradictions,
                                   evidence=evidence))
        return result

    def analyze(self, module=None):
        key = module or self.design['top']
        shared = self._shared(key)
        pairs = {}
        for (a, b), routes in shared['routes'].items():
            pair = summarize(routes)
            pair['excluded_routes'] = shared['exclusions'].get((a, b), [])
            pair['local_exclusions'] = shared['local_exclusions'].get((a, b), [])
            structural = shared['structural'].get((a, b), [])
            pair['structural_delays'] = (None if any(r.recurrent for r in structural)
                                         else sorted({r.depth for r in structural}))
            if any(r['via'] != 'cdc' for r in pair['unmodeled_routes']):
                pair['structural_delays'] = None
            pair['structural_delays_complete'] = pair['structural_delays'] is not None
            pairs[a + '->' + b] = pair
        module_ir = self.modules[key]
        instances = deepcopy(shared['instances'])
        targets = {i['name']: i['module'] for i in module_ir['instances']}
        for name, instance in instances.items():
            instance['module'] = targets[name]
            instance['shared_analysis_module'] = self._shared(targets[name])['module']
            for pair in instance['pairs'].values():
                scope_domains(pair, key)
        warnings = set(shared['graph'].clock.warnings)
        for port in shared['symbolic_clock_ports']:
            if any(pair.startswith(port + '->') for pair in pairs):
                warnings.add('port used as both clock and data: ' + port)
        return dict(module=key, paramod_identity=key,
            shared_analysis_module=shared['module'], shared_analysis_key=self.shared_analysis_key(key),
            scope=self.design.get('scope', 'full'),
            label='standalone' if self.design.get('scope') == 'standalone' else 'module',
            based_on_revision=module_ir.get('based_on_revision', self.design.get('based_on_revision')),
            current_revision=self.design.get('current_revision'), status=module_ir.get('status', 'fresh'),
            assumptions=['timing assumes reset is deasserted'],
            condition_timing_label='condition timing not analyzed',
            unavailable_in_v1=['stage-indexed conditions', 'loop_lengths', 'clock_groups',
                               'parent condition/enable/alias binding', 'per-fact status'],
            pairs=pairs, outputs=alignment(pairs, shared['graph'].outputs),
            sccs=shared['sccs'], symbolic_clock_ports=shared['symbolic_clock_ports'],
            symbolic_reset_ports=sorted(p['name'] for p in module_ir['ports']
                                       if set(p['bits']) & shared['graph'].reset_bits),
            clock_provenance=shared['graph'].clock_provenance,
            gate_provenance=deepcopy(shared['graph'].absorbed_gates),
            warnings=sorted(warnings),
            memories=memory_facts(module_ir, shared['graph']), instances=instances,
            module_view=dict(binding_dependent_label='depends on clock binding', per_instance_results=True))


def summarize(routes):
    routes = coalesce(routes)
    all_domains = []
    domain_paths = []
    segments_by_path = []
    unmodeled = []
    modeled = []
    for route in routes:
        domains = [s.domain for s in route.segments]
        for domain in domains:
            if domain not in all_domains:
                all_domains.append(domain)
        for domain in sorted(route.unordered_domains, key=str):
            if domain not in all_domains:
                all_domains.append(domain)
        if domains not in domain_paths:
            domain_paths.append(domains)
        cuts = list(route.cuts)
        count = 0
        for i, segment in enumerate(route.segments):
            if segment.domain[1] is None:
                cuts.append(Cut('blackbox', segment.domain[0], count, 'capture edge unavailable'))
            if i and not segment.boundary and segment.domain != route.segments[i - 1].domain:
                previous = route.segments[i - 1].domain
                element = f'{previous[0]}:{previous[1]}→{segment.domain[0]}:{segment.domain[1]}'
                reason = ('different active capture edges' if previous[0] == segment.domain[0]
                          else 'different clock sources')
                cuts.append(Cut('cdc', element, count, reason))
            count += segment.depth
        for cut in cuts:
            entry = dict(via=cut.via, element=cut.element, entry_depth=cut.entry_depth,
                         reason=cut.reason, external_terms=[dict(net=n, value=v) for n, v in sorted(route.terms)])
            if entry not in unmodeled:
                unmodeled.append(entry)
        if not cuts:
            modeled.append(route)
        path = [dict(domain=domain_json(s.domain), first_influence=s.depth,
                     delays=None if s.recurrent else [s.depth], enables=sorted(s.enables),
                     recurrent=s.recurrent) for s in route.segments]
        if path not in segments_by_path:
            segments_by_path.append(path)
    recurrent = any(r.recurrent for r in routes)
    modeled_recurrent = any(r.recurrent for r in modeled)
    modeled_delays = None if modeled_recurrent else sorted({r.depth for r in modeled})
    enables = sorted({e for r in routes for e in r.enables})
    gates = sorted({g for r in routes for g in r.gates})
    reasons = sorted({c['via'] for c in unmodeled})
    if not routes:
        kind, reason = 'none_feasible', 'all routes excluded by module-local constants'
    elif 'memory' in reasons:
        kind, reason = 'unavailable', 'memory write-to-read requires address, enable and collision modeling'
    elif reasons:
        kind, reason = 'unknown', 'CDC' if reasons == ['cdc'] else ', '.join(reasons)
    elif recurrent:
        kind, reason = 'recurrent', None
    elif enables:
        kind, reason = 'conditional', None
    elif len(modeled_delays) > 1:
        kind, reason = 'multi', None
    else:
        kind, reason = 'exact', None
    first = min((r.depth for r in routes), default=None) if not unmodeled else None
    # Keep alternative domain orders explicitly. The convenience segments field
    # is present only for a single order; never concatenate unrelated paths.
    segments = []
    if len(domain_paths) == 1 and segments_by_path:
        for i, domain in enumerate(domain_paths[0]):
            alternatives = [p[i] for p in segments_by_path]
            rec = any(s['recurrent'] for s in alternatives)
            segments.append(dict(domain=domain_json(domain),
                first_influence=min(s['first_influence'] for s in alternatives),
                delays=None if rec else sorted({d for s in alternatives for d in s['delays']}),
                recurrent=rec, enables=sorted({e for s in alternatives for e in s['enables']})))
    result = dict(kind=kind, reason=reason, delays=None if unmodeled or recurrent else modeled_delays,
        structural_delays=None if recurrent or any(r.cuts for r in routes) else sorted({r.depth for r in routes}),
        modeled_delays=modeled_delays, unmodeled_routes=unmodeled, excluded_routes=[], reasons=reasons,
        first_influence=first, history='unbounded' if recurrent else None,
        acyclic_delays=sorted({r.depth for r in modeled if not r.recurrent}),
        recurrent=recurrent, enables=enables, gates=gates, modeled_gates=sorted({g for r in modeled for g in r.gates}),
        gated=bool(gates), conditions=[], condition_timing_label='condition timing not analyzed',
        domains=[domain_json(d) for d in all_domains], domain_paths=[[domain_json(d) for d in p] for p in domain_paths],
        segments=segments, segment_paths=segments_by_path, blackboxes=sorted({c['element'] for c in unmodeled if c['via'] in {'blackbox', 'split'}}),
        unordered_scc_domains=[domain_json(d) for d in sorted({d for r in routes for d in r.unordered_domains}, key=str)],
        fsm_gated=False, assumptions=[], combined_clock_claim=not unmodeled and len(all_domains) <= 1,
        overall_clock_claim=not unmodeled and len(all_domains) <= 1)
    hints = []
    for segment in segments:
        count = ('≥' + str(segment['first_influence']) + '⟲' if segment['recurrent']
                 else ','.join(map(str, segment['delays'])))
        hints.append(segment['domain']['source'] + ' ' + count +
                     (' ' + ', '.join(segment['enables']) if segment['enables'] else ''))
    result['label'] = (reason + ' | ' + ', '.join(hints)) if reason == 'CDC' else kind
    text = ['timing withheld: ' + r['via'] + ' route via ' + r['element'] for r in unmodeled]
    if unmodeled and modeled_delays:
        text.append('modeled: bypass ' + ','.join(map(str, modeled_delays)) + ' clk')
    result['required_text'] = text
    if kind == 'exact' and modeled_delays:
        result['clock_claim'] = str(modeled_delays[0]) + ' clk'
    return result


def alignment(pairs, outputs):
    result = {}
    for output in outputs:
        paths = [p for key, p in pairs.items() if key.split('->', 1)[1] == output]
        if any(p['unmodeled_routes'] for p in paths):
            result[output] = dict(alignment='not_applicable', reason='unmodeled_routes', marker='timing incomplete')
        elif any(p['recurrent'] for p in paths):
            result[output] = dict(alignment='not_applicable', reason='recurrent')
        else:
            retained = [p for p in paths if p['kind'] != 'none_feasible']
            delays = {d for p in retained for d in p['delays'] or []}
            result[output] = dict(alignment=('aligned' if len(delays) == 1 else 'misaligned')
                                 if retained else 'not_applicable')
    return result


def analyze_module(design, module=None, *, timeout=5.0):
    return Analyzer(design, timeout=timeout).analyze(module)


def memory_facts(module, graph):
    result = deepcopy(module.get('memories', []))
    for memory in result:
        memory['write_to_read'] = 'not_modeled'
        memory['clock_domain_note'] = 'storage relation has no clock-domain timing claim'
        memory['read_async'] = all(p['async'] for p in memory['ports'] if p['kind'] == 'read')
        for port in memory['ports']:
            port['clock'] = graph.names.text(port['clock_bits']) if port['clock_bits'] else None
            port['enable'] = graph.names.text(port['enable_bits']) if port['enable_bits'] else None
    return result


def scope_domains(pair, prefix):
    """Qualify instance-view identities without changing cached symbolic facts."""
    def qualify(domain):
        domain['source'] = prefix + '.' + domain['source']
    for domain in pair['domains']:
        qualify(domain)
    for path in pair['domain_paths']:
        for domain in path:
            qualify(domain)
    for segment in pair['segments']:
        qualify(segment['domain'])
    for path in pair['segment_paths']:
        for segment in path:
            qualify(segment['domain'])
