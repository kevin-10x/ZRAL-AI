from dataclasses import dataclass
from datetime import datetime

from app.codex.agent.models import AgentProposal
from app.qa.foundation.models import Evidence, FailureClassification


@dataclass(frozen=True)
class SourceLocation:
    path: str
    line: int
    function: str | None
    runtime: str
    evidence_id: str


@dataclass(frozen=True)
class DiagnosisFinding:
    test_case_id: str
    classification: FailureClassification
    summary: str
    most_likely_failure_point: SourceLocation | None
    stack_trace_analysis: tuple[str, ...]
    recommended_fix: str
    fix_proposal: AgentProposal | None
    fix_proposal_error: str | None
    evidence: tuple[Evidence, ...]

    def __post_init__(self) -> None:
        if not self.evidence:
            raise ValueError("Diagnosis findings require attached Evidence.")
        if self.fix_proposal is not None and not self.fix_proposal.unified_diff:
            raise ValueError("Fix proposals must contain a reviewable unified diff.")


@dataclass(frozen=True)
class DiagnosisReport:
    test_run_id: str
    findings: tuple[DiagnosisFinding, ...]
    created_at: datetime
    evidence: tuple[Evidence, ...]
    evidence_warnings: tuple[str, ...] = ()
    human_approval_required: bool = True

    def __post_init__(self) -> None:
        if not self.findings:
            raise ValueError("Diagnosis reports require at least one failure finding.")
        if not self.evidence:
            raise ValueError("Diagnosis reports require attached Evidence.")
