import tempfile
import subprocess
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles

from app.schemas import Report
from app.ui_api import WEB_DIR, router as ui_router
from ingestion.github_client import pin_local_repo, clone_public_repo, IngestionError
from graphdb.builder import build_graph
from retrieval.chunker import build_chunks
from investigation.workflow import InvestigationWorkflow

app = FastAPI(title="RepoMind API", version="1")
app.include_router(ui_router)
app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")


@app.post("/investigate", response_model=Report)
def investigate(repo: str, question: str):
    try:
        if Path(repo).is_absolute() and (Path(repo) / ".git").exists():
            repo_root, commit = pin_local_repo(repo, tempfile.gettempdir())
            repo_id = Path(repo).name
        else:
            repo_root, commit = clone_public_repo(repo, tempfile.gettempdir())
            repo_id = repo.rstrip("/").split("/")[-1].removesuffix(".git")
        graph, _ = build_graph(repo_root, commit)
        chunks = build_chunks(repo_root, commit, repo_id)
        workflow = InvestigationWorkflow(graph, chunks, commit, repo_id, repo_root)
        return workflow.investigate(repo_id, question)
    except (IngestionError, RuntimeError, OSError, subprocess.CalledProcessError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
