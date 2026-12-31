"""Splits a repository into contiguous, line-accurate chunks.

Nothing is truncated: long definitions become overlapping windows, and code
outside any function or class (scripts, app setup) gets chunks of its own.
"""

import re
from pathlib import Path, PurePosixPath

from ingestion.manifest import iter_source_files
from parsing.python_ast import parse_python_file

WINDOW_LINES = 60
WINDOW_OVERLAP = 10
MAX_DOC_BYTES = 60_000
TEST_PATH = re.compile(r"(^|/)(tests?|testing)(/|_)|(^|/)(test_[^/]*|conftest)\.py$|_test\.py$|(^|/)tests\.py$")

SECRET = re.compile(
    r"""(?ix)
    (\b(?:gsk_|ghp_|github_pat_|sk-|sk_live_|AKIA)[A-Za-z0-9_\-]{12,})
    | ((?:api[_-]?key|secret[_-]?key|secret|password|passwd|token)["']?\s*[:=]\s*["'])([^"'\s]{8,})(["'])
    """
)


def redact(text: str) -> str:
    return SECRET.sub(lambda m: "[REDACTED]" if m[1] else f"{m[2]}[REDACTED]{m[4]}", text)


def _windows(first: int, last: int):
    start = first
    while True:
        end = min(last, start + WINDOW_LINES - 1)
        yield start, end
        if end >= last:
            return
        start = end - WINDOW_OVERLAP + 1


def _doc_paths(root: Path):
    for path in iter_source_files(root):
        if path.suffix.lower() in {".md", ".toml", ".yaml", ".yml", ".json"}:
            yield path
    yield from (p for p in sorted(root.glob("requirements*.txt")) if p.is_file() and not p.is_symlink())


def build_chunks(repo_root: str | Path, commit_sha: str, repo_id: str):
    root = Path(repo_root).resolve()
    chunks = []

    def add(path: str, lines: list[str], first: int, last: int, symbol: str | None, kind: str):
        while last > first and not lines[last - 1].strip():
            last -= 1
        for start, end in _windows(first, last):
            source = redact("\n".join(lines[start - 1:end]))
            if not source.strip():
                continue
            chunks.append({
                "chunk_id": f"{repo_id}:{commit_sha}:{path}:{start}-{end}:{symbol or kind}",
                "repo_id": repo_id,
                "commit_sha": commit_sha,
                "path": path,
                "symbol": symbol,
                "kind": kind,
                "language": "python" if path.endswith(".py") else "text",
                "start_line": start,
                "end_line": end,
                "is_test": bool(TEST_PATH.search(path)),
                "text": f"{path}\n{symbol or ''}\n{source}",
                "source": source,
            })

    for path in iter_source_files(root):
        if path.suffix != ".py":
            continue
        parsed = parse_python_file(path, root)
        if parsed.syntax_error:
            continue
        lines = parsed.source.rstrip("\n").split("\n")
        classes = {s.qualified_name for s in parsed.symbols if s.kind == "class"}
        functions = {s.qualified_name for s in parsed.symbols if s.kind != "class"}
        covered: set[int] = set()
        for symbol in sorted(parsed.symbols, key=lambda s: s.start_line):
            if symbol.parent is None:
                covered.update(range(symbol.start_line, symbol.end_line + 1))
            if symbol.parent in functions:
                continue  # already inside the enclosing function's chunk
            end = symbol.end_line
            if symbol.qualified_name in classes:
                # Class header only (docstring, attributes); members are chunked separately.
                members = [s.start_line for s in parsed.symbols if s.parent == symbol.qualified_name]
                if members:
                    end = max(symbol.start_line, min(members) - 1)
            add(parsed.path, lines, symbol.start_line, end, symbol.qualified_name, symbol.kind)

        block_start = None
        for number in range(1, len(lines) + 2):
            outside = number <= len(lines) and number not in covered
            if outside and block_start is None and lines[number - 1].strip():
                block_start = number
            elif not outside and block_start is not None:
                add(parsed.path, lines, block_start, number - 1, None, "module")
                block_start = None

    for path in _doc_paths(root):
        relative = PurePosixPath(path.relative_to(root).as_posix())
        if relative.name.endswith((".lock", "-lock.json", "lock.yaml")) or path.stat().st_size > MAX_DOC_BYTES:
            continue
        lines = path.read_text(encoding="utf-8", errors="replace").rstrip("\n").split("\n")
        add(str(relative), lines, 1, len(lines), None, "doc")
    return chunks
