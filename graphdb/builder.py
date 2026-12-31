from pathlib import Path
import networkx as nx

from graphdb.resolver import Resolver
from parsing.python_ast import parse_python_file
from ingestion.manifest import iter_source_files


EDGE_WEIGHTS = {
    "CALLS": 1.0,
    "IMPORTS": 0.75,
    "CONTAINS": 0.55,
    "INHERITS": 0.65,
    "TESTS": 0.70,
    "REFERENCE": 0.45,
}


def build_graph(repo_root: str | Path, commit_sha: str):
    repo_root = Path(repo_root).resolve()
    graph = nx.DiGraph()
    modules = []

    for path in iter_source_files(repo_root):
        if path.suffix != ".py":
            continue
        parsed = parse_python_file(path, repo_root)
        if parsed.syntax_error:
            continue
        modules.append(parsed)
        graph.add_node(
            f"module:{parsed.path}",
            kind="module",
            path=parsed.path,
            commit_sha=commit_sha,
        )
        for symbol in parsed.symbols:
            node_id = f"symbol:{parsed.path}:{symbol.qualified_name}"
            graph.add_node(
                node_id,
                kind=symbol.kind,
                name=symbol.qualified_name,
                path=parsed.path,
                start_line=symbol.start_line,
                end_line=symbol.end_line,
                parent=symbol.parent,
                commit_sha=commit_sha,
            )
            graph.add_edge(
                f"module:{parsed.path}", node_id,
                edge_type="CONTAINS", confidence="high", weight=0.55,
            )

        for imported in parsed.imports:
            graph.add_edge(
                f"module:{parsed.path}",
                f"import:{imported}",
                edge_type="IMPORTS",
                confidence="resolved" if "." in imported else "medium",
                weight=0.75,
            )

    resolver = Resolver(modules)

    def node_id(path: str, symbol: str) -> str:
        return f"symbol:{path}:{symbol}"

    def source_id(path: str, owner: str) -> str:
        return f"module:{path}" if owner == "<module>" else node_id(path, owner)

    def link(source: str, target: str, edge_type: str, confidence: str, line: int | None = None) -> None:
        # A call is stronger information than a reference or containment between the same pair.
        current = graph.get_edge_data(source, target)
        if source == target or (current and current["weight"] >= EDGE_WEIGHTS[edge_type]):
            return
        weight = EDGE_WEIGHTS[edge_type] if confidence == "high" else EDGE_WEIGHTS[edge_type] / 2
        graph.add_edge(source, target, edge_type=edge_type, confidence=confidence, weight=weight, line=line)

    for parsed in modules:
        for owner, target, line, _ in parsed.calls:
            found = resolver.resolve(parsed.path, owner, target)
            if found:
                link(source_id(parsed.path, owner), node_id(*found[0]), "CALLS", found[1], line)
        for owner, target, line in parsed.references:
            found = resolver.resolve(parsed.path, owner, target)
            if found and found[1] == "high" and graph.nodes[node_id(*found[0])]["kind"] != "method":
                link(source_id(parsed.path, owner), node_id(*found[0]), "REFERENCE", "high", line)
        for class_name in parsed.class_bases:
            for base in resolver.bases(parsed.path, class_name):
                link(node_id(parsed.path, class_name), node_id(*base), "INHERITS", "high")

    return graph, modules
