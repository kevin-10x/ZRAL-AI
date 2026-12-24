from dataclasses import dataclass
from typing import Literal

from app.codex.build.models import BuildReport
from app.codex.testing.models import TestGenerationWarning
from app.qa.foundation.models import TestRun


IntegrationRunStatus = Literal["passed", "failed", "blocked"]


@dataclass(frozen=True)
class IntegrationRunReport:
    status: IntegrationRunStatus
    test_run: TestRun
    build_report: BuildReport | None
    generation_warnings: tuple[TestGenerationWarning, ...]
    failure_reason: str | None = None
    human_approval_required: bool = True
