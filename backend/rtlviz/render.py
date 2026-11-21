"""Deterministic Markdown inventory, consuming serialized IR only."""

import hashlib
import json
import os
from pathlib import Path
import re
from urllib.parse import quote

from .ir import reachable_module_keys


def escape(value):
    if value is None:
        return 'unavailable'
    text = str(value)
    # Escape Markdown punctuation as entities, including table and HTML syntax.
    return ''.join(f'&#{ord(c)};' if c in '|`[]_*\\' else
                   {'&': '&amp;', '<': '&lt;', '>': '&gt;', '\n': '<br>', '\r': ''}.get(c, c)
                   for c in text)


def filename(name):
    readable = re.sub(r'[^A-Za-z0-9_-]', '_', name)[:72] or 'module'
    return readable + '-' + hashlib.sha256(name.encode()).hexdigest()[:12] + '.md'


def atomic_write(path, data):
    """Replace a complete file, never expose partially written Markdown or JSON."""
    temp = path.with_name(path.name + '.tmp')
    temp.write_bytes(data)
    os.replace(temp, path)


def table(headers, rows):
    lines = ['| ' + ' | '.join(headers) + ' |', '| ' + ' | '.join('---' for _ in headers) + ' |']
    lines += ['| ' + ' | '.join(row) + ' |' for row in rows]
    return '\n'.join(lines) if rows else 'None.'


def region(name, content):
    return f'<!-- GEN:BEGIN {name} -->\n{content}\n<!-- GEN:END {name} -->'


def effective(design, module, key, default=None):
    return module[key] if key in module else design.get(key, default)


def source_link(src, out, changed, revision):
    if not src:
        return 'unavailable'
    relative = quote(os.path.relpath(src['file'], out).replace(os.sep, '/'), safe='/.-_~')
    text = f"[{escape(Path(src['file']).name)}:{src['line']}]({relative}#L{src['line']})"
    if src['file'] in changed:
        text += f' (line refs from {escape(revision)}; file changed)'
    return text


def control_net(value):
    if value is None:
        return 'unknown'
    return f'derived logic (yosys {value})' if value.startswith('$') else value


def known(value):
    return 'unknown' if value is None else str(value)


def render_module(design, key, module, pages, out, sections=None):
    based = effective(design, module, 'based_on_revision')
    current = effective(design, module, 'current_revision')
    status = effective(design, module, 'status', 'fresh')
    changed = effective(design, module, 'changed_files', [])
    error = effective(design, module, 'error')
    stale = status != 'fresh'
    metadata = dict(module=key, source=(module.get('src') or {}).get('file'),
                    params=module.get('parameters', {}), scope=design.get('scope', 'full'),
                    frontend=effective(design, module, 'frontend'),
                    requested_frontend=effective(design, module, 'requested_frontend'),
                    fallback_reason=design.get('fallback_reason'),
                    based_on_revision=based, current_revision=current, status=status,
                    stale=stale, changed_files=changed)
    front = '---\n' + '\n'.join(f'{k}: {json.dumps(v, ensure_ascii=True)}' for k, v in metadata.items()) + '\n---'
    notes = ['Module view (inventory, block diagram and module-local timing); parent context not applied.',
             'Reset assumption: reset is deasserted. FSM facts require gen --fsm; register maps are unavailable in v1.']
    if 'register_map' in design:
        notes[1] = 'Reset assumption: reset is deasserted. Register map [v2] is enabled; see regmap.md.'
    if not module.get('connectivity_available'):
        notes[0] = 'inventory only; parent context not applied. Connectivity IR unavailable for diagrams and timing.'
    if design.get('scope') == 'standalone':
        overrides = design.get('semantic_request', {}).get('standalone_params', {})
        notes.append('standalone; explicit parameter overrides: ' + escape(json.dumps(overrides, sort_keys=True))
                     if overrides else 'standalone (defaults)')
    if module.get('blackbox'):
        notes.append('Blackbox interface; implementation inventory unavailable in this parent design.')
    if stale:
        notes.insert(0, f'Stale: elaboration failed for {escape(current)}' if based else 'Analysis failed; no previous inventory facts.')
        notes.append('Changed files: ' + (', '.join(map(escape, changed)) or 'none recorded'))
    if error:
        notes.append(escape(error))
    splits = design.get('split_results', [])
    if splits:
        primary = design.get('frontend', 'unavailable')
        child_frontends = sorted({r['frontend'] for r in splits})
        notes.append('design elaborated in parts; frontends: ' + escape(primary) +
                     ' (primary), ' + ', '.join(escape(f) + ' (child)' for f in child_frontends) +
                     '. Parent split connectivity remains unknown; child inventory is independent.')
    link = lambda src: source_link(src, out, changed, based)
    notes.append('Source: ' + link(module.get('src')))
    parts = {'status': '\n\n'.join(notes)}
    if 'fsm_analysis' in design:
        from .fsm import render_fsm
        fsm_result = design['fsm_analysis'].get('modules', {}).get(key, {})
        parts['fsm'] = render_fsm(fsm_result)
        for machine in fsm_result.get('machines', []):
            from .loader import parse_source
            src = parse_source(machine.get('source'))
            if src:
                parts['fsm'] += '\n\nFSM source: ' + source_link(vars(src), out, changed, based)
        parts['status'] = parts['status'].replace('FSM facts require gen --fsm; register maps are unavailable in v1.',
            'register maps are unavailable in v1. Optional FSM facts follow below.')
    elif any(path.exists() and b'<!-- GEN:BEGIN fsm -->' in path.read_bytes()
             for path in (Path(pages[key]), out / '.retired' / Path(pages[key]).name)):
        parts['fsm'] = ''  # A later generation without --fsm must not retain old facts.
    if based is not None:
        parts['ports'] = '## Ports\n\n' + table(
            ['Name', 'Direction', 'Width', 'Signed', 'Source'],
            [[escape(p['name']), escape(p['direction']), str(p['width']),
              known(p.get('signed')).lower(), link(p.get('src'))] for p in sorted(
                  module.get('ports', []), key=lambda p: (
                      p.get('src') is None, (p.get('src') or {}).get('file', ''),
                      (p.get('src') or {}).get('line', 0), (p.get('src') or {}).get('col') or 0))])
        unknown = design.get('unresolved_modules', {}).get(key)
        if unknown and module.get('blackbox'):
            parts['ports'] = ('## Ports\n\nMissing implementation; names from syntax only. '
                              'Widths and directions unknown.\n\n' + table(
                ['Name', 'Direction', 'Width', 'Signed', 'Source'],
                [[escape(name), 'unknown', 'unknown', 'unknown', 'unavailable']
                 for name in sorted(unknown['ports'])]))
        parameter_source = module.get('parameter_source', 'unavailable')
        parameter_body = ('Unavailable: resolved parameter inventory was not recorded.'
                          if parameter_source == 'unavailable' else table(['Name', 'Value'], [
                              [escape(k), escape(v)] for k, v in sorted(module.get('parameters', {}).items())]))
        parts['params'] = '## Parameters\n\nSource: ' + escape(parameter_source) + '\n\n' + parameter_body
        rows = []
        for instance in sorted(module.get('instances', []), key=lambda i: i['name']):
            target = instance['module']
            children = [r for r in splits if r['parent_type'] == target]
            if children:
                target_link = ', '.join(
                    f"[{escape(record['module'])} (independent child)]({Path(pages[record['child_key']]).name})"
                    for record in children)
            else:
                target_link = f'[{escape(target)}]({Path(pages[target]).name})' if target in pages else escape(target)
            params = ', '.join(f'{k}={v}' for k, v in sorted(instance.get('parameters', {}).items()))
            rows.append([escape(instance['name']), target_link, escape(params),
                         escape('blackbox: ' + (instance.get('reason') or 'implementation unavailable')
                                if instance.get('blackbox') else 'elaborated'), link(instance.get('src'))])
        timing = (sections or {}).get(key) or {}
        parts['hier'] = '## Hierarchy\n\n' + table(['Instance', 'Module', 'Parameters', 'Status', 'Source'], rows)
        for name in ('diagram', 'blocks'):
            if name in timing:
                parts[name] = timing[name]
        rows = []
        for reg in sorted(module.get('registers', []), key=lambda r: r['id']):
            reset = reg['reset_kind']
            if reset != 'none':
                reset += f": {control_net(reg.get('reset_net'))} active={known(reg.get('reset_active'))} value={known(reg.get('reset_value'))}"
            enable = (f"{control_net(reg.get('enable'))} active={known(reg.get('enable_active'))}"
                      if reg.get('enable') is not None or reg.get('enabled') else 'none')
            rows.append([escape(reg['q']), str(reg['width']), escape(control_net(reg.get('clock'))),
                         escape(known(reg.get('edge'))), escape(reset), escape(enable), link(reg.get('src'))])
        parts['regs'] = '## Registers\n\n' + table(['Q', 'Width', 'Clock', 'Edge', 'Reset', 'Enable', 'Source'], rows)
        if 'paths' in timing:
            parts['paths'] = timing['paths']
        if 'register_map' in design:
            from .regmap_render import local_section
            local = design['register_map']['modules'].get(key, dict(
                entries=[], disclosures=['Register map unavailable for this revision.']))
            parts['regmap'] = local_section(local, out, changed=changed, revision=based,
                                           bus_base=design['register_map'].get('bus_base'))
        warnings = list(design.get('warnings', [])) + list(module.get('warnings', []))
        parts['warn'] = '## Warnings\n\n' + ('\n'.join('- ' + escape(w) for w in warnings) or 'None.')
    else:
        # Replace previous GEN facts with empty regions on a first-use failure.
        parts.update({name: '' for name in ('ports', 'params', 'hier', 'diagram', 'blocks', 'regs',
                                            'paths', 'warn')})
        if 'register_map' in design:
            parts['regmap'] = '## Register map [v2]\n\nUnavailable: elaboration failed.'
    if 'facts_changes' in design:
        entries = design['facts_changes'].get(key, [])
        lines = ['## Changes since last commit', '']
        for entry in entries:
            lines += [f'Scope: {escape(entry["scope_mode"])}; boundary_root: '
                      f'{escape(entry["boundary_root"])}; instance: {escape(entry["instance_path"])}', '']
            lines += ['- ' + escape(line) for line in entry['lines']]
            lines.append('')
        parts['facts_diff'] = '\n'.join(lines)
    generated = {name: region(name, value).encode() for name, value in parts.items()}
    path = Path(pages[key])
    prior = path if path.exists() else out / '.retired' / path.name
    if 'facts_changes' not in design and prior.exists() and b'<!-- GEN:BEGIN facts_diff -->' in prior.read_bytes():
        generated['facts_diff'] = region('facts_diff', '').encode()
    if 'register_map' not in design and prior.exists() and b'<!-- GEN:BEGIN regmap -->' in prior.read_bytes():
        generated['regmap'] = region('regmap', '## Register map [v2]\n\nUnavailable: enable gen --regmap.').encode()
    if prior.exists():
        body = prior.read_bytes()
        # Only machine-owned frontmatter and GEN spans change. In particular,
        # never decode/re-encode manual CRLF, trailing spaces or outside prose.
        if body.startswith(b'---\n') or body.startswith(b'---\r\n'):
            body = re.sub(rb'\A---\r?\n.*?\r?\n---', lambda _: front.encode(), body, count=1, flags=re.S)
        else:
            body = front.encode() + b'\n' + body
        for name, replacement in generated.items():
            pattern = rb'<!-- GEN:BEGIN ' + name.encode() + rb' -->.*?<!-- GEN:END(?: ' + name.encode() + rb')? -->'
            if re.search(pattern, body, re.S):
                body = re.sub(pattern, lambda _: replacement, body, flags=re.S)
            else:
                body += b'\n\n' + replacement + b'\n'
        return body
    return (front.encode() + f'\n# {escape(key)}\n\n'.encode() +
            b'<!-- MANUAL:BEGIN summary -->\n<!-- MANUAL:END -->\n\n' +
            b'\n\n'.join(generated.values()) + b'\n')


def timing_sections(design, pages, out, analyzer=None):
    """P5b diagram/blocks/paths sections, derived from the IR on every render.

    Derived only from the published IR, so the cached-inventory fast path and
    a fresh elaboration render identical sections."""
    from .diagram_sections import design_sections

    def link_for(key):
        module = design['modules'][key]
        changed = effective(design, module, 'changed_files', [])
        based = effective(design, module, 'based_on_revision')
        return lambda src: source_link(src, out, changed, based)
    keys = {k: p for k, p in pages.items()
            if effective(design, design['modules'][k], 'based_on_revision') is not None}
    sections, warnings = design_sections(design, keys, out, link_for, analyzer)
    top = design.get('top')
    if warnings and top in sections:
        sections[top]['blocks'] += '\n\n' + '\n'.join('- ⚠ ' + escape(w) for w in warnings)
    return sections


def render_design(design: dict, out_dir: Path) -> dict[str, str]:
    out = Path(out_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    reached = reachable_module_keys(design)
    signatures = {r['parent_type'] for r in design.get('split_results', [])}
    pages = {key: str(out / filename(key)) for key in sorted(reached - signatures)}
    large = bool(design.get('config_snapshot', {}).get('large_designs'))
    if large:
        from .hierarchy_pages import shared_pages
        pages = shared_pages(design, pages)
    previous_ir = out / 'design_ir.json'
    previous_design = json.loads(previous_ir.read_text()) if previous_ir.exists() else {}
    previous_keys = set(previous_design.get('modules', {}))
    # Also normalize older or caller-provided IR without mutating its facts.
    # Retain unreachable declarations explicitly; they are not active pages.
    published = {**design, 'modules': {
        key: {**module, 'reachable': key in reached}
        if key not in reached or 'reachable' in module else module
        for key, module in design['modules'].items()}}
    # Assemble all bytes before publishing any file; assembly errors cannot
    # replace a previous successful IR with half-rendered results.
    analyzer = None
    if large and design.get('based_on_revision') is not None:
        from .diagram_sections import design_analyzer
        try:
            analyzer = design_analyzer(design)
        except (ValueError, KeyError):
            analyzer = None  # design_sections reports the located reason
    sections = timing_sections(design, pages, out, analyzer)
    hierarchy_index, artifacts = None, {}
    if large and design.get('based_on_revision') is not None:
        from .hierarchy_pages import hierarchy_artifacts
        hierarchy_index, instance_links, artifacts = hierarchy_artifacts(design, pages, out, analyzer)
        for key, links in instance_links.items():
            if key in sections:
                sections[key]['diagram'] += links
    contents = {key: render_module(design, key, design['modules'][key], pages, out, sections) for key in pages}
    if design.get('status') == 'fresh' and design.get('input_manifest'):
        from .generate import hashes
        if hashes(design['input_manifest']) != design['input_manifest']:
            changed = next(p for p, h in hashes(design['input_manifest']).items()
                           if h != design['input_manifest'].get(p))
            raise ValueError(f'{changed}:0: RTL inputs changed during analysis; retry before publication')
    if 'register_map' in design:
        from .regmap_render import design_page
        report = design['register_map']
        regmap_body = design_page(report, out)
        atomic_write(out / 'regmap.json', (json.dumps(report, indent=2) + '\n').encode())
        atomic_write(out / 'regmap.md', regmap_body)
    elif 'register_map' in previous_design:
        # A v1 re-render must not leave previously enabled P8 facts looking
        # current through old links. Preserve the page's MANUAL spans.
        from .regmap_render import design_page
        unavailable = dict(status='unavailable', modules={}, entries=[],
                           frontend=design.get('frontend'),
                           based_on_revision=design.get('based_on_revision'),
                           disclosures=['Register maps disabled for this generation; enable gen --regmap.'])
        atomic_write(out / 'regmap.md', design_page(unavailable, out))
        atomic_write(out / 'regmap.json', (json.dumps(unavailable, indent=2) + '\n').encode())
    written = set()
    for key, body in contents.items():
        if pages[key] not in written:
            atomic_write(Path(pages[key]), body)
            written.add(pages[key])
    for path, body in artifacts.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write(path, body)
    index = '# Inventory index\n\n' + '\n'.join(
        f"- [{escape(key)}]({Path(pages[key]).name}) — " +
        ('stale' if effective(design, design['modules'][key], 'status', 'fresh') != 'fresh' else 'fresh')
        for key in pages) + '\n'
    if hierarchy_index is not None:
        index = hierarchy_index
    if 'register_map' in design:
        index += '\n- [Register map [v2]](regmap.md)\n'
    atomic_write(out / 'index.md', index.encode())
    atomic_write(out / 'design_ir.json', (json.dumps(published, indent=2, ensure_ascii=True) + '\n').encode())
    # Retire only known generated module filenames from the prior manifest.
    # Preserve all bytes (including manual notes); never sweep arbitrary *.md.
    for key in sorted(previous_keys - pages.keys()):
        old_page = out / filename(key)
        if old_page.is_file():
            retired = out / '.retired'
            retired.mkdir(exist_ok=True)
            old_page.replace(retired / old_page.name)
    return pages
