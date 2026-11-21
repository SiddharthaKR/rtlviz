"""JSON-only persistence of P5a shared analyses (no executable pickle input)."""
from dataclasses import fields
import json
import os
from pathlib import Path

import networkx as nx

from .analysis.register_depth import Route, Segment, Cut
from .frontend import digest
from .generate import hashes, publication_lock
from .graph import ModuleGraph
from .render import atomic_write
from .summary import IndexedRoute

RECORDS = {c.__name__: c for c in (Route, Segment, Cut, IndexedRoute)}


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


def write_encoded(value, out):
    """Stream encode(value) as JSON without building the tree or the string.

    Large designs produce caches of hundreds of MB; materializing them took
    several GB. decode(json.load(...)) reads the result unchanged.
    """
    dumps = json.dumps
    if type(value).__name__ in RECORDS:
        out.write('{"record": ' + dumps(type(value).__name__) + ', "value": ')
        write_encoded({f.name: getattr(value, f.name) for f in fields(value)}, out)
        out.write('}')
    elif isinstance(value, ModuleGraph):
        out.write(dumps(encode(value)))  # one module graph at a time
    elif isinstance(value, dict):
        out.write('{"dict": [')
        for index, (k, v) in enumerate(value.items()):
            out.write(', [' if index else '[')
            write_encoded(k, out)
            out.write(', ')
            write_encoded(v, out)
            out.write(']')
        out.write(']}')
    elif isinstance(value, (tuple, set, frozenset)):
        values = sorted(value, key=str) if isinstance(value, (set, frozenset)) else value
        out.write('{' + dumps(type(value).__name__) + ': ')
        write_encoded(list(values), out)
        out.write('}')
    elif isinstance(value, list):
        out.write('[')
        for index, item in enumerate(value):
            if index:
                out.write(', ')
            write_encoded(item, out)
        out.write(']')
    else:
        out.write(dumps(value))


def save_cache(path, cache):
    temp = path.with_name(path.name + '.tmp')
    with open(temp, 'w', encoding='utf-8', buffering=1 << 20) as out:
        write_encoded(cache, out)
    os.replace(temp, path)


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


_LIVE = {}  # one in-process analyzer, for callers within a single generation


def shared_analyzer(design, cache_dir, *, timeout=5.0, reuse=False):
    """Reuse symbolic P5a analyses across endpoints and presentation changes.

    reuse=True returns the analyzer built earlier in this process for the same
    identity and timeout (generation: facts, then pages) instead of decoding
    the on-disk cache again, which is large for big designs.
    """
    from .summary import SummaryAnalyzer
    directory = Path(__file__).parent
    implementations = [directory / name for name in
                       ('graph.py', 'regs.py', 'memory.py', 'ir.py', 'query_cache.py', 'summary.py')]
    implementations += list((directory / 'analysis').glob('*.py'))
    v2 = bool(design.get('config_snapshot', {}).get('large_designs'))
    identity = digest([design['semantic_request'], design['input_manifest'],
                       design['inventory_environment'], hashes(implementations), 'query-cache-2', v2])
    path = Path(cache_dir) / 'queries' / (identity + '.json')
    live_key = identity, timeout, str(Path(cache_dir).resolve())
    if reuse and live_key in _LIVE:
        return _LIVE[live_key]
    _LIVE.clear()  # never hold two large analyses at once
    analyzer = SummaryAnalyzer(design, timeout=timeout, v2=v2)
    with publication_lock(path.parent):
        try:
            analyzer.cache = decode(json.loads(path.read_text(encoding='utf-8')))
            # Validate against this exact design, including body/parameter identity.
            if analyzer.shared_analysis_key(design['top']) not in analyzer.cache:
                raise ValueError('analysis cache identity mismatch')
        except (OSError, ValueError, KeyError, TypeError):
            analyzer.cache = {}
            analyzer.analyze()
            path.parent.mkdir(parents=True, exist_ok=True)
            save_cache(path, analyzer.cache)
    if reuse:
        _LIVE[live_key] = analyzer
    return analyzer
