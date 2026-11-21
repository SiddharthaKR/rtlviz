"""P14 facts snapshots and conservative, tool-independent comparison API.

Only semantic values enter facts. Locations, frontend bit/cell identifiers,
diagnostics and presentation labels never become RTL changes.
"""
from copy import deepcopy
from dataclasses import asdict, dataclass
import re

from .config import CATEGORIES
from .frontend import digest


@dataclass(frozen=True)
class ResultIdentity:
    instance_path: str
    revision: str
    scope_mode: str
    boundary_root: str
    assumptions_hash: str

    def __post_init__(self):
        if self.scope_mode not in {'full', 'subtree', 'standalone'}:
            raise ValueError('facts:0: invalid scope_mode')
        if any(not isinstance(value, str) or not value for value in asdict(self).values()):
            raise ValueError('facts:0: ResultIdentity requires five nonempty strings')

    def to_dict(self):
        return asdict(self)

    @property
    def hash(self):
        return digest(self.to_dict())


def assumptions_hash(design):
    config = design.get('config_snapshot', {})
    assumptions = {k: config[k] for k, category in CATEGORIES.items()
                   if category == 'assumptions' and config.get(k)}
    request = design.get('semantic_request', {})
    if request.get('standalone_params'):
        assumptions['standalone_params'] = request['standalone_params']
    bus_base = config.get('regmap', {}).get('bus_base')
    if bus_base is not None:
        assumptions['regmap.bus_base'] = bus_base
    return digest(assumptions)


def fact(value, status='complete', reason=None, *, fresh=True):
    return dict(value=deepcopy(value), status=status, reason=reason, fresh=fresh)


def _fresh(snapshot):
    return (snapshot.get('fresh') is True and snapshot.get('based_on_revision') is not None
            and snapshot.get('based_on_revision') == snapshot['identity']['revision']
            and snapshot.get('current_revision') == snapshot.get('based_on_revision'))


def _family(key):
    return {'port': 'ports', 'parameter': 'parameters', 'register': 'registers',
            'path': 'paths'}.get(key.split(':', 1)[0], key.split(':', 1)[0])


def _format(value, key):
    if key.endswith(':delays') and isinstance(value, list):
        return '{' + ','.join(map(str, value)) + '}'
    if key.endswith(':width') and isinstance(value, dict):
        return f'[{value["left"]}:{value["right"]}]'
    if isinstance(value, str):
        return value
    from .analysis.identity import stable
    return stable(value)


def _line(key, before, after, action):
    parts = key.split(':')
    label = ' '.join(parts[1:])
    if parts[0] == 'path':
        label = parts[1] + (' register depth' if parts[-1] == 'delays' else ' ' + parts[-1])
    if parts[0] == 'register' and action in {'added', 'removed'}:
        register = after if action == 'added' else before
        if 'fragments' in register:
            return ('new register ' if action == 'added' else 'removed register ') + label + ' (fragmented inventory)'
        reset_value = register.get('reset_value')
        literal = re.fullmatch(r"\d+'b([01]+)", str(reset_value))
        if literal:
            reset_value = str(int(literal[1], 2))
        return (('new register ' if action == 'added' else 'removed register ') + label +
                f' ({register.get("clock") or "unknown clock"}, '
                f'{register.get("reset_kind", "unknown")} reset {reset_value})')
    return label + ': ' + _format(before, key) + ' → ' + _format(after, key)


def compare_facts(before, after):
    """Compare the same selected instance across compatible snapshot identities.

    Historical freshness is checked against each snapshot's own revision. The
    returned human list lives inside the JSON envelope for the CLI contract.
    This function performs no I/O and is callable by a future MCP layer.
    """
    for key in ('instance_path', 'scope_mode', 'boundary_root', 'assumptions_hash'):
        if before['identity'][key] != after['identity'][key]:
            raise ValueError(f'facts:0: refusing facts diff: {key} differs '
                             f'({before["identity"][key]} vs {after["identity"][key]})')
    result = dict(status='ok', identity=after['identity'], against=before['identity'],
                  scope_mode=after['identity']['scope_mode'], boundary_root=after['identity']['boundary_root'],
                  based_on_revision=after.get('based_on_revision'), current_revision=after.get('current_revision'),
                  stale=not _fresh(after), disclosures=after.get('disclosures', []),
                  changed_files=after.get('changed_files', []),
                  changes=[], refined=[], skipped=[], human=[])
    same_rtl = before['identity']['revision'] == after['identity']['revision']
    for key in sorted(before['facts'].keys() | after['facts'].keys()):
        a, b = before['facts'].get(key), after['facts'].get(key)
        reason = None
        if not _fresh(before) or not _fresh(after):
            reason = 'snapshot stale for its own revision'
        elif any(f is not None and f.get('fresh') is not True for f in (a, b)):
            reason = 'fact stale for its own revision'
        elif (same_rtl and b and b.get('status') == 'complete'
              and (a or before.get('collections', {}).get(_family(key), {})).get('status') == 'provisional'):
            result['refined'].append(dict(fact=key, message='analysis refined'))
            result['human'].append('analysis refined: ' + key)
            continue
        else:
            for side, f, snapshot in (('before', a, before), ('after', b, after)):
                evidence = f if f is not None else snapshot.get('collections', {}).get(_family(key), {})
                if evidence.get('status') != 'complete' or evidence.get('fresh') is not True:
                    reason = side + ': ' + (evidence.get('reason') or evidence.get('status') or 'unavailable category')
                    break
        if reason:
            result['skipped'].append(dict(fact=key, reason=reason))
            continue
        av, bv = a['value'] if a else None, b['value'] if b else None
        if av != bv or (a is None) != (b is None):
            # Values changing within one semantic identity cannot be RTL edits.
            if same_rtl:
                result['skipped'].append(dict(fact=key, reason='value differs without a semantic revision change'))
                continue
            action = 'added' if a is None else 'removed' if b is None else 'changed'
            result['changes'].append(dict(fact=key, action=action, before=av, after=bv))
            result['human'].append(_line(key, av, bv, action))
    for category in sorted(before.get('collections', {}).keys() | after.get('collections', {}).keys()):
        if (same_rtl and _fresh(before) and _fresh(after)
                and before.get('collections', {}).get(category, {}).get('status') == 'provisional'
                and after.get('collections', {}).get(category, {}).get('status') == 'complete'):
            result['refined'].append(dict(fact=category, message='analysis refined'))
            result['human'].append('analysis refined: ' + category)
            continue
        for side, snapshot in (('before', before), ('after', after)):
            evidence = snapshot.get('collections', {}).get(category, {})
            if evidence.get('status') != 'complete':
                result['skipped'].append(dict(fact=category, reason=side + ': ' +
                    (evidence.get('reason') or evidence.get('status') or 'unavailable category')))
    return result


class _ContextClock:
    """Trace existing ClockResolver results through exact ancestor pin bindings."""
    def __init__(self, module, path, parent=None, connections=None):
        from .graph import ClockResolver
        self.local = ClockResolver(module)
        self.path, self.parent, self.connections = path, parent, connections or {}

    def resolve(self, bits, edge):
        domain = self.local.resolve(bits, edge)
        port = self.local.port_sources.get(domain['source'])
        if port and self.parent:
            name, position = port
            return self.parent.resolve(self.connections.get(name, [])[position:position + 1], domain['edge'])
        return {**domain, 'source': self.path + '.' + domain['source']}


def build_snapshots(design, analyzer=None):
    """Extract accepted phase facts; never infer missing connectivity or timing.

    Instance results rebind shared routes through actual ancestor clock pins.
    Parent feasibility remains unavailable in the accepted engine; affected
    gated/conditional instance claims are provisional, with an explicit reason.
    """
    from .analysis.register_depth import Analyzer, alignment, summarize
    analyzer = analyzer or Analyzer(design, timeout=30.0)
    modules = design['modules']
    scope = design.get('scope_mode', design.get('scope', 'full'))
    boundary = design.get('boundary_root', design['top'])
    assumptions = assumptions_hash(design)
    snapshots = []

    manifest = design.get('input_manifest', {})
    owned = {p for m in modules.values() for p in m.get('elaboration_inputs', [])}
    shared_inputs = set(manifest) - owned

    def dependencies(key, seen=frozenset()):
        if key in seen:
            return set()
        module = modules[key]
        result = set(module.get('elaboration_inputs', [])) & manifest.keys()
        for child in module.get('instances', []):
            if child['module'] in modules:
                result |= dependencies(child['module'], seen | {key})
        return result

    def visit(key, path, parent_clock=None, instance=None, ancestors=()):
        if key in ancestors:
            raise ValueError(f'facts:0: recursive hierarchy at {path}')
        module = modules[key]
        based = module.get('based_on_revision') or design.get('based_on_revision')
        current = module.get('current_revision') or design.get('current_revision')
        revision = based or current
        fresh = module.get('status', design.get('status')) == 'fresh' and based == current and based is not None
        identity = ResultIdentity(path, revision, scope, boundary, assumptions)
        facts, collections = {}, {}
        available = not module.get('blackbox') and bool(based)
        for category in ('ports', 'parameters', 'registers'):
            collections[category] = fact(True, 'complete' if available else 'unavailable',
                                         None if available else 'blackbox or no successful inventory')
        if not module.get('ports') and (module.get('blackbox') or (instance or {}).get('blackbox')):
            # Invocation pin names are known, but connections/placeholder
            # signatures establish neither an interface width nor a direction.
            names = set((instance or {}).get('connections', {}))
            names.update(design.get('unresolved_modules', {}).get(key, {}).get('ports', {}))
            reason = (instance or {}).get('reason') or 'blackbox interface declarations unavailable'
            collections['ports'] = fact(None, 'unavailable', reason)
            for name in sorted(names):
                for field in ('width', 'direction', 'signed'):
                    facts[f'port:{name}:{field}'] = fact(None, 'unavailable', reason)
        for port in module.get('ports', []):
            for field in ('direction', 'signed'):
                value = port.get(field)
                facts[f'port:{port["name"]}:{field}'] = fact(value,
                    'complete' if value is not None else 'unavailable',
                    None if value is not None else 'port fact unavailable')
            facts[f'port:{port["name"]}:width'] = fact({k: port.get(k) for k in ('left', 'right')},
                'complete' if all(port.get(k) is not None for k in ('left', 'right')) else 'unavailable')
        for name, value in module.get('parameters', {}).items():
            facts['parameter:' + name] = fact(value)
        clock = _ContextClock(module, path, parent_clock, (instance or {}).get('connections'))
        # A source register can span multiple flop cells. Use stable q names,
        # merging identical fragments rather than frontend-generated cell IDs.
        grouped = {}
        for register in module.get('registers', []):
            value = {k: register.get(k) for k in ('width', 'clock', 'edge', 'reset_kind',
                'reset_net', 'reset_value', 'reset_active', 'enable', 'enable_active', 'enabled')}
            if instance:
                clock_bits = module.get('cells', {}).get(register['id'], {}).get('connections', {}).get('CLK', [])
                bound_clock = clock.resolve(clock_bits, register.get('edge'))
                value.update(clock=bound_clock['source'], edge=bound_clock['edge'])
            grouped.setdefault(register['q'], []).append(value)
        for name, values in grouped.items():
            known = all(v.get('clock') is not None and v.get('edge') is not None
                        and v.get('width') is not None
                        and (v.get('reset_kind') == 'none' or all(v.get(k) is not None for k in
                            ('reset_kind', 'reset_value', 'reset_net', 'reset_active')))
                        and (not v.get('enabled') or all(v.get(k) is not None for k in
                            ('enable', 'enable_active'))) for v in values)
            facts['register:' + name] = fact(values[0] if len(values) == 1 else
                dict(fragments=sorted(values, key=digest)), 'complete' if known else 'unavailable',
                None if known else 'register clock/reset/enable details unavailable')
        analysis = None
        reason = 'no successful connectivity inventory'
        if available and module.get('connectivity_available'):
            try:
                analysis = analyzer.analyze(key)
                if instance:
                    shared = analyzer._shared(key)
                    bound = analyzer._bind(shared, {**instance, 'name': path}, parent_clock)
                    pairs = {a + '->' + b: summarize(routes) for (a, b), routes in bound.items()}
                    analysis = {**analysis, 'pairs': pairs,
                                'outputs': alignment(pairs, shared['graph'].outputs)}
            except Exception as exc:
                # Inventory generation is valid even when the optional timing
                # engine rejects an unsupported/unknown connectivity boundary.
                analysis = None
                reason = ('analysis incomplete: ' if isinstance(exc, (TimeoutError, RecursionError))
                          else 'analysis unavailable: ') + str(exc)
        collections['paths'] = fact(True if analysis else None,
            'complete' if analysis else 'provisional' if reason.startswith('analysis incomplete:') else 'unavailable',
            None if analysis else reason)
        collections['alignment'] = deepcopy(collections['paths'])
        if analysis:
            for pair_name, pair in analysis['pairs'].items():
                contextual = bool(instance and (pair.get('gated') or pair.get('enables')))
                provisional = bool(pair.get('delays_provisional') or pair.get('kind_provisional')
                                   or pair.get('analysis_incomplete') or contextual)
                reason = ('parent condition/enable/alias binding not implemented by accepted analyzer'
                          if contextual else 'analysis incomplete') if provisional else pair.get('reason')
                for field in ('delays', 'kind'):
                    status = pair.get('fact_status', {}).get(field, 'provisional' if provisional else 'complete')
                    if field == 'delays' and pair.get('kind') in {'unknown', 'unavailable'}:
                        status = 'unavailable'
                    facts[f'path:{pair_name}:{field}'] = fact(pair.get(field), status, reason)
            for output, value in analysis['outputs'].items():
                output_incomplete = value.get('alignment_provisional') or any(p.get('delays_provisional')
                    or p.get('kind_provisional') or p.get('analysis_incomplete')
                    or (instance and (p.get('gated') or p.get('enables')))
                    for n, p in analysis['pairs'].items() if n.split('->', 1)[1] == output)
                facts['alignment:' + output] = fact(value.get('alignment'),
                    'provisional' if output_incomplete else 'complete',
                    'analysis incomplete' if output_incomplete else value.get('reason'))
        fsm = design.get('fsm_analysis', {}).get('modules', {}).get(key)
        collections['fsm'] = fact(True if fsm is not None else None,
            'complete' if fsm is not None else 'unavailable', None if fsm is not None else 'FSM analysis not requested')
        for machine in (fsm or {}).get('machines', []):
            for timing in machine.get('timing', []):
                name = str(machine.get('state_register', machine.get('name'))) + ':' + timing['source'] + '->' + timing['target']
                facts['fsm:' + name] = fact({k: timing[k] for k in ('clocks', 'symbolic_terms', 'inferred') if k in timing},
                    'complete' if timing.get('clocks') is not None else 'unavailable', timing.get('reason'))
        local_map = design.get('register_map', {}).get('modules', {}).get(key)
        collections['regmap'] = fact(True if local_map is not None else None,
            'complete' if local_map is not None else 'unavailable', None if local_map is not None else 'register map not requested')
        if local_map is not None:
            if local_map.get('disclosures'):
                collections['regmap'] = fact(None, 'provisional', '; '.join(local_map['disclosures']))
            entries_by_name = {}
            for entry in local_map.get('entries', []):
                entries_by_name.setdefault(str(entry.get('name', 'entry')), []).append(entry)
            for entry_name, entries in sorted(entries_by_name.items()):
                for index, entry in enumerate(sorted(entries, key=lambda e: (e.get('offset', 0), digest(semantic_record(e))))):
                    name = entry_name + (f'[{index}]' if len(entries) > 1 else '')
                    value = semantic_record(entry)
                    facts['regmap:' + name] = fact(value, entry.get('status', 'complete'), entry.get('reason'))
            composed = [e for e in design.get('register_map', {}).get('entries', []) if e.get('instance') == path]
            for index, entry in enumerate(composed):
                name = str(entry.get('name', 'entry')) + ':' + str(entry.get('local_offset', index))
                fields = ('address', 'address_mask', 'access', 'write_address', 'write_address_mask',
                          'read_address', 'read_address_mask', 'rtl_offset', 'bus_base')
                value = {k: entry[k] for k in fields if k in entry}
                facts['regmap:' + name + ':composed'] = fact(value,
                    'complete' if entry.get('address') is not None else 'unavailable', entry.get('address_reason'))
        snapshots.append(dict(version=1, identity=identity.to_dict(), module=key,
            based_on_revision=based, current_revision=current, fresh=fresh,
            changed_files=module.get('changed_files', design.get('changed_files', [])),
            facts=facts, collections=collections,
            input_manifest={p: manifest[p] for p in sorted(dependencies(key) | shared_inputs |
                {p for ancestor in ancestors for p in modules[ancestor].get('elaboration_inputs', [])
                 if p in manifest})},
            frontend=design.get('frontend'), split_results=design.get('split_results', []),
            disclosures=['timing assumes reset deasserted', 'module-local feasibility; parent context not applied'],
            git_commit=None))
        for child in module.get('instances', []):
            if child['module'] in modules:
                visit(child['module'], path + '.' + child['name'], clock, child, (*ancestors, key))

    visit(design['top'], boundary)
    # Split children are independent analyses, never substituted at parent cuts.
    for split in design.get('split_results', []):
        child = split['child_key']
        if child in modules and not any(s['module'] == child for s in snapshots):
            independent = deepcopy(design)
            independent.update(top=child, scope='standalone', scope_mode='standalone', boundary_root=child, split_results=[])
            snapshots.extend(build_snapshots(independent, analyzer))
    return snapshots


def semantic_record(value):
    """Discard volatile source/front-end/provenance fields in register-map values."""
    ignored = {'src', 'source', 'sources', 'label_src', 'provenance', 'reason', 'status', 'disclosures',
               'cell', 'cell_id', 'q_bits', 'bits_raw', 'semantic_hash', 'address_bits', 'address_indices',
               'evidence', 'hierarchy_evidence', 'inference', 'confidence', 'address_status',
               'address_reason', 'write_address_reason', 'read_address_reason'}
    if isinstance(value, dict):
        return {k: semantic_record(v) for k, v in value.items() if k not in ignored}
    if isinstance(value, list):
        return [semantic_record(v) for v in value]
    return value
