from investigation.llm import normalize_string_list
from app.schemas import Report


def test_normalize_string_list_handles_object_values():
    alternatives = [
        {"explanation": "Persistence is not established.", "status": "insufficient_evidence"}
    ]
    steps = [
        {"step": "Search for chat storage."},
        {"step": "Check session serialization."},
    ]

    assert normalize_string_list(alternatives, ("explanation", "alternative")) == [
        "Persistence is not established."
    ]
    assert normalize_string_list(steps, ("step", "action")) == [
        "Search for chat storage.",
        "Check session serialization.",
    ]


def test_normalize_string_list_handles_plain_string():
    assert normalize_string_list("Static evidence is limited.", ("limitation",)) == [
        "Static evidence is limited."
    ]


def test_report_contains_verdict_fields():
    report = Report(
        repo="owner/repo",
        commit_sha="abc123",
        question="Does chat history persist?",
        investigation_type="architecture",
        summary="No persistence evidence was retrieved.",
        final_verdict="not_present",
        confidence="medium",
        explanation="The cited code appears to keep data only for the current request.",
    )
    assert report.final_verdict == "not_present"
    assert report.confidence == "medium"
    assert report.explanation
