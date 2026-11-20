"""Mermaid flowchart text: safe IDs/labels, node budgets and a structural validator.

There is no Mermaid CLI in the toolchain, so output is constrained to a small
grammar subset that `validate()` checks line by line: IDs are [A-Za-z0-9_]
with a letter prefix that is never a Mermaid keyword, and every label is a
double-quoted string whose characters outside a conservative safe set are
written as Mermaid entity codes (`#<decimal>;`).
"""
import re

SAFE = set('ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789 _.,:+=/()[]*?\'-')
RESERVED = {'end', 'graph', 'subgraph', 'flowchart', 'style', 'class', 'classdef', 'click',
            'linkstyle', 'direction', 'default', 'call', 'href'}
SHAPES = {
    'rect': ('["', '"]'), 'register': ('[["', '"]]'), 'memory': ('[("', '")]'),
    'port': ('(["', '"])'), 'recurrence': ('{{"', '"}}'), 'control': ('[/"', '"/]'),
}
CLASSES = {
    'blackbox': 'stroke-dasharray: 5 5',
    'misaligned': 'stroke:#d33,stroke-width:3px',
    'incomplete': 'stroke:#d80,stroke-width:2px,stroke-dasharray: 2 2',
    'recurrent': 'stroke-width:3px',
    'side': 'stroke-dasharray: 2 2',
}


def text(value):
    """Escape one label line; non-safe characters become `#<code>;`."""
    return ''.join(c if c in SAFE else f'#{ord(c)};' for c in str(value))


def label(lines):
    if isinstance(lines, str):
        lines = [lines]
    return '"' + '<br/>'.join(text(line) for line in lines if line is not None and line != '') + '"'


def shorten(value, limit=48):
    value = str(value)
    return value if len(value) <= limit else value[:limit - 1] + '…'


class Diagram:
    def __init__(self):
        self.nodes = {}  # id -> (shape, lines, classes)
        self.order = []
        self.edges = []  # (src, dst, label, dotted)
        self.subgraphs = []  # (id, label, [node ids])

    def node(self, node_id, shape, lines, classes=()):
        if node_id not in self.nodes:
            self.order.append(node_id)
        self.nodes[node_id] = (shape, lines, tuple(classes))
        return node_id

    def edge(self, src, dst, text_label=None, dotted=False):
        self.edges.append((src, dst, text_label, dotted))

    def count(self):
        return len(self.nodes) + len(self.subgraphs)

    def render(self):
        lines = ['flowchart LR']
        inside = {n for _, _, members in self.subgraphs for n in members}

        def declare(node_id, indent='    '):
            shape, body, _ = self.nodes[node_id]
            start, stop = SHAPES[shape]
            return indent + node_id + start + label(body)[1:-1] + stop

        for node_id in self.order:
            if node_id not in inside:
                lines.append(declare(node_id))
        for sub_id, sub_label, members in self.subgraphs:
            lines.append(f'    subgraph {sub_id} [{label(sub_label)}]')
            lines += [declare(m, '        ') for m in members]
            lines.append('    end')
        for src, dst, edge_label, dotted in self.edges:
            arrow = '-.->' if dotted else '-->'
            lines.append(f'    {src} {arrow}|{label(edge_label)}| {dst}' if edge_label
                         else f'    {src} {arrow} {dst}')
        used = sorted({c for _, _, classes in self.nodes.values() for c in classes})
        for name in used:
            lines.append(f'    classDef {name} {CLASSES[name]}')
            members = [n for n in self.order if name in self.nodes[n][2]]
            lines.append(f'    class {",".join(members)} {name}')
        return '\n'.join(lines)


def split(order, edges, limit):
    """Chunk an ordered node list into parts of at most `limit` nodes.

    Returns [(part nodes, internal edges)] and the cross-part edges. Nothing is
    dropped: cross-part edges are reported separately by the caller.
    """
    parts = [order[i:i + limit] for i in range(0, len(order), limit)] or [[]]
    where = {n: i for i, part in enumerate(parts) for n in part}
    internal = [[] for _ in parts]
    cross = []
    for edge in edges:
        a, b = edge[0], edge[1]
        if where[a] == where[b]:
            internal[where[a]].append(edge)
        else:
            cross.append((where[a], where[b], edge))
    return list(zip(parts, internal)), cross


ID = r'[A-Za-z][A-Za-z0-9_]*'
LABEL = r'"(?:[A-Za-z0-9 _.,:+=/()\[\]*?\'-]|#\d+;|<br/>)*"'
NODE = re.compile(r'^\s*(' + ID + r')(\[' + LABEL + r'\]|\[\[' + LABEL + r'\]\]|\[\(' + LABEL +
                  r'\)\]|\(\[' + LABEL + r'\]\)|\{\{' + LABEL + r'\}\}|\[/' + LABEL + r'/\])$')
EDGE = re.compile(r'^\s*(' + ID + r') (-->|-\.->)(?:\|' + LABEL + r'\|)? (' + ID + r')$')
SUBGRAPH = re.compile(r'^\s*subgraph (' + ID + r') \[' + LABEL + r'\]$')
CLASSDEF = re.compile(r'^\s*classDef (' + ID + r') [a-z-]+:[ #A-Za-z0-9.-]+(,[a-z-]+:[ #A-Za-z0-9.-]+)*$')
CLASS = re.compile(r'^\s*class (' + ID + r'(?:,' + ID + r')*) (' + ID + r')$')


def validate(source, limit=None):
    """Structural check of the emitted subset. Returns a list of problems."""
    problems = []
    lines = source.split('\n')
    if not lines or lines[0] != 'flowchart LR':
        problems.append('first line must be "flowchart LR"')
    declared, used, depth, subgraphs, classes = set(), [], 0, set(), set()

    def check_id(node_id, line_no):
        if node_id.lower() in RESERVED:
            problems.append(f'line {line_no}: reserved id {node_id}')
        if node_id[0] in 'oxOX':
            problems.append(f'line {line_no}: id {node_id} may parse as an edge marker')

    for number, line in enumerate(lines[1:], 2):
        if not line.strip():
            problems.append(f'line {number}: empty line')
            continue
        if line.strip() == 'end':
            depth -= 1
            if depth < 0:
                problems.append(f'line {number}: unmatched end')
            continue
        match = SUBGRAPH.match(line)
        if match:
            depth += 1
            check_id(match.group(1), number)
            if match.group(1) in declared | subgraphs:
                problems.append(f'line {number}: duplicate id {match.group(1)}')
            subgraphs.add(match.group(1))
            continue
        match = NODE.match(line)
        if match:
            check_id(match.group(1), number)
            if match.group(1) in declared | subgraphs:
                problems.append(f'line {number}: duplicate id {match.group(1)}')
            declared.add(match.group(1))
            continue
        match = EDGE.match(line)
        if match:
            used.append((number, match.group(1)))
            used.append((number, match.group(3)))
            continue
        match = CLASSDEF.match(line)
        if match:
            classes.add(match.group(1))
            continue
        match = CLASS.match(line)
        if match:
            used.extend((number, n) for n in match.group(1).split(','))
            if match.group(2) not in classes:
                problems.append(f'line {number}: class {match.group(2)} used before classDef')
            continue
        problems.append(f'line {number}: unsupported syntax: {line.strip()[:60]}')
    if depth:
        problems.append('unbalanced subgraph/end')
    for number, node_id in used:
        if node_id not in declared:
            problems.append(f'line {number}: undeclared node {node_id}')
    if limit is not None and len(declared) + len(subgraphs) > limit:
        problems.append(f'{len(declared) + len(subgraphs)} nodes exceed limit {limit}')
    return problems


def node_count(source):
    return sum(1 for line in source.split('\n')[1:] if NODE.match(line) or SUBGRAPH.match(line))
