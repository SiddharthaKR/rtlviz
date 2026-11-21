"""JSON-only persistence of P5a shared analyses (no executable pickle input)."""
from dataclasses import fields
import json
from pathlib import Path

import networkx as nx

from .analysis.register_depth import Route, Segment, Cut
from .frontend import digest
from .generate import hashes, publication_lock
from .graph import ModuleGraph
from .render import atomic_write

RECORDS = {c.__name__: c for c in (Route, Segment, Cut)}


def encode(value):
    if type(value).__name__ in RECORDS:
        return {'record': type(value).__name__, 'value': encode({f.name: getattr(value, f.name) for f in fields(value)})}
    if isinstance(value, ModuleGraph):
        attrs = {name: getattr(value, name) for name in
                 ('module', 'cuts', 'inputs', 'outputs', 'sources', 'sinks', 'reset_bits',
                  'clock_provenance', 'absorbed_gates')}
        attrs['nodes'] = list(value.graph.nodes(data=True))
        attrs['edges'] = list(value.graph.edges(data=True))
        attrs['clock'] = {name: getattr(value.clock, name) for name in
                          ('used_ports', 'port_sources', 'warnings')}
        return {'graph': encode(attrs)}
    if isinstance(value, dict):
        return {'dict': [[encode(k), encode(v)] for k, v in value.items()]}
    if isinstance(value, (tuple, set, frozenset)):
        kind = type(value).__name__
        values = sorted(value, key=str) if isinstance(value, (set, frozenset)) else value
        return {kind: [encode(v) for v in values]}
    if isinstance(value, list):
        return [encode(v) for v in value]
    return value


def decode(value):
    if isinstance(value, list):
        return [decode(v) for v in value]
    if not isinstance(value, dict):
        return value
    if 'dict' in value:
        return {decode(k): decode(v) for k, v in value['dict']}
    for key, constructor in [('tuple', tuple), ('set', set), ('frozenset', frozenset)]:
        if key in value:
            return constructor(decode(v) for v in value[key])
    if 'record' in value:
        return RECORDS[value['record']](**decode(value['value']))
    attrs = decode(value['graph'])
    graph = ModuleGraph(attrs.pop('module'))
    graph.graph = nx.DiGraph()
    graph.graph.add_nodes_from(attrs.pop('nodes'))
    graph.graph.add_edges_from(attrs.pop('edges'))
    for key, val in attrs.pop('clock').items():
        setattr(graph.clock, key, val)
    for key, val in attrs.items():
        setattr(graph, key, val)
    return graph


def shared_analyzer(design, cache_dir, *, timeout=5.0):
    """Reuse symbolic P5a analyses across endpoints and presentation changes."""
    from .analysis.register_depth import Analyzer
    directory = Path(__file__).parent
    implementations = [directory / name for name in
                       ('graph.py', 'regs.py', 'memory.py', 'ir.py', 'query_cache.py')]
    implementations += list((directory / 'analysis').glob('*.py'))
    identity = digest([design['semantic_request'], design['input_manifest'],
                       design['inventory_environment'], hashes(implementations), 'query-cache-1'])
    path = Path(cache_dir) / 'queries' / (identity + '.json')
    analyzer = Analyzer(design, timeout=timeout)
    with publication_lock(path.parent):
        try:
            analyzer.cache = decode(json.loads(path.read_text(encoding='utf-8')))
            # Validate against this exact design, including body/parameter identity.
            if analyzer.shared_analysis_key(design['top']) not in analyzer.cache:
                raise ValueError('analysis cache identity mismatch')
        except (OSError, ValueError, KeyError, TypeError):
            analyzer.cache = {}
            analyzer.analyze()
            atomic_write(path, json.dumps(encode(analyzer.cache), sort_keys=True).encode())
    return analyzer
