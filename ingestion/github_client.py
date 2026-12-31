import hashlib
import os
import shutil
import subprocess
import base64
import uuid
from pathlib import Path

from app.config import get_settings


class IngestionError(RuntimeError):
    pass


def pin_local_repo(repo_path: str | Path, output_root: str | Path) -> tuple[str, str]:
    source = Path(repo_path).resolve()
    if not source.exists() or not (source / ".git").exists():
        raise IngestionError("A local Git repository is required.")

    commit = subprocess.run(
        ["git", "-C", str(source), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    repo_id = hashlib.sha256(str(source).encode("utf-8")).hexdigest()[:12]
    output_root = Path(output_root).resolve()
    output_root.mkdir(parents=True, exist_ok=True)
    target = output_root / repo_id
    if target.exists():
        target = target.with_name(f"{repo_id}-{uuid.uuid4().hex[:8]}")
    subprocess.run(
        ["git", "clone", "--quiet", "--no-hardlinks", str(source), str(target)],
        check=True,
    )
    subprocess.run(
        ["git", "-C", str(target), "checkout", "--quiet", commit],
        check=True,
    )
    return str(target), commit


def clone_public_repo(url: str, output_root: str | Path) -> tuple[str, str]:
    if not (url.startswith("https://github.com/") or url.startswith("http://github.com/")):
        raise IngestionError("Only GitHub HTTPS/HTTP URLs are supported in MVP ingestion.")
    output_root = Path(output_root).resolve()
    output_root.mkdir(parents=True, exist_ok=True)
    name = url.rstrip("/").split("/")[-1].removesuffix(".git")
    target = output_root / f"{name}-{uuid.uuid4().hex[:8]}"
    env = os.environ.copy()
    token = os.getenv("GITHUB_TOKEN", "").strip() or get_settings().github_token
    if token:
        credential = base64.b64encode(f"x-access-token:{token}".encode("utf-8")).decode("ascii")
        env["GIT_CONFIG_COUNT"] = "1"
        env["GIT_CONFIG_KEY_0"] = "http.extraheader"
        env["GIT_CONFIG_VALUE_0"] = f"AUTHORIZATION: basic {credential}"
    subprocess.run(
        ["git", "clone", "--quiet", "--filter=blob:none", url, str(target)],
        check=True,
        env=env,
        timeout=300,
    )
    commit = subprocess.run(
        ["git", "-C", str(target), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    return str(target), commit
