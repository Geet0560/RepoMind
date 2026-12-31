from pathlib import Path

EXCLUDED = {".git", ".venv", "venv", "node_modules", "__pycache__", "dist", "build"}
ALLOWED = {".py", ".md", ".toml", ".yaml", ".yml", ".json"}


def iter_source_files(root: Path, max_file_bytes: int = 500_000):
    root = root.resolve()
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if any(part in EXCLUDED for part in path.parts):
            continue
        if path.suffix.lower() not in ALLOWED:
            continue
        resolved = path.resolve()
        if resolved != root and root not in resolved.parents:
            continue
        if path.is_symlink():
            continue
        try:
            if path.stat().st_size > max_file_bytes:
                continue
        except OSError:
            continue
        yield path
