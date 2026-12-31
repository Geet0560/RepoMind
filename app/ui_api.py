"""Presentation endpoints for the web UI.

Runs the same pipeline as POST /investigate, in the same order, while also
reporting progress and exposing the parsed repository for browsing.
"""

import logging
import mimetypes
import re
import subprocess
import tempfile
import threading
import time
import uuid
from collections import OrderedDict
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from graphdb.builder import build_graph
from ingestion.github_client import IngestionError, clone_public_repo, pin_local_repo
from ingestion.manifest import iter_source_files
from investigation.workflow import InvestigationWorkflow
from retrieval.chunker import build_chunks

WEB_DIR = Path(__file__).resolve().parent.parent / "web"
MAX_STORED_JOBS = 20
MAX_RUNNING_JOBS = 3
MAX_GRAPH_VIEW_NODES = 60

# The Windows registry can map .js to text/plain, which browsers refuse for modules.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/css", ".css")

logger = logging.getLogger("repomind.ui")
router = APIRouter()

_jobs: "OrderedDict[str, dict]" = OrderedDict()
_lock = threading.Lock()


class InvestigationRequest(BaseModel):
    repo: str = Field(min_length=1, max_length=500)
    question: str = Field(min_length=1, max_length=2000)


def normalize_repo(repo: str) -> str:
    repo = repo.strip()
    if Path(repo).is_absolute():
        return repo
    if repo.startswith("github.com/"):
        return f"https://{repo}"
    if re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        return f"https://github.com/{repo}"
    return repo


def graph_view(graph, evidence, limit: int = MAX_GRAPH_VIEW_NODES) -> dict:
    """Bounded neighbourhood (callers and callees) of the evidence symbols."""
    seeds: list[str] = []
    for item in evidence:
        node_id = f"symbol:{item.path}:{item.symbol}" if item.symbol else f"module:{item.path}"
        if node_id in graph and node_id not in seeds:
            seeds.append(node_id)

    candidates = []
    for seed in seeds:
        for source, target, data in [*graph.out_edges(seed, data=True), *graph.in_edges(seed, data=True)]:
            other = target if source == seed else source
            candidates.append((-data.get("weight", 0), len(candidates), other))

    selected = dict.fromkeys(seeds[:limit])
    for _, _, node_id in sorted(candidates):
        if len(selected) >= limit:
            break
        selected.setdefault(node_id)

    nodes = []
    for node_id in selected:
        data = graph.nodes[node_id]
        prefix, _, rest = node_id.partition(":")
        kind = data.get("kind") or prefix
        label = data.get("name") or (data.get("path") if kind == "module" else rest)
        nodes.append({
            "id": node_id,
            "kind": kind,
            "label": label,
            "path": data.get("path"),
            "start_line": data.get("start_line"),
            "end_line": data.get("end_line"),
            "seed": node_id in seeds,
        })
    edges = [
        {"source": source, "target": target, "type": data.get("edge_type"), "line": data.get("line"),
         "confidence": data.get("confidence")}
        for source, target, data in graph.edges(data=True)
        if source in selected and target in selected
    ]
    return {"nodes": nodes, "edges": edges}


def _workspace(repo_root: str, graph, modules, chunks, report) -> dict:
    root = Path(repo_root).resolve()
    symbols = {
        module.path: [
            {"name": s.qualified_name, "kind": s.kind, "start_line": s.start_line, "end_line": s.end_line}
            for s in module.symbols
        ]
        for module in modules
    }
    paths = sorted(path.relative_to(root).as_posix() for path in iter_source_files(root))
    return {
        "files": [{"path": path, "symbols": symbols.get(path, [])} for path in paths],
        "graph": graph_view(graph, report.evidence),
        "stats": {
            "files": len(paths),
            "modules": len(modules),
            "symbols": sum(len(items) for items in symbols.values()),
            "chunks": len(chunks),
            "call_links": sum(1 for *_, d in graph.edges(data=True) if d.get("edge_type") == "CALLS"),
        },
    }


def _friendly_error(exc: Exception) -> str:
    if isinstance(exc, IngestionError):
        return str(exc)
    if isinstance(exc, subprocess.CalledProcessError):
        return (
            "The repository could not be cloned. Check the address, and that it is public "
            "or that your GitHub token can access it."
        )
    return f"The investigation stopped unexpectedly ({type(exc).__name__}). See the server log for details."


def _run(job: dict, repo: str, question: str) -> None:
    def enter(stage: str) -> None:
        with _lock:
            job["stage"] = stage

    try:
        enter("clone")
        if Path(repo).is_absolute() and (Path(repo) / ".git").exists():
            repo_root, commit = pin_local_repo(repo, tempfile.gettempdir())
            repo_id = Path(repo).name
        else:
            repo_root, commit = clone_public_repo(repo, tempfile.gettempdir())
            repo_id = repo.rstrip("/").split("/")[-1].removesuffix(".git")
        with _lock:
            job["commit_sha"] = commit

        enter("graph")
        graph, modules = build_graph(repo_root, commit)
        enter("index")
        chunks = build_chunks(repo_root, commit, repo_id)
        enter("investigate")
        report = InvestigationWorkflow(graph, chunks, commit, repo_id, repo_root).investigate(repo_id, question)
        workspace = _workspace(repo_root, graph, modules, chunks, report)

        with _lock:
            job.update(
                status="complete",
                report=report.model_dump(),
                workspace=workspace,
                _root=repo_root,
                finished_at=time.time(),
            )
    except Exception as exc:
        logger.exception("Investigation failed")
        with _lock:
            job.update(status="failed", error=_friendly_error(exc), finished_at=time.time())


def _public(job: dict, include_workspace: bool = True) -> dict:
    hidden = set() if include_workspace else {"workspace"}
    return {k: v for k, v in job.items() if not k.startswith("_") and k not in hidden}


def _get_job(job_id: str) -> dict:
    job = _jobs.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="This workspace is no longer available.")
    return job


@router.get("/", include_in_schema=False)
def index():
    return FileResponse(
        WEB_DIR / "index.html",
        headers={
            "Content-Security-Policy": (
                "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                "object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
            )
        },
    )


@router.post("/api/investigations", status_code=202)
def start_investigation(request: InvestigationRequest):
    repo = normalize_repo(request.repo)
    question = request.question.strip()
    if not question:
        raise HTTPException(status_code=422, detail="Enter a question.")

    job = {
        "id": uuid.uuid4().hex,
        "status": "running",
        "stage": "clone",
        "repo_input": request.repo.strip(),
        "repo_url": repo.removesuffix("/").removesuffix(".git") if repo.startswith("https://") else None,
        "question": question,
        "commit_sha": None,
        "report": None,
        "workspace": None,
        "error": None,
        "started_at": time.time(),
        "finished_at": None,
    }
    with _lock:
        if sum(j["status"] == "running" for j in _jobs.values()) >= MAX_RUNNING_JOBS:
            raise HTTPException(status_code=429, detail="Several investigations are still running. Try again shortly.")
        _jobs[job["id"]] = job
        finished = [key for key, value in _jobs.items() if value["status"] != "running"]
        for key in finished[: max(0, len(_jobs) - MAX_STORED_JOBS)]:
            del _jobs[key]

    threading.Thread(target=_run, args=(job, repo, question), daemon=True).start()
    return {"id": job["id"]}


@router.get("/api/investigations/{job_id}")
def get_investigation(job_id: str, workspace: bool = True):
    job = _get_job(job_id)
    with _lock:
        return {**_public(job, workspace), "server_time": time.time()}


@router.get("/api/investigations/{job_id}/file")
def get_file(job_id: str, path: str):
    job = _get_job(job_id)
    # Only paths from the parsed manifest can be read, which rules out traversal.
    known = {item["path"] for item in (job["workspace"] or {}).get("files", [])}
    if path not in known:
        raise HTTPException(status_code=404, detail="File is not part of this snapshot.")
    try:
        content = (Path(job["_root"]) / path).read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise HTTPException(status_code=404, detail="File could not be read.") from exc
    return {"path": path, "content": content}
