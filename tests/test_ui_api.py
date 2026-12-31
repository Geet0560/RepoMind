import subprocess
import time

from fastapi.testclient import TestClient

from app import ui_api
from app.api import app

client = TestClient(app)


def _make_repo(root):
    root.mkdir()
    (root / "chat.py").write_text(
        "def save_history(messages):\n    return messages\n\n\ndef answer(question):\n    return save_history([question])\n",
        encoding="utf-8",
    )
    (root / ".env").write_text("SECRET=1\n", encoding="utf-8")
    git = ["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@example.com"]
    for command in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "init"]):
        subprocess.run([*git, *command], check=True)


def test_job_returns_report_workspace_and_only_manifest_files(tmp_path, monkeypatch):
    monkeypatch.setattr("investigation.workflow.generate_grounded_report", lambda *_, **__: None)
    monkeypatch.setattr(ui_api.tempfile, "gettempdir", lambda: str(tmp_path / "clones"))
    _make_repo(tmp_path / "source")

    job_id = client.post(
        "/api/investigations", json={"repo": str(tmp_path / "source"), "question": "Is chat history saved?"}
    ).json()["id"]
    deadline = time.time() + 30
    while (job := client.get(f"/api/investigations/{job_id}").json())["status"] == "running":
        assert time.time() < deadline
        time.sleep(0.1)

    assert job["status"] == "complete", job["error"]
    assert job["report"]["evidence"]
    assert not any(key.startswith("_") for key in job)
    assert [f["path"] for f in job["workspace"]["files"]] == ["chat.py"]
    assert any(edge["type"] == "CALLS" for edge in job["workspace"]["graph"]["edges"])

    url = f"/api/investigations/{job_id}/file"
    assert "save_history" in client.get(url, params={"path": "chat.py"}).json()["content"]
    for path in (".env", "../source/.env", ".git/config"):
        assert client.get(url, params={"path": path}).status_code == 404


def test_repo_shorthand_matches_streamlit_behaviour():
    assert ui_api.normalize_repo(" owner/repo ") == "https://github.com/owner/repo"
    assert ui_api.normalize_repo("github.com/owner/repo") == "https://github.com/owner/repo"
    assert ui_api.normalize_repo("https://github.com/owner/repo") == "https://github.com/owner/repo"


def test_unsupported_host_fails_with_readable_message():
    job_id = client.post("/api/investigations", json={"repo": "https://example.com/x", "question": "q"}).json()["id"]
    deadline = time.time() + 10
    while (job := client.get(f"/api/investigations/{job_id}").json())["status"] == "running":
        assert time.time() < deadline
        time.sleep(0.05)
    assert job["status"] == "failed"
    assert "Only GitHub" in job["error"]


def test_ui_is_served_with_static_assets():
    assert "RepoMind" in client.get("/").text
    script = client.get("/static/js/main.js")
    assert script.status_code == 200
    assert script.headers["content-type"].startswith("text/javascript")
