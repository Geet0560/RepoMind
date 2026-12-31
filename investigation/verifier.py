import re
from pathlib import Path

from app.schemas import CodeEvidence


def strip_unknown_citations(text: str, known: set[str]) -> str:
    """Removes citations of evidence that was never supplied or failed verification."""
    text = re.sub(r"\bE\d+\b", lambda m: m[0] if m[0] in known else "", text)
    return re.sub(r" ?\[[\s,;]*\]", "", text).strip()


def verify_evidence(
    evidence: list[CodeEvidence],
    repo_root: str | Path,
) -> tuple[list[CodeEvidence], list[str]]:
    root = Path(repo_root).resolve()
    verified: list[CodeEvidence] = []
    warnings: list[str] = []

    for item in evidence:
        file_path = (root / item.path).resolve()
        if root not in file_path.parents:
            warnings.append(f"{item.evidence_id}: path escapes repository root")
            continue
        if not file_path.is_file():
            warnings.append(f"{item.evidence_id}: cited file does not exist")
            continue
        try:
            line_count = len(file_path.read_text(encoding="utf-8").splitlines())
        except (OSError, UnicodeDecodeError):
            warnings.append(f"{item.evidence_id}: cited file cannot be read")
            continue
        if item.start_line < 1 or item.end_line < item.start_line or item.end_line > line_count:
            warnings.append(f"{item.evidence_id}: invalid pinned line range")
            continue
        verified.append(item)

    return verified, warnings
