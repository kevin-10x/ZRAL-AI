from dataclasses import dataclass
from typing import Literal

from app.codex.build.models import BuildReport
from app.qa.foundation.models import Evidence


PerformanceRunStatus = Literal[
    "within_capacity",
    "degraded",
    "incomplete",
    "blocked",
]


@dataclass(frozen=True)
class PerformanceStageResult:
    concurrency: int
    duration_seconds: float
    request_count: int
    successful_requests: int
    error_count: int
    throughput_rps: float
    error_rate: float
    p50_latency_ms: float | None
    p95_latency_ms: float | None
    p99_latency_ms: float | None
    degraded: bool
    degradation_reasons: tuple[str, ...]
    evidence: tuple[Evidence, ...]

    def __post_init__(self) -> None:
        if not self.evidence:
            raise ValueError("Performance stage results require attached evidence.")


@dataclass(frozen=True)
class CapacityReport:
    tested_concurrency_levels: tuple[int, ...]
    degraded_at_concurrency: int | None
    degraded_at_throughput_rps: float | None
    max_stable_concurrency: int | None
    max_stable_throughput_rps: float | None
    max_p95_latency_ms: float
    max_error_rate: float
    request_limit_reached: bool
    conclusion: str
    evidence: tuple[Evidence, ...]

    def __post_init__(self) -> None:
        if not self.evidence:
            raise ValueError("Capacity reports require attached evidence.")


@dataclass(frozen=True)
class PerformanceRunReport:
    run_id: str
    status: PerformanceRunStatus
    build_report: BuildReport | None
    stages: tuple[PerformanceStageResult, ...]
    capacity_report: CapacityReport | None
    started_at: str
    completed_at: str
    evidence: tuple[Evidence, ...]
    failure_reason: str | None = None
    human_approval_required: bool = True
