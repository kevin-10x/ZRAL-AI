from dataclasses import dataclass
from datetime import datetime
from typing import Literal


EvidenceKind = Literal[
    "coverage-report",
    "run-log",
    "scan-output",
    "trace",
]
TestResultStatus = Literal["pass", "fail", "error", "skipped"]
FailureClassification = Literal[
    "assertion_failure",
    "execution_error",
    "environment_error",
    "formal_invariant_violation",
    "skipped",
]


@dataclass(frozen=True)
class ArtefactReference:
    artefact_id: str
    version: str
    kind: str | None = None
    content_hash: str | None = None

    def __post_init__(self) -> None:
        if not self.artefact_id.strip():
            raise ValueError("Artefact reference requires an artefact id.")
        if not self.version.strip():
            raise ValueError("Artefact reference requires an artefact version.")


@dataclass(frozen=True)
class Evidence:
    evidence_id: str
    kind: EvidenceKind
    uri: str
    producer: str
    content_hash: str | None = None

    def __post_init__(self) -> None:
        if not self.evidence_id.strip():
            raise ValueError("Evidence requires an id.")
        if not self.uri.strip():
            raise ValueError("Evidence requires a URI.")
        if not self.producer.strip():
            raise ValueError("Evidence requires a machine producer.")


@dataclass(frozen=True)
class QualityReportEntry:
    entry_id: str
    summary: str
    evidence: tuple[Evidence, ...]

    def __post_init__(self) -> None:
        if not self.entry_id.strip():
            raise ValueError("Quality report entry requires an id.")
        if not self.summary.strip():
            raise ValueError("Quality report entry requires a summary.")
        if not self.evidence:
            raise ValueError("Quality report entries require attached evidence.")


@dataclass(frozen=True)
class TestCase:
    __test__ = False

    test_case_id: str
    name: str
    description: str
    source_artefacts: tuple[ArtefactReference, ...] = ()
    tags: tuple[str, ...] = ()


@dataclass(frozen=True)
class TestSuite:
    __test__ = False

    suite_id: str
    name: str
    test_cases: tuple[TestCase, ...]


@dataclass(frozen=True)
class TestResult:
    __test__ = False

    test_case_id: str
    status: TestResultStatus
    duration_ms: int
    failure_classification: FailureClassification | None = None
    message: str | None = None
    evidence: tuple[Evidence, ...] = ()
    originating_artefacts: tuple[ArtefactReference, ...] = ()

    def __post_init__(self) -> None:
        if self.duration_ms < 0:
            raise ValueError("Test result duration cannot be negative.")
        if self.status == "pass" and self.failure_classification is not None:
            raise ValueError("Passing test results cannot have a failure classification.")
        if self.status == "skipped" and self.failure_classification != "skipped":
            raise ValueError("Skipped test results must be classified as skipped.")
        if self.status in ("fail", "error") and self.failure_classification is None:
            raise ValueError("Failing test results require a failure classification.")
        if (
            self.failure_classification == "formal_invariant_violation"
            and not self.originating_artefacts
        ):
            raise ValueError(
                "Formal invariant violations require originating artefact references."
            )


@dataclass(frozen=True)
class TestRun:
    __test__ = False

    run_id: str
    suite_id: str
    started_at: datetime
    completed_at: datetime
    results: tuple[TestResult, ...]
    evidence: tuple[Evidence, ...] = ()
    human_approval_required: bool = True


@dataclass(frozen=True)
class DefectReport(QualityReportEntry):
    severity: Literal["critical", "high", "medium", "low"]
    classification: FailureClassification
    originating_artefacts: tuple[ArtefactReference, ...] = ()

    def __post_init__(self) -> None:
        super().__post_init__()
        if (
            self.classification == "formal_invariant_violation"
            and not self.originating_artefacts
        ):
            raise ValueError(
                "Formal invariant defects require originating artefact references."
            )
