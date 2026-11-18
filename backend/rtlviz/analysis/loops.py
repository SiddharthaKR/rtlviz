"""SCC classification. Unsupported relations never participate in SCCs."""
import networkx as nx


def classify_sccs(graph):
    components = sorted((set(c) for c in nx.strongly_connected_components(graph)),
                        key=lambda c: sorted(c)[0])
    recurrent = []
    for component in components:
        cyclic = len(component) > 1 or any(graph.has_edge(n, n) for n in component)
        if not cyclic:
            continue
        has_register = any(data.get('weight', 0) > 0 or
                           any(r.recurrent or r.depth > 0 for r in data.get('routes') or [])
                           for a, b, data in graph.subgraph(component).edges(data=True))
        if not has_register:
            raise ValueError('combinational loop: ' + ', '.join(map(str, sorted(component))))
        recurrent.append(component)
    condensed = nx.condensation(graph, components)
    return condensed, recurrent
