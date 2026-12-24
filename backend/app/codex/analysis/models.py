from dataclasses import dataclass, field
from typing import Literal


QualityGateName = Literal["eslint", "typescript", "semgrep"]
QualityGateStatus = Literal[
    "passed",
    "failed",
    "unavailable",
    "timed_out",
    "error",
    "not_applicable",
]
QualityReportStatus = Literal["passed", "blocked"]
_QUALITY_GATE_REPORT_SEAL = object()


@dataclass(frozen=True)
class QualityGateFinding:
    gate: QualityGateName
    status: QualityGateStatus
    summary: str
    diagnostics: tuple[str, ...] = ()
    command: tuple[str, ...] = ()
    exit_code: int | None = None
    duration_ms: int = 0


@dataclass(frozen=True)
class QualityGateReport:
    project_path: str
    status: QualityReportStatus
    findings: tuple[QualityGateFinding, ...]
    started_at: str
    completed_at: str
    _engine_seal: object | None = field(default=None, repr=False, compare=False)

    @property
    def build_allowed(self) -> bool:
        return self.status == "passed"

    def is_engine_report(self) -> bool:
        return self._engine_seal is _QUALITY_GATE_REPORT_SEAL


@dataclass(frozen=True)
class HumanQualityOverride:
    reviewer_id: str
    reason: str


@dataclass(frozen=True)
class BuildAuthorization:
    allowed: bool
    project_path: str
    quality_report: QualityGateReport
    waived_gates: tuple[QualityGateName, ...] = ()
    reviewer_id: str | None = None
    override_reason: str | None = None


class AnalysisInputError(ValueError):
    pass


class BuildBlockedError(RuntimeError):
    def __init__(
        self,
        message: str,
        *,
        blocked_gates: tuple[QualityGateName, ...],
    ) -> None:
        super().__init__(message)
        self.blocked_gates = blocked_gates
