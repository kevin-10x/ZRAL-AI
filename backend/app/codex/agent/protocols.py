from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Protocol

from app.codex.agent.models import AgentTask, FastCheckResult


class DiffProposalProvider(Protocol):
    async def propose_unified_diff(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
    ) -> str:
        """Return a Git-style unified diff, with no prose or code fences."""


class AnalysisFastCheckModule(Protocol):
    async def run_fast_checks(
        self,
        *,
        workspace: Path,
        task: AgentTask,
        file_changes: Mapping[str, str | None],
    ) -> Sequence[FastCheckResult]:
        """Run type-check and lint checks against an isolated proposed workspace."""
