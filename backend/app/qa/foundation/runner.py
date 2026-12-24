from pathlib import Path
from typing import Protocol

from app.qa.foundation.models import TestRun


class TestRunner(Protocol):
    def run(
        self,
        project_path: str | Path,
        *,
        run_id: str | None = None,
    ) -> TestRun:
        """Run the module's tests for a project and return machine-produced results."""
