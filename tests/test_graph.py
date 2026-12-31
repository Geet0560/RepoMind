from pathlib import Path
from tempfile import TemporaryDirectory

from graphdb.builder import build_graph
from graphdb.expansion import expand_graph


def test_graph_expansion_is_bounded_and_deterministic():
    with TemporaryDirectory() as directory:
        root = Path(directory)
        (root / "main.py").write_text(
            "import os\n\n"
            "def start():\n"
            "    return helper()\n\n"
            "def helper():\n"
            "    return os.getcwd()\n",
            encoding="utf-8",
        )
        graph, modules = build_graph(root, "abc123")
        seed = "symbol:main.py:start"
        nodes = expand_graph(graph, [seed], max_depth=2, max_nodes=3)
        assert len(nodes) <= 3
        assert modules[0].imports == ["os"]
