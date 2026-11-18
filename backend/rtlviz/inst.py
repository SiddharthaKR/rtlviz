"""Phase 11 `rtlviz inst`: a ready-to-paste instantiation from the elaborated IR.

Every parameter appears at its elaborated value, every port is connected by
name, and connecting-signal declarations carry the exact port range and
signedness. Interface completeness is enforced by skeleton.interface().
"""

from pathlib import Path

from .skeleton import declaration, header_lines, identifier


def port_comment(port):
    signedness = 'signed' if port['signed'] else 'unsigned'
    return f'{port["direction"]}, {port["width"]} bit{"s" if port["width"] != 1 else ""}, {signedness}'


def declarations(facts, kind='logic', indent=''):
    lines = [(indent + declaration(port, 'wire' if port['direction'] == 'inout' else kind), port_comment(port))
             for port in facts['ports']]
    width = max((len(text) for text, _ in lines), default=0)
    return [f'{text.ljust(width)}  // {comment}' for text, comment in lines]


def instance_text(facts, instance_name, indent='', connect=None):
    """Named parameter and port association; connect maps port -> signal text."""
    connect = connect or {}
    lines = []
    module = identifier(facts['name'])
    if facts['parameters']:
        width = max(len(identifier(p['name'])) for p in facts['parameters'])
        lines.append(f'{indent}{module} #(')
        for i, parameter in enumerate(facts['parameters']):
            comma = ',' if i < len(facts['parameters']) - 1 else ''
            lines.append(f'{indent}    .{identifier(parameter["name"]).ljust(width)} ({parameter["literal"]}){comma}')
        lines.append(f'{indent}) {identifier(instance_name)} (')
    else:
        lines.append(f'{indent}{module} {identifier(instance_name)} (')
    if facts['ports']:
        width = max(len(identifier(p['name'])) for p in facts['ports'])
        for i, port in enumerate(facts['ports']):
            comma = ',' if i < len(facts['ports']) - 1 else ''
            signal = connect.get(port['name'], identifier(port['name']))
            lines.append(f'{indent}    .{identifier(port["name"]).ljust(width)} ({signal}){comma}')
    lines.append(f'{indent});')
    return lines


def run_inst(args, *, facts, fresh, base, **_):
    instance_name = args.instance or f'u_{facts["name"]}'
    lines = header_lines('inst', facts['name'], fresh, base['label'])
    lines.append(f'// Parameters: {facts["parameter_source"]} values.')
    lines += ['', '// Connecting signals: exact port ranges and signedness from the elaborated IR.']
    lines += declarations(facts, args.net_type)
    lines += [''] + instance_text(facts, instance_name)
    text = '\n'.join(lines) + '\n'
    response = dict(instance_name=instance_name, text=text,
                    parameters=[dict(name=p['name'], value=p['value'], literal=p['literal'])
                                for p in facts['parameters']],
                    ports=[{k: p[k] for k in ('name', 'direction', 'width', 'signed', 'left', 'right')}
                           for p in facts['ports']])
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding='utf-8', newline='\n')
        response['written'] = str(out.resolve())
    return response
