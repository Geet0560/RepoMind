from typing import Literal
from pydantic import BaseModel, Field


class CodeEvidence(BaseModel):
    evidence_id: str
    repo_id: str
    commit_sha: str
    path: str
    symbol: str | None = None
    start_line: int
    end_line: int
    excerpt: str
    edge_type: str | None = None
    edge_confidence: str | None = None


class Hypothesis(BaseModel):
    claim: str
    status: Literal["supported", "uncertain", "disconfirmed"]
    supporting_evidence: list[str] = Field(default_factory=list)
    disconfirming_evidence: list[str] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)


class Report(BaseModel):
    repo: str
    commit_sha: str
    question: str
    investigation_type: str
    summary: str
    final_verdict: str = "insufficient_evidence"
    confidence: Literal["high", "medium", "low"] = "low"
    explanation: str = ""
    root_cause_hypotheses: list[Hypothesis] = Field(default_factory=list)
    execution_paths: list[list[str]] = Field(default_factory=list)
    evidence: list[CodeEvidence] = Field(default_factory=list)
    alternative_explanations: list[str] = Field(default_factory=list)
    recommended_debugging_steps: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    pipeline_version: str = "mvp-1"
