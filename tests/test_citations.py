from app.schemas import CodeEvidence
from investigation.verifier import strip_unknown_citations, verify_evidence


def test_invalid_citations_are_rejected(tmp_path):
    (tmp_path / "auth.py").write_text("def refresh():\n    pass\n", encoding="utf-8")
    base = {"repo_id": "r", "commit_sha": "abc", "excerpt": "x", "start_line": 1}
    good = CodeEvidence(evidence_id="E1", path="auth.py", end_line=2, **base)
    past_end = CodeEvidence(evidence_id="E2", path="auth.py", end_line=9, **base)
    missing = CodeEvidence(evidence_id="E3", path="gone.py", end_line=1, **base)

    verified, warnings = verify_evidence([good, past_end, missing], tmp_path)

    assert verified == [good]
    assert len(warnings) == 2
    assert strip_unknown_citations("Seen [E1] and [E7].", {"E1"}) == "Seen [E1] and."
