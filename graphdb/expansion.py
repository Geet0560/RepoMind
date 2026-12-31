import networkx as nx


def expand_graph(graph: nx.DiGraph, seed_ids: list[str], max_depth: int = 2, max_nodes: int = 30):
    found = set()
    for seed in seed_ids:
        if seed not in graph:
            continue
        for node in nx.single_source_shortest_path_length(graph, seed, cutoff=max_depth):
            found.add(node)
            if len(found) >= max_nodes:
                break
    ranked = []
    for node in found:
        data = graph.nodes[node]
        ranked.append({
            "node_id": node,
            "kind": data.get("kind"),
            "name": data.get("name"),
            "path": data.get("path"),
            "start_line": data.get("start_line"),
            "end_line": data.get("end_line"),
        })
    return ranked
