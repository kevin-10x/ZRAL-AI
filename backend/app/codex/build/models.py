from dataclasses import dataclass
from typing import Literal

from app.codex.analysis.models import BuildAuthorization, QualityGateReport


BuildStatus = Literal[
    "succeeded",
    "succeeded_with_waiver",
    "failed",
    "blocked",
]
DockerResultStatus = Literal[
    "passed",
    "booted",
    "exited",
    "failed",
    "timed_out",
    "unavailable",
    "error",
]
BuildPhase = Literal["build", "boot"]
BuildPhaseStatus = Literal[
    "passed",
    "booted",
    "exited",
    "failed",
    "timed_out",
    "unavailable",
    "error",
]


@dataclass(frozen=True)
class BuildPhaseResult:
    phase: BuildPhase
    status: BuildPhaseStatus
    command: tuple[str, ...]
    exit_code: int | None
    logs: str
    logs_truncated: bool
    duration_ms: int
    summary: str


@dataclass(frozen=True)
class InvariantRuntimeTrace:
    phase: BuildPhase
    message: str
    trace: tuple[str, ...]


@dataclass(frozen=True)
class BuildReport:
    id: str
    project_path: str
    verified_snapshot_hash: str | None
    status: BuildStatus
    quality_report: QualityGateReport | None
    authorization: BuildAuthorization | None
    build: BuildPhaseResult | None
    boot: BuildPhaseResult | None
    invariant_traces: tuple[InvariantRuntimeTrace, ...]
    warnings: tuple[str, ...]
    failure_reason: str | None
    started_at: str
    completed_at: str
    human_approval_required: bool = True


class BuildInputError(ValueError):
    pass
