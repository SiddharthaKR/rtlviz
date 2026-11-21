"""Dense fact projection; no RTL parsing or timing derivation here."""
import json


def value(item):
    if isinstance(item, dict):
        if 'file' in item and 'line' in item and set(item) <= {'file', 'line', 'col', 'column'}:
            return f'{item["file"]}:{item["line"]}'
        converted = {k: value(v) for k, v in item.items()}
        if item.get('file') is not None and item.get('line') is not None:
            converted['location'] = f'{item["file"]}:{item["line"]}'
        return converted
    if isinstance(item, (list, tuple)):
        return [value(v) for v in item]
    return item


def dense(item):
    return json.dumps(value(item), ensure_ascii=False, separators=(',', ':'), default=str)


def compact(facts):
    """Render the supplied JSON facts, retaining qualifications beside claims."""
    lines = ['TIMING all timing assumes reset is deasserted',
             'REV ' + ' '.join(f'{k}={dense(facts.get(k, default))}' for k, default in
                 [('stale', False), ('based_on_revision', None), ('current_revision', None)]),
             'CHANGED_FILES count=' + str(len(facts.get('changed_files', []))),
             'SCOPE ' + dense({k: facts[k] for k in ('scope', 'scope_mode', 'boundary_root', 'frontend') if k in facts})]
    if facts.get('error') or facts.get('status') == 'error':
        lines.append(f'ERROR {facts.get("file", "request")}:{facts.get("line", 0)} ' + str(facts.get('message', 'tool error'))[:300].replace('\n', ' '))
    if facts.get('split_results'):
        lines.append('NOTE design-in-parts frontend provenance; split boundaries are opaque')
    for path in facts.get('changed_files', []):
        lines.append('CHANGED_FILE ' + dense(path))
    for key in ('disclosures', 'assumptions', 'notes'):
        for note in facts.get(key, []):
            lines.append('NOTE ' + str(note).replace('\n', ' '))
    if facts.get('error') or facts.get('status') == 'error':
        lines.append('ERROR ' + dense({k: facts[k] for k in
            ('message', 'file', 'line', 'stage', 'stale_reason') if k in facts}))
    # Risk disclosures precede long inventories and therefore survive the
    # transport cap even when detailed path/node evidence is omitted.
    for name, pair in facts.get('pairs', {}).items():
        risks = {k: pair[k] for k in ('kind', 'reason', 'reasons', 'unmodeled_routes',
            'assumptions', 'analysis_incomplete', 'fact_status', 'fact_groups',
            'kind_provisional', 'delays_provisional', 'gates', 'conditions', 'enables') if pair.get(k)}
        if risks:
            lines.append('QUALIFICATION ' + name + ' ' + dense(risks))
        if pair.get('unmodeled_routes') and pair.get('modeled_first_influence') is not None:
            vias = sorted({r['via'] for r in pair['unmodeled_routes']})
            delays = pair.get('modeled_delays')
            lines.append('MODELED ' + name + ' modeled routes only: first influence '
                         f"{pair['modeled_first_influence']} clk" +
                         (f', delays {dense(delays)}' if delays else ', recurrent' if pair.get('recurrent') else '') +
                         '; overall timing withheld because of unmodeled ' + '/'.join(vias) + ' route(s)')
        if pair.get('recurrent') or pair.get('kind') == 'recurrent':
            influence = pair.get('first_influence')
            lines.append('RECURRENCE ' + name + ' ' +
                (f'first influence {influence} clk' if influence is not None else 'first influence unavailable; no combined clock claim') +
                '; unbounded history; no bounded delay set')
    for name, pair in facts.get('pairs', {}).items():
        lines.append('PATH ' + name.replace('->', ' -> ') + ' ' +
                     ' '.join(f'{k}={dense(v)}' for k, v in pair.items()))
    for name, output in facts.get('outputs', {}).items():
        lines.append('ALIGN ' + name + ' ' + dense(output))
    modules = facts.get('modules', {})
    for name, module in modules.items():
        lines.append('MODULE ' + name + ' ' + dense({k: module[k] for k in
            ('src', 'parameters', 'status', 'based_on_revision', 'current_revision', 'changed_files') if k in module}))
        for key, tag in [('ports', 'PORT'), ('registers', 'REG'), ('instances', 'INSTANCE')]:
            for item in module.get(key, []):
                lines.append(tag + ' ' + dense(item))
        if 'machines' in module:  # P13 facts are already analyzed.
            for item in module['machines']:
                lines.append('FSM ' + dense({k: v for k, v in item.items() if k not in
                    {'states', 'transitions', 'display_transitions', 'timing', 'outputs', 'warnings'}}))
                for state, info in item.get('states', {}).items():
                    lines.append('STATE ' + state + ' ' + dense(info))
                for transition in item.get('display_transitions', item.get('transitions', [])) or []:
                    lines.append('TRANSITION ' + dense(transition))
                for timing in item.get('timing', []):
                    lines.append('FSM_TIMING ' + dense(timing))
                for output, info in item.get('outputs', {}).items():
                    lines.append('FSM_OUTPUT ' + output + ' ' + dense(info))
                for warning in item.get('warnings', []):
                    lines.append('WARN ' + dense(warning))
            for item in module.get('counters', []):
                lines.append('COUNTER ' + dense(item))
        for entry in module.get('entries', []):
            lines.append('REGMAP ' + name + ' ' + dense(entry))
        for note in module.get('disclosures', []):
            lines.append('NOTE ' + name + ' ' + str(note))
        for warning in module.get('warnings', []):
            lines.append('WARN ' + name + ' ' + dense(warning))
    for key, tag in [('ports', 'PORT'), ('blocks', 'BLOCK'), ('drivers', 'DRIVER'), ('edges', 'EDGE'),
                     ('nodes', 'NODE'), ('entries', 'REGMAP'), ('warnings', 'WARN'),
                     ('diagnostics', 'LINT')]:
        items = facts.get(key, [])
        if isinstance(items, list):
            if key == 'nodes':
                # Anonymous frontend cells ($add/$mux pins) are noise for an
                # agent; registers and named nets carry the facts.
                kept = [i for i in items if not (isinstance(i, dict) and str(i.get('name', '')).startswith('$')
                                                 and not i.get('register'))]
                if len(kept) < len(items):
                    lines.append(f'NODES omitted={len(items) - len(kept)} anonymous combinational cell pins '
                                 '(use the CLI JSON for every node)')
                items = kept
            lines.extend(tag + ' ' + dense(item) for item in items)
    # Preserve additional evidence (including future per-fact statuses) without
    # teaching the renderer new analysis rules for every accepted phase.
    handled = {'pairs', 'outputs', 'modules', 'ports', 'blocks', 'edges', 'nodes',
               'entries', 'warnings', 'diagnostics', 'disclosures', 'assumptions', 'notes', 'drivers',
               'stale', 'based_on_revision', 'current_revision', 'changed_files',
               'scope', 'scope_mode', 'boundary_root', 'frontend', 'split_results', 'compact'}
    for key, item in facts.items():
        if key not in handled and key not in {'config_snapshot', 'primary', 'pages', 'input_manifest'}:
            lines.append(key.upper() + ' ' + dense(item))
    return '\n'.join(lines)


def page_text(text, offset=0, limit=8000):
    """Line-based paging over the full compact text: page starting at line
    `offset`, capped like cap_text, with the next offset when more remains."""
    lines = text.split('\n')
    if offset < 0 or (offset and offset >= len(lines)):
        raise ValueError(f'request:0: offset {offset} outside 0..{len(lines) - 1}')
    rest = lines[offset:]
    out, size = [], 0
    for line in rest:
        if out and size + len(line) + 1 > limit - 200:
            break
        out.append(line[:limit - 200])
        size += len(out[-1]) + 1
    shown = len(out)
    header = [f'PAGE lines {offset}..{offset + shown - 1} of {len(lines)}'] if offset else []
    if offset + shown < len(lines):
        out.append(f'TRUNCATED: {len(lines) - offset - shown} more lines; call again with offset={offset + shown} '
                   'for the next page, or narrow the signal/module/depth.')
    return '\n'.join(header + out)


def cap_text(text, limit=8000):
    """At most 2,000 approximate tokens, measured as 4 characters/token."""
    if len(text) <= limit:
        return text
    note = ('\nTRUNCATED: omitted trailing facts/rows (including any remaining changed-file/source rows) and possibly a long fact remainder '
            '(cap 2,000 approximate tokens, 4 chars/token). To narrow: select a signal/path, '
            'module, or smaller cone depth; request JSON via CLI for full evidence.')
    budget = max(0, limit - len(note))
    prefix = text[:budget]
    if '\n' in prefix:
        prefix = prefix.rsplit('\n', 1)[0]
    return (prefix + note)[:limit]
