"""P6 hierarchical summaries, bounded v2 refinement and instance context.

The timing engine is P5a's Analyzer: this module supplies memoization and a
condition-carrying route algebra. It never expands child implementations into
the parent graph. Cached graphs are immutable during a propagation operation.
"""
from collections import defaultdict
from copy import deepcopy
from dataclasses import dataclass, fields, replace

import networkx as nx

from .analysis.register_depth import (Analyzer, Route, alignment, coalesce, edge_routes, is_identity,
                                      join, summarize)
from .facts import ResultIdentity, assumptions_hash
from .frontend import digest
from .graph import ClockResolver, record
from .regs import Names


@dataclass(frozen=True)
class IndexedRoute(Route):
    indexed_terms: frozenset = frozenset()  # (canonical net, value, stage | None)
    conditions_complete: bool = True
    constant_exclusions: tuple = ()  # proved parent constant contradictions


ROUTE_FIELDS = tuple(f.name for f in fields(Route))  # IndexedRoute's leading positional fields


def indexed(route):
    if isinstance(route, IndexedRoute):
        return route
    return IndexedRoute(*(getattr(route, name) for name in ROUTE_FIELDS))


def compose(left, right):
    """P5a timing composition plus stage shifting; cuts have no global time."""
    if is_identity(right) or (type(right) is IndexedRoute and right.conditions_complete and
            not right.indexed_terms and not right.constant_exclusions and is_identity(Route(*(
            getattr(right, name) for name in ROUTE_FIELDS)))):
        return indexed(left)  # no time, terms, cuts or exclusions to add
    left, right = indexed(left), indexed(right)
    base = join(left, right)
    if right.indexed_terms:
        domains = {s.domain for s in left.segments + right.segments}
        unresolved = (left.recurrent or left.enables or left.cuts or len(domains) > 1 or
                      any(s.boundary for s in right.segments))
        terms = left.indexed_terms | frozenset((n, v, None if unresolved or o is None else left.depth + o)
                                             for n, v, o in right.indexed_terms)
    else:
        terms = left.indexed_terms
    return IndexedRoute(*(getattr(base, name) for name in ROUTE_FIELDS),
                        indexed_terms=terms,
                        conditions_complete=left.conditions_complete and right.conditions_complete,
                        constant_exclusions=left.constant_exclusions + right.constant_exclusions)


def contradiction(route):
    values = defaultdict(set)
    for net, value, offset in indexed(route).indexed_terms:
        if offset is not None:
            values[net, offset].add(value)
    return [(n, v, o) for (n, o), vs in values.items() if len(vs) > 1 for v in sorted(vs)]


def current_rss():
    """Resident set size in bytes (Linux), or None where unavailable."""
    try:
        with open('/proc/self/statm', 'rb') as handle:
            return int(handle.read().split()[1]) * 4096
    except (OSError, ValueError, IndexError):
        return None


def term_json(terms):
    return [dict(net=n, value=v, offset=o) for n, v, o in sorted(terms, key=str)]


def refine(routes):
    """Derive facts from surviving alternatives; incomplete terms cannot prune."""
    routes = [indexed(r) for r in routes]
    kept, excluded = [], []
    for route in routes:
        bad = contradiction(route) if route.conditions_complete else []
        if bad or route.constant_exclusions:
            excluded.append(dict(depth=route.depth, contradiction=term_json(bad),
                                 evidence=list(route.constant_exclusions)))
        else:
            kept.append(route)
    pair = summarize(kept)
    # P5a merges unindexed annotations. Keep v2 external conjunction alternatives
    # distinct, including unknown stage offsets after a modeling boundary.
    cuts = []
    for route in kept:
        for cut in summarize([route])['unmodeled_routes']:
            cut['external_terms'] = term_json(route.indexed_terms)
            if cut not in cuts:
                cuts.append(cut)
    pair['unmodeled_routes'] = cuts
    complete = all(r.conditions_complete or r.constant_exclusions for r in routes)
    pair.update(conditions=[dict(path_delay=r.depth, terms=term_json(r.indexed_terms),
                                feasible=not bool((r.conditions_complete and contradiction(r)) or r.constant_exclusions),
                                condition_timing='unresolved' if not r.conditions_complete or any(o is None for _, _, o in r.indexed_terms)
                                else 'fixed') for r in routes],
                excluded_paths=excluded, conditions_complete=complete,
                delays_provisional=not complete, kind_provisional=not complete,
                condition_timing_label='indexed literal check' if complete else 'conditions incomplete',
                analysis_incomplete=None if complete else dict(reason='condition exploration incomplete',
                    paths_checked=sum(r.conditions_complete for r in routes),
                    paths_total='≥' + str(len(routes)), budget={}),
                fact_groups={name: dict(status='complete' if name == 'structural' or complete else 'provisional',
                                        reason=None if name == 'structural' or complete else
                                        'condition exploration incomplete', fresh=True)
                             for name in ('structural', 'conditions', 'feasibility', 'kind', 'delays')})
    if pair['unmodeled_routes']:
        pair['fact_groups']['delays'].update(status='unavailable', reason=pair['reason'])
    pair['fact_status'] = {name: value['status'] for name, value in pair['fact_groups'].items()}
    for route in routes:
        if route.constant_exclusions:
            pair['excluded_routes'].extend(dict(via=c.via, element=c.element,
                contradiction=term_json(route.indexed_terms), evidence=list(route.constant_exclusions))
                for c in route.cuts)
    if excluded and not kept:
        pair['reason'] = 'all routes excluded by indexed literals'
    if not complete:
        pair.pop('clock_claim', None)
    return pair


class SummaryAnalyzer(Analyzer):
    """Same P5a transfers, cached once per immutable graph/source.

    v2=False is an exact structural optimization and preserves v1 output.
    v2=True retains literal alternatives until the configured state budget;
    overflow coalesces structural states and marks refinement incomplete.
    """
    def __init__(self, design, *, timeout=5.0, v2=False, condition_limit=128, memory_limit=1536 << 20):
        super().__init__(design, timeout=timeout)
        self.v2 = v2
        self.condition_limit = condition_limit
        if type(condition_limit) is not int or condition_limit < 1:
            raise ValueError('summary:0: condition limit must be a positive integer')
        self.memo = {}
        self.work_counts = defaultdict(int)
        self.contexts = {}
        self.structural = None  # lazily built for condition-budget fallback
        self.memory_limit = memory_limit  # bytes of growth allowed for one v2 attempt
        self._attempt_rss = None
        self._checks = 0
        self.memory_sample_every = 4096
        if self.v2 and self.design.get('config_snapshot', {}).get('clock_groups'):
            self.clock_group_bindings()

    def _once(self, name, key, calculate):
        cache_key = name, key
        if cache_key not in self.memo:
            value = calculate()  # never cache an interrupted computation
            self.memo[cache_key] = value
            self.work_counts[name] += 1
        return self.memo[cache_key]

    def invalidate_graph(self, graph):
        """Query endpoints are added between runs; shared graphs stay immutable."""
        for cache_key in list(self.memo):
            _, key = cache_key
            if key is graph or (isinstance(key, tuple) and any(k is graph for k in key)):
                del self.memo[cache_key]

    def _supported(self, model):
        supported = super()._supported(model)
        if not self.v2:
            return supported
        for a, b, data in list(supported.edges(data=True)):
            if not data.get('routes'):
                continue
            excluded = [r for r in data['routes'] if indexed(r).constant_exclusions or
                        (indexed(r).conditions_complete and contradiction(r))]
            if not excluded:
                continue
            model.graph[a][b]['refined_exclusions'] = [dict(evidence='; '.join(
                indexed(r).constant_exclusions) or 'indexed literal contradiction: ' + str(term_json(contradiction(r))))
                for r in excluded]
            retained = [r for r in data['routes'] if r not in excluded]
            if retained:
                data['routes'] = retained
            else:
                model.graph[a][b]['excluded'] = dict(
                    contradiction=[t for r in excluded for t in term_json(indexed(r).indexed_terms)],
                    evidence='; '.join(item['evidence'] for item in model.graph[a][b]['refined_exclusions']))
                supported.remove_edge(a, b)
        return supported

    def _shared(self, key):
        # A module that exhausted its budget once fails the same way again with
        # the same timeout; do not repeat that work for every caller.
        identity = self.shared_analysis_key(key)
        failed = self.memo.get(('failed', identity))
        if failed:
            raise TimeoutError(failed)
        if self.v2 and identity not in self.cache and self._child_exhausted(key):
            # A child's conditions are already incomplete; the parent's v2 pass
            # cannot complete them and costs the most time and memory. Use the
            # structural pass with the same disclosure.
            return self._structural_shared(key, reason='child condition budget exhausted')
        before = set(self.memo)
        # Children are already analysed (_child_exhausted visits them first),
        # so like the time deadline this budget covers this module's own work.
        outer = self._attempt_rss
        if self.v2:
            self._attempt_rss = current_rss()
        try:
            return super()._shared(key)
        except TimeoutError as error:
            # Drop work cached for the abandoned graph; it is unreachable.
            for stale in set(self.memo) - before:
                if stale[0] != 'failed':
                    del self.memo[stale]
            import gc
            gc.collect()
            if self.v2 and identity not in self.cache:
                try:
                    return self._structural_shared(key)
                except TimeoutError as second:
                    error = second
            self.memo['failed', identity] = str(error)
            raise TimeoutError(str(error)) from None
        finally:
            self._attempt_rss = outer

    def check(self, deadline):
        super().check(deadline)
        # Condition alternatives can grow memory faster than time; the same
        # provisional structural fallback applies. Sampled: /proc reads are slow.
        if self.v2 and self._attempt_rss is not None:
            self._checks += 1
            if self._checks % self.memory_sample_every == 0:
                rss = current_rss()
                if rss is not None and rss - self._attempt_rss > self.memory_limit:
                    raise TimeoutError('module analysis memory budget exhausted')

    def _child_exhausted(self, key):
        for instance in self.modules[key]['instances']:
            if instance['blackbox']:
                continue
            child = self._shared(instance['module'])  # children first, as P5a does
            if child.get('condition_budget'):
                return True
        return False

    def _structural_shared(self, key, reason='condition exploration budget exhausted'):
        """Budget exhausted during condition refinement: publish structural
        timing (P5a algebra, fresh module budget) with conditions incomplete,
        so delays and kinds are provisional rather than unavailable."""
        if self.structural is None:
            # Plain P5a algebra for the whole subtree; children are cheap there.
            self.structural = SummaryAnalyzer(self.design, timeout=self.timeout, v2=False,
                                              condition_limit=self.condition_limit)
        result = dict(self.structural._shared(key))  # never mutate the structural cache
        # Only routes carrying condition annotations lost refinement; a route
        # with no gates, enables or terms has nothing to refine (as _recurrence).
        result['routes'] = {pair: [replace(indexed(r), indexed_terms=frozenset(),
                                           conditions_complete=not (r.gates or r.enables or r.terms or
                                                                    indexed(r).indexed_terms))
                                   for r in routes] for pair, routes in result['routes'].items()}
        self.cache[self.shared_analysis_key(key)] = result
        result['condition_budget'] = dict(reason=reason,
                                          module_seconds=self.timeout,
                                          condition_states_per_node=self.condition_limit)
        self.work_counts['structural_fallback'] += 1
        return result

    def _components(self, graph):
        return self._once('scc', graph, lambda: super(SummaryAnalyzer, self)._components(graph))

    def _internal(self, graph, component):
        return self._once('internal', (graph, frozenset(component)),
                          lambda: super(SummaryAnalyzer, self)._internal(graph, component))

    def _transfers(self, graph, component, entry, deadline):
        return self._once('transfers', (graph, frozenset(component), entry),
                          lambda: super(SummaryAnalyzer, self)._transfers(graph, component, entry, deadline))

    def _propagate(self, graph, start, deadline):
        self.check(deadline)
        return self._once('propagate', (graph, start),
                          lambda: super(SummaryAnalyzer, self)._propagate(graph, start, deadline))

    def _relation(self, model, graph):
        # model may be a SimpleNamespace supplied by QueryEngine (unhashable).
        return self._once('relation', (graph, id(model.cuts)),
                          lambda: super(SummaryAnalyzer, self)._relation(model, graph))

    def _reach(self, graph, node, *, reverse=False):
        return self._once('reach', (graph, node, reverse),
                          lambda: super(SummaryAnalyzer, self)._reach(graph, node, reverse=reverse))

    def _excluded_cuts(self, model, start, end):
        if not model.cuts or not self._once('has_exclusions', model.graph,
                lambda: any(d.get('excluded') for _, _, d in model.graph.edges(data=True))):
            return []
        return super()._excluded_cuts(model, start, end)

    def _join(self, left, right):
        return compose(left, right) if self.v2 else join(left, right)

    def _cut_tail(self, tail):
        tail = super()._cut_tail(tail)
        if self.v2:
            tail = replace(indexed(tail), indexed_terms=frozenset(
                (n, v, None) for n, v, _ in indexed(tail).indexed_terms))
        return tail

    def _edge_routes(self, data):
        routes = edge_routes(data)
        if not self.v2:
            return routes
        missing = (data.get('gates') or data.get('enables')) and not data.get('literal_terms') and not data.get('routes')
        return [replace(indexed(r), indexed_terms=indexed(r).indexed_terms |
                        frozenset(data.get('literal_terms', ())),
                        conditions_complete=indexed(r).conditions_complete and not bool(missing)) for r in routes]

    def _coalesce(self, routes):
        if not self.v2:
            return coalesce(routes)
        # Keep distinct conjunctions, enables and gate sets. Never turn a union
        # of annotations from alternatives into a proved literal conjunction.
        # coalesce() is associative and idempotent, so one fallback over all
        # alternatives equals repeated fallbacks; repeating it per added route
        # was quadratic once a node overflowed.
        unique = {}
        for route in routes:
            route = indexed(route)
            if route.conditions_complete and contradiction(route) and not route.constant_exclusions:
                route = replace(route, constant_exclusions=('indexed literal contradiction: ' +
                    str(term_json(contradiction(route))),))
            unique[route] = route
        if len(unique) > self.condition_limit:
            return self._structural_fallback(unique)
        return list(unique)

    @staticmethod
    def _structural_fallback(routes):
        # Excluded alternatives never re-enter a parent's retained analysis.
        # Keep them separate from unchecked alternatives while dropping only
        # the unenumerated conjunctions, not timing/domain/cut states.
        groups = defaultdict(list)
        for r in routes:
            groups[bool(r.constant_exclusions)].append(r)
        return [replace(indexed(r), indexed_terms=frozenset(), conditions_complete=False)
                for group in groups.values() for r in coalesce(group)]

    def _recurrence(self, route):
        if not self.v2:
            return route
        # P5a SCC transfer is structural shortest influence, not an exhaustive
        # feasible-history proof. Retain that distinction through every parent.
        complete = (indexed(route).conditions_complete and not route.gates and not route.enables and
                    not indexed(route).indexed_terms and not indexed(route).constant_exclusions)
        return replace(indexed(route), indexed_terms=frozenset(),
                       constant_exclusions=(), conditions_complete=complete)

    def summarize(self, routes):
        pair = refine(routes) if self.v2 else summarize(routes)
        if self.v2:
            for info in pair['fact_groups'].values():
                info.update(based_on_revision=self.design.get('based_on_revision'),
                            current_revision=self.design.get('current_revision'))
            if pair['analysis_incomplete']:
                pair['analysis_incomplete']['budget'] = dict(condition_states_per_node=self.condition_limit,
                                                             module_seconds=self.timeout)
        return pair

    def _bind(self, child, instance, clock):
        bound = super()._bind(child, instance, clock)
        if not self.v2:
            return bound
        module = self.modules[instance['module']]
        names = Names(dict(ports={p['name']: p for p in module['ports']}, netnames=module.get('nets', {})))
        bindings = {}
        def plain_bit(bit):
            seen = set()
            while bit not in seen and not isinstance(bit, str):
                seen.add(bit)
                driver = clock.drivers.get(bit)
                if not driver or driver['type'] not in {'$buf', '$_BUF_'}:
                    break
                outputs = [b for p, direction in driver['directions'].items() if direction == 'output'
                           for b in driver['connections'].get(p, [])]
                inputs = driver['connections'].get('A', [])
                if len(inputs) != len(outputs) or bit not in outputs:
                    break
                bit = inputs[outputs.index(bit)]
            return bit
        for port in module['ports']:
            for local, parent in zip(port['bits'], instance['connections'].get(port['name'], [])):
                if not isinstance(local, str):
                    parent = plain_bit(parent)
                    bindings[names.text([local])] = (parent, clock.names.text([parent]))

        def bind_name(name):
            return bindings[name][1] if name in bindings else instance['name'] + '.' + name

        result = {}
        for pair, routes in bound.items():
            output = []
            for route in routes:
                route = indexed(route)
                terms, evidence = set(), list(route.constant_exclusions)
                for n, v, o in route.indexed_terms:
                    if n in bindings and bindings[n][0] in ('0', '1'):
                        if bindings[n][0] != v:
                            src = record(instance.get('src')) or {}
                            evidence.append(f"{n} tied 1'b{bindings[n][0]} at {instance['name']} "
                                            f"({src.get('file', 'source unavailable')}:{src.get('line', 0)})")
                    else:
                        terms.add((bind_name(n), v, o))
                def satisfied(n):
                    return (n in bindings and bindings[n][0] in ('0', '1') and
                            any(tn == n and tv == bindings[n][0] for tn, tv, _ in route.indexed_terms))
                enables = frozenset(bind_name(n) for n in route.enables if not satisfied(n))
                # A low enable cannot be pruned without knowing active polarity;
                # the literal emitted at the register arc supplies that proof.
                output.append(replace(route, indexed_terms=frozenset(terms), enables=enables,
                    constant_exclusions=tuple(evidence),
                    gates=frozenset(bind_name(n) for n in route.gates if not satisfied(n)),
                    segments=tuple(replace(s, enables=frozenset(bind_name(n) for n in s.enables
                        if not satisfied(n))) for s in route.segments),
                    cuts=tuple(replace(c, element=instance['name'] + '.' + c.element) for c in route.cuts
                        if not (c.via == 'cdc' and c.reason == 'recurrence spans different timing domains' and
                                len(route.unordered_domains) == 1 and
                                next(iter(route.unordered_domains))[1] is not None))))
            result[pair] = self._coalesce(output)
        return result

    def analyze(self, module=None):
        result = super().analyze(module)
        if self.v2:
            if (module or self.design['top']) == self.design['top']:
                shared = self._shared(module or self.design['top'])
                for (a, b), routes in shared['routes'].items():
                    previous = result['pairs'][a + '->' + b]
                    pair = self.context_pair(routes)
                    for name in ('structural_delays', 'structural_delays_complete', 'local_exclusions'):
                        pair[name] = previous[name]
                    pair['excluded_routes'] += [r for r in previous['excluded_routes']
                                                if r not in pair['excluded_routes']]
                    result['pairs'][a + '->' + b] = pair
                result['outputs'] = alignment(result['pairs'], shared['graph'].outputs)
            budget = self._shared(module or self.design['top']).get('condition_budget')
            if budget:
                result['condition_budget'] = dict(budget)
                for pair in result['pairs'].values():
                    if pair.get('analysis_incomplete'):
                        pair['analysis_incomplete'].update(reason=budget['reason'])
                        for info in pair.get('fact_groups', {}).values():
                            if info.get('status') == 'provisional':
                                info['reason'] = budget['reason']
            result['unavailable_in_v1'] = []
            result['condition_timing_label'] = 'bounded indexed literal check'
            result['summary_mode'] = 'hierarchical-v2'
            for output, info in result['outputs'].items():
                related = [p for k, p in result['pairs'].items() if k.split('->', 1)[1] == output]
                info['alignment_provisional'] = any(p['delays_provisional'] for p in related)
                info['latency_eligible'] = (not info['alignment_provisional'] and
                    info.get('alignment') == 'aligned' and all(p['kind'] == 'exact' for p in related))
        return result

    def context_pair(self, routes):
        """Apply declared coincident-edge groups only after instance binding."""
        groups = self.design.get('config_snapshot', {}).get('clock_groups', {})
        if not groups:
            return self.summarize(routes)
        membership = self.clock_group_bindings()
        representatives = {}
        for domain, group in membership.items():
            representatives.setdefault(group, domain)
        def bind(domain):
            return representatives[membership[domain]] if domain in membership else domain
        bound = []
        used = set()
        for r in routes:
            for s in r.segments:
                if s.domain in membership:
                    used.add(membership[s.domain])
            segments = ()
            for s in r.segments:
                segments = join(Route(segments=segments), Route(segments=(replace(s, domain=bind(s.domain)),))).segments
            unordered = frozenset(bind(d) for d in r.unordered_domains)
            cuts = tuple(c for c in r.cuts if not (c.via == 'cdc' and
                         c.reason == 'recurrence spans different timing domains' and len(unordered) == 1))
            bound.append(replace(r, segments=segments, unordered_domains=unordered, cuts=cuts))
        pair = self.summarize(bound)
        pair['assumptions'] = ['assumed (clock_groups: ' + g + ')' for g in sorted(used)]
        def annotate(value):
            if isinstance(value, dict):
                if 'source' in value and 'edge' in value:
                    value['group'] = membership.get((value['source'], value['edge']))
                for child in value.values():
                    annotate(child)
            elif isinstance(value, list):
                for child in value:
                    annotate(child)
        annotate(pair)
        return pair

    def clock_group_bindings(self):
        from .cdc import validate_groups
        groups = self.design.get('config_snapshot', {}).get('clock_groups', {})
        key = digest(groups)
        if ('clock_groups', key) in self.memo:
            return self.memo['clock_groups', key]
        top = self.modules[self.design['top']]
        resolver = ClockResolver(top)
        nets = {**top.get('nets', {}), **{p['name']: p for p in top['ports']}}
        available = {n: (lambda edge, bits=s['bits']: tuple(
            resolver.resolve(bits, edge)[k] for k in ('source', 'edge'))) for n, s in nets.items()}
        return self._once('clock_groups', key, lambda: validate_groups(groups, available, 'clock_groups:0'))

    def bind_query_route(self, route, prefix):
        """Apply the same boundary binder to a route in an opened query scope."""
        key, chain = self.design['top'], []
        for name in prefix:
            instance = next(i for i in self.modules[key]['instances'] if i['name'] == name)
            chain.append((key, instance))
            key = instance['module']
        current = self._shared(key)
        routes = {('', ''): [route]}
        for parent, instance in reversed(chain):
            routes = self._bind({**current, 'routes': routes}, instance, ClockResolver(self.modules[parent]))
            current = self._shared(parent)
        return routes['', ''][0]

    def instance_context(self, path, *, scope_mode='full', boundary_root=None):
        """Bind a cached module summary from its boundary up to the design root."""
        top = self.design['top']
        if path != top and not path.startswith(top + '.'):
            raise ValueError('summary:0: instance path must start at ' + top)
        remaining, key, chain = path[len(top):].lstrip('.'), top, []
        while remaining:
            matches = [i for i in self.modules[key]['instances']
                       if remaining == i['name'] or remaining.startswith(i['name'] + '.')]
            if not matches:
                raise ValueError('summary:0: unknown instance ' + path)
            inst = max(matches, key=lambda i: len(i['name']))
            chain.append((key, inst))
            key = inst['module']
            remaining = remaining[len(inst['name']):].lstrip('.')
        root = boundary_root or (top if scope_mode == 'full' else path)
        if scope_mode == 'subtree' and path != root and not path.startswith(root + '.'):
            raise ValueError('summary:0: instance is outside boundary_root ' + root)
        revision = self.modules[key].get('based_on_revision') or self.design['based_on_revision']
        identity = ResultIdentity(path, revision, scope_mode, root,
                                  assumptions_hash(self.design))
        if identity.hash in self.contexts:
            return deepcopy(self.contexts[identity.hash])
        shared = self._shared(key)
        routes = shared['routes']
        current = shared
        notes = []
        locations = [top]
        for _, inst in chain:
            locations.append(locations[-1] + '.' + inst['name'])
        for step in reversed(range(len(chain))):
            parent, inst = chain[step]
            apply_data = (scope_mode == 'full' or (locations[step] == root or
                          locations[step].startswith(root + '.')))
            binder = self._bind if apply_data else lambda child, instance, clock: Analyzer._bind(self, child, instance, clock)
            routes = binder({**current, 'routes': routes}, inst, ClockResolver(self.modules[parent]))
            notes.append(('bound data/clocks ' if apply_data else 'bound clocks only at unconstrained boundary ') +
                         inst['name'] + ' using elaborated parent port bits')
            current = self._shared(parent)
        pairs = {a + '->' + b: (self.context_pair(rs) if scope_mode in {'full', 'subtree'} else self.summarize(rs))
                 for (a, b), rs in routes.items()}
        for (a, b), items in shared.get('local_exclusions', {}).items():
            if a + '->' + b in pairs:
                pairs[a + '->' + b]['local_exclusions'] = deepcopy(items)
        label = 'scope: ' + path
        if scope_mode != 'full':
            label += ', boundary unconstrained; feasibility, enables and kinds may differ in full-design context'
        outputs = alignment(pairs, shared['graph'].outputs)
        for output, info in outputs.items():
            related = [p for k, p in pairs.items() if k.split('->', 1)[1] == output]
            info['alignment_provisional'] = any(p.get('delays_provisional') for p in related)
        stale = any(self.modules[k].get('status', self.design.get('status', 'fresh')) != 'fresh'
                    for k in [key] + [parent for parent, _ in chain])
        based = self.modules[key].get('based_on_revision') or self.design.get('based_on_revision')
        reset_bindings = {}
        for port in self.modules[key]['ports']:
            if set(port['bits']) & shared['graph'].reset_bits:
                reset_bindings[port['name']] = port['name']
        for step in reversed(range(len(chain))):
            parent, inst = chain[step]
            if not (scope_mode == 'full' or locations[step] == root or locations[step].startswith(root + '.')):
                break
            child = self.modules[inst['module']]
            child_names = Names(dict(ports={p['name']: p for p in child['ports']}, netnames=child.get('nets', {})))
            parent_names = ClockResolver(self.modules[parent]).names
            mapping = {child_names.text(p['bits']): parent_names.text(inst['connections'].get(p['name'], []))
                       for p in child['ports']}
            reset_bindings = {n: mapping.get(value, inst['name'] + '.' + value) for n, value in reset_bindings.items()}
        context = dict(identity=identity.to_dict(), module=key, scope_label=label,
            revision=revision, scope_mode=scope_mode, boundary_root=root,
            assumptions_hash=identity.assumptions_hash,
            based_on_revision=based, current_revision=self.design.get('current_revision'),
            stale=stale, changed_files=self.design.get('changed_files', []),
            reset_bindings=reset_bindings,
            clock_bindings={d['source']: d for p in pairs.values() for d in p['domains']},
            boundary_unconstrained=scope_mode != 'full', binding_notes=notes,
            shared_analysis_key=self.shared_analysis_key(key),
            module_analysis_key=self.shared_analysis_key(key),
            bound_summary=dict(pairs=pairs, outputs=outputs),
            bound_terms={k: p.get('conditions', []) for k, p in pairs.items()},
            bound_enables={k: p['enables'] for k, p in pairs.items()},
            fact_groups={k: p.get('fact_groups', {}) for k, p in pairs.items()},
            cdc_entries=[dict(pair=k, **r) for k, p in pairs.items() for r in p['unmodeled_routes'] if r['via'] == 'cdc'],
            latency_eligible={o: not info.get('alignment_provisional') and info['alignment'] == 'aligned' and
                all(p['kind'] == 'exact' for k, p in pairs.items() if k.split('->', 1)[1] == o)
                for o, info in outputs.items()},
            frontend=self.design.get('frontend'), split_results=self.design.get('split_results', []),
            frontend_provenance='design-in-parts' if self.design.get('split_results') else 'single frontend',
            config_snapshot=deepcopy(self.design.get('config_snapshot', {})),
            run_settings_hash=digest({'timeout': self.timeout, 'condition_limit': self.condition_limit}))
        from .config import CATEGORIES
        context['presentation_hash'] = digest({k: v for k, v in context['config_snapshot'].items()
                                               if CATEGORIES.get(k) == 'presentation'})
        self.contexts[identity.hash] = context
        return deepcopy(context)


def collapse_arrays(model, module, analyzer):
    """Presentation grouping of proved identical siblings; no edge mutation."""
    from .blocks import Block
    module = record(module)
    instances = {i['name']: record(i) for i in module.get('instances', [])}
    # A parent feedback SCC can include multiple child instances and the
    # crossbar. Keep those architectural boundaries visible while retaining
    # their SCC participation; timing continues to use the original graph.
    extracted = []
    for block in model.blocks:
        if block.override or block.kind in {'instance', 'blackbox'}:
            continue
        members = [e for e in block.elements if model.elements[e].kind == 'instance']
        for e in members:
            element = model.elements[e]
            name = 'instance:' + element.name
            loops = [[e]] if any(e in c for c in block.recurrences) else []
            extracted.append(Block(name, element.name + ': ' + (element.base or element.module),
                'blackbox' if element.reason else 'instance', 'confirmed', [e], recurrences=loops))
            model.owner[e] = name
        block.elements = [e for e in block.elements if e not in members]
        block.control = [e for e in block.control if e not in members]
        block.recurrences = [[e for e in c if e not in members] for c in block.recurrences]
        block.recurrences = [c for c in block.recurrences if c]
    model.blocks = [b for b in model.blocks if b.elements] + extracted
    groups = defaultdict(list)
    for block in model.blocks:
        if block.override or block.kind != 'instance' or len(block.elements) != 1:
            continue
        element = model.elements[block.elements[0]]
        inst = instances[element.name]
        groups[analyzer.shared_analysis_key(inst['module']), digest(inst['parameters'])].append(block)
    removed, arrays = set(), []
    for blocks in groups.values():
        if len(blocks) < 2:
            continue
        elements = sorted(e for b in blocks for e in b.elements)
        base = model.elements[elements[0]].base or model.elements[elements[0]].module
        array = Block(blocks[0].name, base + ' ×' + str(len(elements)), 'array', 'confirmed', elements,
                      recurrences=[c for b in blocks for c in b.recurrences])
        arrays.append(array)
        removed.update(b.name for b in blocks)
        for e in elements:
            model.owner[e] = array.name
    model.blocks = [b for b in model.blocks if b.name not in removed] + arrays
    order_blocks(model)
    return model


def order_blocks(model):
    from .blocks import _order
    graph = nx.DiGraph()
    graph.add_nodes_from(b.name for b in model.blocks)
    graph.add_edges_from((model.owner[a], model.owner[b]) for a, b in model.edges
                         if a in model.owner and b in model.owner and model.owner[a] != model.owner[b])
    order = _order(graph)
    model.blocks.sort(key=lambda b: order[b.name])


def collapse_crossbars(model, module):
    """Group repeated select cones feeding a named indexed signal family.

    Only combinational mux/logic operators exclusive to those destinations
    join the group. Registers, storage, instances and overrides are boundaries.
    This is a presentation inference from observed net bits, never RTL parsing.
    """
    import re
    from .blocks import Block, MUXES, COMPARE
    families = defaultdict(set)
    allowed = MUXES | COMPARE | {'$shiftx', '$and', '$or', '$not', '$logic_not', '$reduce_or'}
    cells = module.get('cells', {})
    drivers = defaultdict(set)
    for name, cell in cells.items():
        for pin, direction in cell['directions'].items():
            if direction == 'output':
                for bit in cell['connections'].get(pin, []):
                    drivers[bit].add('c:' + name)
    for name, net in module.get('nets', {}).items():
        match = re.fullmatch(r'(.+)\[\d+\]', name)
        if not match or '$' in name:
            continue
        roots = {d for bit in net['bits'] for d in drivers[bit]
                 if d in model.owner and d in model.elements and model.elements[d].kind == 'cell' and
                 model.elements[d].type in MUXES | {'$shiftx'}}
        families[match[1]].update(roots)
    wiring = nx.DiGraph()
    wiring.add_edges_from(model.edges)
    protected = {e for b in model.blocks if b.override for e in b.elements}
    for family, roots in sorted(families.items()):
        if len(roots) < 2:
            continue
        members = set(roots) - protected
        pending = list(members)
        while pending:
            for pred in wiring.predecessors(pending.pop()):
                element = model.elements[pred]
                if pred in members or pred in protected or element.kind != 'cell' or element.type not in allowed:
                    continue
                if all(s in members for s in wiring.successors(pred)):
                    members.add(pred)
                    pending.append(pred)
        if len(members) < 2:
            continue
        name = 'crossbar:' + family
        for block in model.blocks:
            block.elements = [e for e in block.elements if e not in members]
            block.control = [e for e in block.control if e not in members]
            block.recurrences = [[e for e in c if e not in members] for c in block.recurrences]
            block.recurrences = [c for c in block.recurrences if c]
        model.blocks = [b for b in model.blocks if b.elements]
        model.blocks.append(Block(name, family + ' crossbar', 'branch', 'inferred', sorted(members),
                                  operators='select'))
        for e in members:
            model.owner[e] = name
    order_blocks(model)
    return model
