"""Definition/location aggregation, preserving every distinct finding."""
from collections import Counter
import json


def group_warnings(values, modules):
    groups = {}
    separate = []
    for value in values:
        value = dict(value)
        path = value.get('instance_path', '')
        value['instance_paths'] = [path]
        # Crossings and cycles are contextual facts. Keep one entry per actual
        # crossing/component, including distinct clock bindings at the same line.
        if value['kind'] in {'cdc', 'clock_group', 'comb_loop'}:
            separate.append(value)
            continue
        module = modules.get(value.get('module'), {})
        definition = module.get('base_name', value.get('module'))
        value['module_definition'] = definition
        # Without a source line, no location-based equivalence is established.
        identity = (definition, (module.get('src') or {}).get('file'), value['file'], value['line'], value['kind'])
        if value['file'] is None or value['line'] is None:
            identity += (value['message'],)
        detail = {k: v for k, v in value.items() if k not in {'instance_path', 'instance_paths'}}
        group = groups.setdefault(identity, dict(value, findings=[], module_variants=[]))
        group['instance_paths'] = sorted(set(group['instance_paths']) | {path})
        group['module_variants'] = sorted(set(group['module_variants']) | {value.get('module', '')})
        fingerprint = json.dumps(detail, sort_keys=True)
        if not any(json.dumps(item, sort_keys=True) == fingerprint for item in group['findings']):
            group['findings'].append(detail)
        rank = {'info': 0, 'warning': 1, 'error': 2}
        if rank[value['severity']] > rank[group['severity']]:
            group['severity'] = value['severity']
    for group in groups.values():
        group['findings'].sort(key=lambda f: json.dumps(f, sort_keys=True))
        group['message'] = '; '.join(sorted({f['message'] for f in group['findings']}))
        # Singular fields are safe shortcuts only when all constituent findings
        # agree. Otherwise consumers inspect the lossless findings list.
        common = {'kind', 'severity', 'file', 'line', 'message', 'module_definition', 'module',
                  'instance_paths', 'findings', 'module_variants'}
        for key in set().union(*(f.keys() for f in group['findings'])) - common:
            variants = [f.get(key) for f in group['findings']]
            if any(item != variants[0] for item in variants[1:]):
                group.pop(key, None)
        locations = {f.get('location') for f in group['findings']}
        if len(locations) > 1:
            group['location'] = 'approximate (multiple IR origins)'
        group.pop('instance_path', None)
    return sorted([*groups.values(), *separate], key=lambda w: (
        w['file'] or '', w['line'] or 0, w['kind'], w.get('module_definition', w.get('module', '')), w['message']))


def warning_totals(values):
    return dict(total=len(values), by_kind=dict(sorted(Counter(w['kind'] for w in values).items())),
                by_severity=dict(sorted(Counter(w['severity'] for w in values).items())),
                warning_error=sum(w['severity'] in {'warning', 'error'} for w in values))
