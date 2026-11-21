"""Instance-specific register bus regions; read/write evidence stays separate."""
from .regmap import ADDRESS, READ_DATA, READ_ENABLE, WRITE_ENABLE, Decode, constant, merge
from .regmap_select import read_branches
from .regmap_read import response_branches


def compose(modules, maps, top, skipped):
    entries, disclosures = [], []

    def has_slave(key, seen=frozenset()):
        if key in seen or key not in maps:
            return False
        if any(p['direction'] == 'input' and ADDRESS.fullmatch(p['name']) for p in modules[key]['ports']):
            return True
        return any(has_slave(i['module'], seen | {key}) for i in modules[key].get('instances', []))

    def convert(terms, mapping):
        return {mapping[b]: v for b, v in terms.items()
                if mapping.get(b) is not None and not isinstance(mapping[b], str)}

    def read_routes(d, path, known=None):
        routes, seen = [], set()
        known = known or {}
        candidates = [p['bits'] for p in d.m['ports'] if p['direction'] == 'output' and READ_DATA.fullmatch(p['name'])]
        for inst in d.m.get('instances', []):
            for port in modules.get(inst['module'], {}).get('ports', []):
                if port['direction'] == 'input' and READ_DATA.fullmatch(port['name']):
                    connected = inst['connections'].get(port['name'], [])
                    if connected:
                        candidates.append(connected)
        if not candidates:
            candidates = [n['bits'] for name, n in d.m.get('nets', {}).items() if READ_DATA.fullmatch(name)]
        for bits in candidates:
            if tuple(bits) in seen:
                continue
            seen.add(tuple(bits))
            storage = [e['q_bits'] for e in maps.get(d.m['name'], {}).get('entries', [])
                       if e['access'] != 'RO']
            routes.extend(response_branches(d, bits, known=known, storage=storage,
                                            walk=lambda data, terms: read_branches(d, data, terms),
                                            allow_read_strobe=True))
            d.assumptions = {}
        return routes

    def matching_regions(routes, data, mapping, region):
        choices = []
        for bits, predicates, _ in routes:
            for connected in data:
                if connected and len(bits) >= len(connected) and bits[:len(connected)] == connected and all(b == '0' for b in bits[len(connected):]):
                    candidate = merge(region, convert(predicates, mapping))
                    if candidate is not None:
                        choices.append(candidate)
        return choices

    def address(entry, mapping, context, root, path):
        if context['terms'] is None:
            return None, None, '; '.join(context['issues'])
        terms = dict(context['terms'])
        for bit, index in zip(entry['address_bits'], entry['address_indices']):
            if not entry['address_mask'] & (1 << index):
                continue
            target = bit if isinstance(bit, str) else mapping.get(bit)
            value = (entry['offset'] >> index) & 1
            if target is None:
                return None, None, f"{path}: {entry['address_bus']}[{index}] has no evidenced root address binding"
            if isinstance(target, str):
                if target not in ('0', '1') or int(target) != value:
                    return None, None, f"{path}: {entry['address_bus']}[{index}] contradicts its constant binding"
            else:
                terms = merge(terms, {target: value})
                if terms is None:
                    return None, None, f'{path}: local offset contradicts a parent address select'
        if root is None:
            return None, None, f'{path}: root address bus unavailable'
        for parent_key, child_path, data, parent_mapping in context.get('pending_reads', []):
            known = {b: terms[target] for b, target in parent_mapping.items()
                     if not isinstance(target, str) and target in terms}
            parent_decode = Decode(modules[parent_key])
            choices = matching_regions(read_routes(parent_decode, child_path, known), data, parent_mapping, {})
            choices = [c for c in choices if merge(terms, c) is not None]
            if not choices or any(c != choices[0] for c in choices):
                return None, None, f'{child_path}: parent read-data selection unresolved under local offset {entry["offset"]:#x}; address bits {entry["address_bus"]}'
            terms = merge(terms, choices[0])
        value = mask = 0
        for bit, index in zip(root['bits'], root['indices']):
            if bit in terms or bit in ('0', '1'):
                mask |= 1 << index
                value |= (terms[bit] if bit in terms else int(bit)) << index
        return (value, mask, None) if mask else (None, None, f'{path}: no resolved root address bits')

    def walk(key, path, mapping, contexts, root, ancestors):
        if key in ancestors or key not in maps:
            return
        d = Decode(modules[key])
        for entry in maps[key]['entries']:
            values = {}
            for kind, accesses in (('write', ('WO', 'R/W')), ('read', ('RO', 'R/W'))):
                if entry['access'] in accesses:
                    values[kind] = address(entry, mapping, contexts[kind], root, path)
            kind = 'write' if 'write' in values else 'read'
            if values[kind][0] is None and values.get('read', (None,))[0] is not None:
                kind = 'read'
            value, mask, reason = values[kind]
            access = 'WO' if kind == 'write' else 'RO'
            if 'write' in values and 'read' in values:
                w, wm, _ = values['write']
                r, rm, _ = values['read']
                if w is not None and r is not None and wm & rm == rm and w & rm == r:
                    access = 'R/W'
            full = sum(1 << i for i in root['indices']) if root else 0
            row = {k: v for k, v in entry.items() if k not in ('address_bits', 'address_indices', 'q_bits')}
            row.update(module=key, instance=path, local_offset=entry['offset'], local_access=entry['access'],
                       access=access, address=value, address_mask=mask, address_access=kind,
                       address_status='unresolved' if value is None else 'resolved' if mask == full else 'partial',
                       address_reason=reason or (None if mask == full else 'undecoded root address bits; aliases retained'),
                       root_bus=root['name'] if root else None,
                       hierarchy_evidence={k: contexts[k]['evidence'] for k in values})
            for mode, (a, m, failure) in values.items():
                row[mode+'_address'], row[mode+'_address_mask'], row[mode+'_address_reason'] = a, m, failure
            entries.append(row)
        routes = read_routes(d, path)
        for inst in modules[key].get('instances', []):
            child_key, child_path = inst['module'], path + '.' + inst['name']
            if child_key in skipped:
                continue
            if child_key not in maps or inst.get('blackbox'):
                disclosures.append(f'{child_path}: blackbox/split boundary; address composition unavailable')
                continue
            if not has_slave(child_key):
                continue
            child = modules[child_key]
            bindings = {}
            for port in child['ports']:
                connected = inst['connections'].get(port['name'], [])
                if len(connected) == len(port['bits']):
                    for cb, pb in zip(port['bits'], connected):
                        if not isinstance(cb, str):
                            bindings[cb] = pb if isinstance(pb, str) else mapping.get(pb)
            next_contexts = {}
            for kind, convention in (('write', WRITE_ENABLE), ('read', READ_ENABLE)):
                parent = contexts[kind]
                issues, evidence = list(parent['issues']), list(parent['evidence'])
                pending_reads = list(parent.get('pending_reads', []))
                region, controls = {}, [p for p in child['ports'] if p['direction'] == 'input' and convention.fullmatch(p['name'])]
                failure = None
                if len(controls) != 1:
                    failure = f'{child_path}: {kind} enable interface unavailable or ambiguous'
                else:
                    port = controls[0]
                    connected = inst['connections'].get(port['name'], [])
                    terms = d.condition(connected)
                    known = {b for p in d.m['ports'] if p['direction'] == 'input' for b in p['bits']}
                    known |= {b for reg in d.m.get('registers', []) for b in reg['q_bits']}
                    # PS interfaces can expose opaque scalar bus controls even
                    # when their internal driver directions are unavailable.
                    # Their literal values qualify a transaction; they do not
                    # supply any address bits or a guessed base region.
                    known |= {b for _, bits in d.strobes + d.read_strobes for b in bits}
                    if terms is None or any(b not in mapping and b not in known and b not in d.drivers for b in terms):
                        buses = ', '.join(a['name']+'['+str(max(a['indices']))+':'+str(min(a['indices']))+']' for a in d.addresses)
                        failure = f"{child_path}: cannot resolve parent {kind} select {port['name']}={d.names.text(connected)} against {buses or 'no parent address bus'}"
                    else:
                        region = convert(terms, mapping)
                        evidence.append(dict(instance=child_path, via=port['name'],
                            terms=[dict(signal=d.names.text([b]), value=v) for b, v in terms.items()]))
                if kind == 'read' and failure is None:
                    data = [inst['connections'].get(p['name'], []) for p in child['ports']
                            if p['direction'] == 'output' and READ_DATA.fullmatch(p['name'])]
                    choices = matching_regions(routes, data, mapping, region)
                    if not choices:
                        # A default mux arm may exclude a few module-local
                        # control offsets. Recheck it under each child's exact
                        # register offset, rather than guessing or dropping it.
                        pending_reads.append((key, child_path, data, dict(mapping)))
                        evidence.append(dict(instance=child_path, via='parent read mux checked under each register offset'))
                    elif any(choice != choices[0] for choice in choices):
                        failure = f'{child_path}: multiple parent read-data address regions; no single address claimed'
                    else:
                        region = choices[0]
                        evidence.append(dict(instance=child_path, via='parent read-data mux', region=region))
                combined = merge(parent['terms'], region) if failure is None else None
                if failure:
                    issues.append(failure)
                    disclosures.append(failure)
                elif combined is None and parent['terms'] is not None:
                    issues.append(f'{child_path}: contradictory {kind} address regions')
                next_contexts[kind] = dict(terms=combined, issues=issues, evidence=evidence, pending_reads=pending_reads)
            walk(child_key, child_path, bindings, next_contexts, root, ancestors | {key})

    if top in maps:
        d = Decode(modules[top])
        root = d.addresses[0] if d.addresses else None
        mapping = {b: b for b in root['bits'] if not isinstance(b, str)} if root else {}
        contexts = {k: dict(terms={}, issues=[], evidence=[]) for k in ('read', 'write')}
        walk(top, top, mapping, contexts, root, set())
    return entries, disclosures
