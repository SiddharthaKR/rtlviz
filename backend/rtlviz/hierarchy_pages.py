"""P6 hierarchy navigation and instance views; presentation over shared IR."""
import json
from pathlib import Path

from .analysis.identity import StructuralIdentity
from .diagram_sections import paths_section
from .graph import module_record
from .render import escape, filename, region, table
from .summary import SummaryAnalyzer


def shared_pages(design, pages):
    modules = {k: module_record(m) for k, m in design['modules'].items()}
    identity = StructuralIdentity(modules, design['based_on_revision'])
    representatives = {}
    result = {}
    for key, page in sorted(pages.items()):
        proof = identity.key(key)
        representatives.setdefault(proof, page)
        result[key] = representatives[proof]
    return result


def hierarchy_artifacts(design, pages, out, analyzer=None):
    """Return index, per-module diagram links, and complete instance artifacts.

    Paths are exact hierarchy instance names, including generated names with
    dots. Independent split children are disclosed and never stitched into the
    parent hierarchy as if they had full elaboration provenance. Pass the
    analyzer used for the module sections so their analyses are reused.
    """
    if analyzer is None:
        from .diagram_sections import design_analyzer
        analyzer = design_analyzer(design)
    if not analyzer.v2:
        analyzer = SummaryAnalyzer(design, timeout=analyzer.timeout, v2=True)
    artifacts, links, tree, grouped = {}, {}, [], {}
    modules = analyzer.modules
    for key in pages:
        base = modules[key].get('base_name') or key
        grouped.setdefault(base, {}).setdefault(pages[key], key)
    lines = ['# Hierarchy index [v2]', '', '## Shared module pages', '']
    for base, entries in sorted(grouped.items()):
        lines.append('- ' + escape(base))
        for page, key in sorted(entries.items()):
            params = json.dumps(modules[key].get('parameters', {}), sort_keys=True)
            status = modules[key].get('status', design.get('status', 'fresh'))
            lines.append(f'  - [{escape(key)}]({Path(page).name}) — {escape(params)}; {escape(status)}')
    lines += ['', '## Instance hierarchy', '']

    def visit(key, path, depth, ancestors):
        if key not in pages or key in ancestors:
            return
        page = pages[key]
        view = Path('instances') / filename(path)
        tree.append('  ' * depth + f'- [{escape(path)}]({view.as_posix()}) → '
                    f'[{escape(key)}]({Path(page).name})')
        if not modules[key].get('blackbox'):
            try:
                context = analyzer.instance_context(path, scope_mode=design.get('scope', 'full'),
                                                    boundary_root=design['top'])
                summary = context['bound_summary']
                body = '\n\n'.join(['# Instance: ' + escape(path),
                    ('Stale: based on ' + escape(context['based_on_revision']) + '; current revision ' +
                     escape(context['current_revision'])) if context['stale'] else
                    'based_on_revision: ' + escape(context['based_on_revision']),
                    f'[Shared module page](../{Path(page).name})', escape(context['scope_label']),
                    'Frontend provenance: ' + escape(context['frontend_provenance']),
                    'Bindings use elaborated port bits; reset is assumed deasserted.',
                    '\n'.join('- ' + escape(n) for n in context['binding_notes']),
                    paths_section(summary, 'Instance-bound indexed literal check [v2].')]) + '\n'
                artifacts[out / view] = body.encode()
                artifacts[(out / view).with_suffix('.json')] = (json.dumps(context, sort_keys=True, indent=2) + '\n').encode()
            except (ValueError, KeyError, TimeoutError) as error:
                artifacts[out / view] = (f'# Instance: {escape(path)}\n\nTiming unavailable: '
                    + escape(str(error)) + f'\n\n[Shared module page](../{Path(page).name})\n').encode()
        else:
            artifacts[out / view] = (f'# Instance: {escape(path)}\n\nBlackbox: timing unknown.\n\n'
                                    f'[Shared module page](../{Path(page).name})\n').encode()
        for inst in sorted(modules[key]['instances'], key=lambda i: i['name']):
            child_path = path + '.' + inst['name']
            child_view = (Path('instances') / filename(child_path)).as_posix()
            if inst['module'] in pages:
                links.setdefault(key, []).append((path, inst['name'], child_view))
                visit(inst['module'], child_path, depth + 1, ancestors | {key})

    visit(design['top'], design['top'], 0, set())
    lines += tree
    splits = design.get('split_results', [])
    if splits:
        lines += ['', '## Independent split analyses', '',
                  'Design-in-parts frontend provenance; parent split relations remain cuts.', '']
        for split in splits:
            key = split['child_key']
            if key in pages:
                lines.append(f'- [{escape(key)}]({Path(pages[key]).name})')
    page_links = {}
    for key, rows in links.items():
        page_links.setdefault(pages[key], []).extend(rows)
    sections = {key: '\n\n### Instance views linked from this diagram\n\n' +
                table(['Parent scope', 'Diagram instance', 'View'],
                      [[escape(parent), escape(child), f'[instance view]({view})']
                       for parent, child, view in sorted(set(page_links[page]))])
                for key, page in pages.items() if page in page_links}
    # Instance pages obey the same MANUAL/GEN ownership as module pages.
    import re
    for path, body in list(artifacts.items()):
        if path.suffix != '.md':
            continue
        generated = region('instance', body.decode()).encode()
        if path.is_file():
            previous = path.read_bytes()
            if b'<!-- GEN:BEGIN instance -->' in previous:
                artifacts[path] = re.sub(rb'<!-- GEN:BEGIN instance -->.*?<!-- GEN:END instance -->',
                    lambda _: generated, previous, flags=re.S)
            else:
                artifacts[path] = previous + b'\n\n' + generated + b'\n'
        else:
            artifacts[path] = (b'<!-- MANUAL:BEGIN summary -->\n<!-- MANUAL:END -->\n\n' + generated + b'\n')
    return '\n'.join(lines) + '\n', sections, artifacts
