"""Deterministic P8 tables; preserve manual spans using existing GEN markers."""
import re

from .render import escape, table, source_link, region


def hexadecimal(value):
    return 'unresolved' if value is None else hex(value)


def fields(value):
    return ', '.join((f["name"] + ' ' if f.get('name') else '') + f"{f['msb']}:{f['lsb']}" for f in value or []) or 'unknown'


def indexed(entry):
    value = entry.get('indexed_by')
    if not value:
        return 'none'
    count = value.get('count')
    return f"{value['signal']}; entries={count if count is not None else 'unknown'}"


def local_section(local, out, *, changed=(), revision=None, bus_base=None):
    rows = [[hexadecimal(e['offset']), hexadecimal(e['address_mask']), escape(e['name']),
             e['access'], str(e['width']), escape(fields(e['fields'])), escape(e['reset']), escape(e.get('value')),
             escape(indexed(e)), escape(e['confidence']), source_link(e.get('src'), out, changed, revision)]
            for e in local['entries']]
    return ('## Register map [v2]\n\n' +
            table(['Offset', 'Decode mask', 'Name', 'Access', 'Width', 'Bits', 'Reset', 'Constant value', 'Indexed by', 'Confidence', 'Source'], rows) +
            '\n\nBus/name recognition is inferred; decoded entries retain exact IR evidence in regmap.json. '
            'Offsets with partial masks have aliases.\n\n' +
            (f'User-supplied assumption for design composition: regmap.bus_base = {bus_base:#x}. See regmap.md.\n\n' if bus_base is not None else '') +
            '\n'.join('- ' + escape(d) for d in local['disclosures']))


def design_page(report, out):
    rows = [[escape(e['instance']), hexadecimal(e['address']), hexadecimal(e['address_mask']),
             hexadecimal(e.get('rtl_offset')), hexadecimal(e['local_offset']), escape(e['name']), e['access'], escape(fields(e['fields'])), escape(indexed(e)),
             escape(e['address_status']), escape(e['address_reason'])] for e in report['entries']]
    base = report.get('bus_base')
    assumption = ('No bus_base supplied. Addresses are RTL offsets; driver comparison uses only '
                  f"RTL-decoded bits (mask {report.get('rtl_decoded_mask', 0):#x}). No external PS base is inferred. "
                  if base is None else f'User-supplied assumption: regmap.bus_base = {base:#x}. CPU address = bus_base + RTL offset. ')
    body = ('## Composed register map [v2]\n\n' + assumption +
            'Masks are expressed in the RTL-offset domain, including when a bus base is supplied. '
            'Partial masks describe aliases; unresolved addresses retain local offsets.\n\n' +
            table(['Instance', 'Address', 'RTL mask', 'RTL offset', 'Local offset', 'Name', 'Access', 'Bits', 'Indexed by', 'Status', 'Reason'], rows))
    body += '\n\nIR revision: ' + escape(report.get('based_on_revision'))
    body += '\n\n## Provenance\n\n' + escape(report.get('frontend'))
    if report.get('split_results'):
        body += '\n\ndesign-in-parts; split boundaries are not composed.'
    body += '\n\n## Disclosures\n\n' + ('\n'.join('- ' + escape(d) for d in report['disclosures']) or 'None.')
    if report.get('module_audit'):
        body += '\n\n## Module coverage audit\n\n' + table(
            ['Module', 'Classification', 'Bus ports', 'Entries', 'Reason'],
            [[escape(r['module']), escape(r['classification']), escape(', '.join(r['bus_ports'])),
              str(r['entries']), escape(r['reason'])] for r in report['module_audit']])
    diff = report.get('driver_diff')
    if diff is not None:
        body += '\n\n## Driver diff\n\n' + escape(diff.get('comparison', '')) + '\n\n'
        body += table(['Category', 'Count'], [[k, str(len(diff[k]))] for k in
                      ('matches', 'conflicts', 'rtl_only', 'driver_only', 'unresolved_rtl', 'unverified')])
        if diff.get('instance_bindings'):
            body += '\n\n### Driver instances\n\nPyRPL naming convention, statically evaluated. RTL binding uses composed address regions.\n\n'
            body += table(['Driver instance', 'Class', 'Base', 'RTL region instances'],
                          [[escape(b['name']), escape(b['module']), hexadecimal(b['addr_base']),
                            escape(', '.join(b['rtl_instances']))] for b in diff['instance_bindings']])
        if diff.get('width_unspecified'):
            body += '\n\n### Width unspecified in driver\n\nAddress matches below make no claim about value encoding or driver word width.\n\n'
            body += table(['Driver instance/class', 'Register', 'Address'],
                          [[escape(note['driver'].get('instance', note['driver']['module'])),
                            escape(note['driver']['name']), hexadecimal(note['driver']['address'])]
                           for note in diff['width_unspecified']])
        for category in ('conflicts', 'driver_only', 'rtl_only', 'unverified'):
            body += '\n\n### ' + category.replace('_', ' ').title() + '\n\n'
            rows = []
            for item in diff[category]:
                entry = item.get('driver', item)
                src = entry.get('src')
                rows.append([escape(entry.get('instance', entry.get('module'))), escape(entry.get('name')),
                             hexadecimal(entry.get('address')), escape(item.get('reason', '')),
                             source_link(src, out, (), None)])
            body += table(['Module/instance', 'Name', 'Address', 'Reason', 'Source'], rows)
        body += '\n\n' + '\n'.join('- ' + escape(d) for d in diff['disclosures'])
        helper = diff.get('address_functions', {}).get('dsp_addr_base', {})
        if helper.get('verified_from_ast'):
            body += '\n\n### dsp_addr_base register-slave bindings\n\n' + table(
                ['Name', 'Driver base', 'RTL instances (address association inferred)'],
                [[escape(r['name']), hexadecimal(r['addr_base']), escape(', '.join(r.get('rtl_instances', [])))]
                 for r in helper['regions']])
            body += '\n\n' + escape(helper.get('coverage', ''))
            if helper.get('unbound_values'):
                body += '\n\nOther AST-evaluated helper codes without a dedicated RTL register-slave binding: '
                body += ', '.join(escape(r['name']) for r in helper['unbound_values']) + '.\n'
    body += '\n\nComplete machine-readable evidence: [regmap.json](regmap.json).\n'
    generated = region('regmap', body).encode()
    path = out / 'regmap.md'
    if path.exists():
        previous = path.read_bytes()
        pattern = rb'<!-- GEN:BEGIN regmap -->.*?<!-- GEN:END(?: regmap)? -->'
        if re.search(pattern, previous, re.S):
            return re.sub(pattern, lambda _: generated, previous, flags=re.S)
        return previous + b'\n\n' + generated + b'\n'
    return b'# Register map [v2]\n\n<!-- MANUAL:BEGIN summary -->\n<!-- MANUAL:END -->\n\n' + generated + b'\n'
