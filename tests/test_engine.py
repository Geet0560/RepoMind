from graphdb.builder import build_graph
from investigation import workflow as workflow_module
from retrieval.bm25 import tokenize
from retrieval.chunker import build_chunks


def _write(root, files):
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def _edges(graph, kind):
    return {
        (source.split(":", 2)[-1], target.split(":", 2)[-1])
        for source, target, data in graph.edges(data=True)
        if data["edge_type"] == kind
    }


def test_calls_follow_imports_and_class_hierarchy_without_guessing(tmp_path):
    _write(tmp_path, {
        "pkg/__init__.py": "",
        "pkg/errors.py": "class BadData:\n    def __init__(self):\n        pass\n",
        "pkg/signer.py": "class Signer:\n    def __init__(self):\n        pass\n\n    def get(self):\n        pass\n",
        "pkg/rules.py": "def allowed(user):\n    return True\n",
        "pkg/app.py": (
            "from pkg.errors import BadData\n"
            "from . import rules\n\n"
            "class Child(BadData):\n"
            "    def __init__(self):\n"
            "        super().__init__()\n\n"
            "def route(data, depends):\n"
            "    data.get('x')\n"
            "    depends(rules.allowed)\n"
            "    return rules.allowed(data)\n"
        ),
    })
    graph, _ = build_graph(tmp_path, "abc")

    calls = _edges(graph, "CALLS")
    assert ("Child.__init__", "BadData.__init__") in calls
    assert ("route", "allowed") in calls
    assert not any(target in {"Signer.__init__", "Signer.get"} for _, target in calls)
    assert ("Child", "BadData") in _edges(graph, "INHERITS")


def test_chunks_keep_every_line_including_long_functions_and_script_code(tmp_path):
    body = "".join(f"    step_{i} = {i}\n" for i in range(200))
    _write(tmp_path, {
        "long.py": f"@route('/x')\ndef long():\n{body}    return 'END_MARKER'\n",
        "script.py": "import streamlit as st\nquery = st.text_input('q')\nAPI_KEY = 'gsk_abcdefghijklmnop123456'\n",
    })
    chunks = build_chunks(tmp_path, "abc", "r")

    long = [c for c in chunks if c["symbol"] == "long"]
    assert long[0]["start_line"] == 1 and long[0]["source"].startswith("@route")
    assert "END_MARKER" in long[-1]["source"]
    assert all(c["end_line"] - c["start_line"] + 1 == len(c["source"].split("\n")) for c in long)
    script = next(c for c in chunks if c["path"] == "script.py")
    assert "text_input" in script["source"]
    assert "gsk_abc" not in script["source"]
    for chunk in chunks:
        assert chunk["end_line"] <= len((tmp_path / chunk["path"]).read_text(encoding="utf-8").splitlines())


def test_identifiers_are_searchable_by_their_parts():
    assert {"check", "password", "reset"} <= set(tokenize("checkPassword reset_passwords"))


def test_workflow_adds_graph_neighbours_and_asks_again_when_told(tmp_path, monkeypatch):
    _write(tmp_path, {
        "views.py": "from perms import guard\n\ndef delete_article(user):\n    guard(user)\n",
        "perms.py": "def guard(user):\n    raise PermissionError\n",
        "other.py": "def unrelated_helper():\n    return 1\n",
        **{f"filler{i}.py": f"def filler_{i}():\n    return '{'x' * 900}'\n" for i in range(6)},
    })
    monkeypatch.setattr(workflow_module.get_settings(), "max_context_chars", 2500)
    calls = []

    def fake_model(question, evidence, **context):
        calls.append([item.path for item in evidence])
        if len(calls) == 1:
            return {"final_verdict": "insufficient_evidence", "need": ["unrelated_helper"]}
        return {"final_verdict": "confirmed", "confidence": "high", "explanation": "Guarded [E1] [E99]."}

    monkeypatch.setattr(workflow_module, "generate_grounded_report", fake_model)
    graph, _ = build_graph(tmp_path, "abc")
    chunks = build_chunks(tmp_path, "abc", "r")

    report = workflow_module.InvestigationWorkflow(graph, chunks, "abc", "r", str(tmp_path)).investigate(
        "r", "What happens on delete article?"
    )

    assert {"views.py", "perms.py"} <= set(calls[0])
    assert len(calls) == 2 and "other.py" in calls[1]
    assert report.final_verdict == "confirmed"
    assert "E99" not in report.explanation
