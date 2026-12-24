import asyncio
import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from app.codex.agent import (
    AgentInputError,
    AgentTask,
    CodingAgent,
    FastCheckResult,
    ProposalStatus,
)
from app.codex.foundation import ArtefactInspector, ArtefactReport


class FakeProvider:
    def __init__(self, unified_diff: str) -> None:
        self.unified_diff = unified_diff
        self.system_prompts: list[str] = []
        self.user_prompts: list[str] = []

    async def propose_unified_diff(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
    ) -> str:
        self.system_prompts.append(system_prompt)
        self.user_prompts.append(user_prompt)
        return self.unified_diff


class FakeAnalysisModule:
    def __init__(self, results: tuple[FastCheckResult, ...]) -> None:
        self.results = results
        self.calls: list[tuple[Path, AgentTask, dict[str, str | None]]] = []

    async def run_fast_checks(
        self,
        *,
        workspace: Path,
        task: AgentTask,
        file_changes: dict[str, str | None],
    ) -> tuple[FastCheckResult, ...]:
        self.calls.append((workspace, task, file_changes))
        return self.results


def _passing_checks() -> tuple[FastCheckResult, ...]:
    return (
        FastCheckResult("type_check", "passed", "Type check passed."),
        FastCheckResult("lint", "passed", "Lint passed."),
    )


def _task() -> AgentTask:
    return AgentTask(
        id="task-1",
        title="Update greeting",
        description="Change the greeting to say hello.",
        target_files=("src/main.ts",),
    )


def _diff(path: str = "src/main.ts", old: str = "old", new: str = "new") -> str:
    return (
        f"diff --git a/{path} b/{path}\n"
        f"index 3367afd..c1b0730 100644\n"
        f"--- a/{path}\n"
        f"+++ b/{path}\n"
        "@@ -1 +1 @@\n"
        f"-{old}\n"
        f"+{new}\n"
    )


def _workspace(tmp_path: Path) -> tuple[Path, Any]:
    source = tmp_path / "src" / "main.ts"
    source.parent.mkdir(parents=True)
    source.write_text("old\n", encoding="utf-8")
    return tmp_path, ArtefactInspector().inspect(tmp_path)


def test_passing_diff_is_pending_review_and_never_applied(tmp_path) -> None:
    workspace, report = _workspace(tmp_path)
    provider = FakeProvider(_diff())
    analysis = FakeAnalysisModule(_passing_checks())
    agent = CodingAgent(provider, analysis)

    proposal = asyncio.run(agent.propose(_task(), report))

    assert proposal.status is ProposalStatus.PENDING_REVIEW
    assert proposal.unified_diff.startswith("diff --git ")
    assert proposal.changed_files == ("src/main.ts",)
    assert [item.check_name for item in proposal.check_results] == [
        "type_check",
        "lint",
    ]
    assert analysis.calls[0][2] == {"src/main.ts": "new\n"}
    assert (workspace / "src" / "main.ts").read_text(encoding="utf-8") == "old\n"
    assert "unified diff only" in provider.system_prompts[0]
    assert proposal.input_warnings


def test_failed_fast_check_rejects_proposal_with_specific_reason(tmp_path) -> None:
    _, report = _workspace(tmp_path)
    failed_checks = (
        FastCheckResult("type_check", "failed", "Type mismatch.", ("line 1",)),
        FastCheckResult("lint", "passed", "Lint passed."),
    )
    agent = CodingAgent(FakeProvider(_diff()), FakeAnalysisModule(failed_checks))

    proposal = asyncio.run(agent.propose(_task(), report))

    assert proposal.status is ProposalStatus.REJECTED
    assert proposal.rejection_reasons == ("type_check: Type mismatch.",)
    with pytest.raises(ValueError, match="await review"):
        agent.approve(proposal.id, "reviewer-1")


def test_missing_analysis_module_fails_closed(tmp_path) -> None:
    _, report = _workspace(tmp_path)
    agent = CodingAgent(FakeProvider(_diff()))

    proposal = asyncio.run(agent.propose(_task(), report))

    assert proposal.status is ProposalStatus.REJECTED
    assert {item.status for item in proposal.check_results} == {"unavailable"}
    assert len(proposal.rejection_reasons) == 2
    assert all("not configured" in item for item in proposal.rejection_reasons)


def test_diff_outside_declared_targets_is_rejected_without_checks(tmp_path) -> None:
    _, report = _workspace(tmp_path)
    analysis = FakeAnalysisModule(_passing_checks())
    agent = CodingAgent(
        FakeProvider(_diff(path="src/other.ts")),
        analysis,
    )

    proposal = asyncio.run(agent.propose(_task(), report))

    assert proposal.status is ProposalStatus.REJECTED
    assert proposal.unified_diff == ""
    assert "undeclared target file" in proposal.rejection_reasons[0]
    assert analysis.calls == []


def test_prose_or_code_fence_is_not_accepted_as_a_diff(tmp_path) -> None:
    _, report = _workspace(tmp_path)
    agent = CodingAgent(
        FakeProvider(f"```diff\n{_diff()}```"),
        FakeAnalysisModule(_passing_checks()),
    )

    proposal = asyncio.run(agent.propose(_task(), report))

    assert proposal.status is ProposalStatus.REJECTED
    assert proposal.unified_diff == ""
    assert "Git-style unified diff blocks" in proposal.rejection_reasons[0]


def test_approval_and_rejection_are_explicit_and_never_apply_changes(tmp_path) -> None:
    workspace, report = _workspace(tmp_path)
    agent = CodingAgent(FakeProvider(_diff()), FakeAnalysisModule(_passing_checks()))
    proposal = asyncio.run(agent.propose(_task(), report))

    approved = agent.approve(proposal.id, "human-1")

    assert approved.status is ProposalStatus.APPROVED
    assert approved.reviewer_id == "human-1"
    assert (workspace / "src" / "main.ts").read_text(encoding="utf-8") == "old\n"
    with pytest.raises(ValueError, match="await review"):
        agent.reject(proposal.id, "human-1", "Already approved.")


def test_stale_workspace_blocks_approval(tmp_path) -> None:
    workspace, report = _workspace(tmp_path)
    agent = CodingAgent(FakeProvider(_diff()), FakeAnalysisModule(_passing_checks()))
    proposal = asyncio.run(agent.propose(_task(), report))
    (workspace / "src" / "main.ts").write_text("changed elsewhere\n", encoding="utf-8")

    approved = agent.approve(proposal.id, "human-1")

    assert approved.status is ProposalStatus.REJECTED
    assert "proposal is stale" in approved.rejection_reasons[-1]


def test_reviewer_rejection_requires_reason_and_does_not_apply(tmp_path) -> None:
    workspace, report = _workspace(tmp_path)
    agent = CodingAgent(FakeProvider(_diff()), FakeAnalysisModule(_passing_checks()))
    proposal = asyncio.run(agent.propose(_task(), report))

    with pytest.raises(ValueError, match="reason is required"):
        agent.reject(proposal.id, "human-1", " ")
    rejected = agent.reject(proposal.id, "human-1", "Not the requested behavior.")

    assert rejected.status is ProposalStatus.REJECTED_BY_REVIEWER
    assert rejected.review_reason == "Not the requested behavior."
    assert (workspace / "src" / "main.ts").read_text(encoding="utf-8") == "old\n"


def test_fabricated_inspection_report_is_rejected(tmp_path) -> None:
    report = ArtefactReport(
        workspace_uri=str(tmp_path),
        present=(),
        missing=(),
        invalid=(),
    )
    agent = CodingAgent(FakeProvider(_diff()), FakeAnalysisModule(_passing_checks()))

    with pytest.raises(ValueError, match="ArtefactInspector report"):
        asyncio.run(agent.propose(_task(), report))


def test_unsafe_target_path_is_rejected_before_provider_call(tmp_path) -> None:
    _, report = _workspace(tmp_path)
    provider = FakeProvider(_diff())
    task = AgentTask(
        id="unsafe-task",
        title="Read outside workspace",
        description="Try a parent traversal path.",
        target_files=("../outside.ts",),
    )
    agent = CodingAgent(provider, FakeAnalysisModule(_passing_checks()))

    with pytest.raises(AgentInputError, match="safe relative path"):
        asyncio.run(agent.propose(task, report))

    assert provider.user_prompts == []


def test_symbolic_link_target_is_rejected(tmp_path) -> None:
    workspace, report = _workspace(tmp_path)
    (workspace / "src" / "link.ts").symlink_to(
        workspace / "src" / "main.ts"
    )
    task = AgentTask(
        id="symlink-task",
        title="Edit linked source",
        description="Edit a symlink target.",
        target_files=("src/link.ts",),
    )
    provider = FakeProvider(_diff(path="src/link.ts"))
    agent = CodingAgent(provider, FakeAnalysisModule(_passing_checks()))

    with pytest.raises(AgentInputError, match="symbolic links"):
        asyncio.run(agent.propose(task, report))

    assert provider.user_prompts == []


def test_approved_formal_context_is_supplied_to_proposal_provider(tmp_path) -> None:
    (tmp_path / "formal.json").write_text(
        json.dumps(
            {
                "artefact_status": "approved",
                "content": {
                    "state_variables": [],
                    "operations": [],
                    "invariants": [],
                    "states": [{"id": "ready"}],
                    "transitions": [],
                    "initial": "ready",
                    "eventually_properties": [],
                },
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "codex-artefacts.json").write_text(
        json.dumps(
            {
                "artefacts": [
                    {"id": "formal-v1", "kind": "formal", "uri": "formal.json"}
                ]
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "main.ts").write_text("old\n", encoding="utf-8")
    report = ArtefactInspector().inspect(tmp_path)
    provider = FakeProvider(_diff())
    agent = CodingAgent(provider, FakeAnalysisModule(_passing_checks()))

    proposal = asyncio.run(agent.propose(_task(), report))

    assert proposal.status is ProposalStatus.PENDING_REVIEW
    assert '"id":"formal-v1"' in provider.user_prompts[0]
    assert '"kind":"formal"' in provider.user_prompts[0]


def test_failed_approved_verification_is_not_supplied_as_passing_evidence(
    tmp_path,
) -> None:
    formal_content = {
        "state_variables": [],
        "operations": [],
        "invariants": [],
        "states": [{"id": "ready"}],
        "transitions": [],
        "initial": "ready",
        "eventually_properties": [],
    }
    formal_path = tmp_path / "formal.json"
    formal_path.write_text(
        json.dumps(
            {"artefact_status": "approved", "content": formal_content}
        ),
        encoding="utf-8",
    )
    formal_hash = hashlib.sha256(formal_path.read_bytes()).hexdigest()
    (tmp_path / "verification.json").write_text(
        json.dumps(
            {
                "artefact_status": "approved",
                "content": {
                    "status": "failed",
                    "findings": [
                        {
                            "property_id": "invariant-1",
                            "kind": "invariant_preservation",
                            "status": "failed",
                            "message": "Counterexample found.",
                        }
                    ],
                    "explored_configurations": 2,
                    "max_depth": 10,
                    "max_states": 100,
                    "state_cap_hit": False,
                    "depth_bound_hit": False,
                    "human_approval_required": True,
                    "markdown_report": "# Failed verification",
                },
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "codex-artefacts.json").write_text(
        json.dumps(
            {
                "artefacts": [
                    {"id": "formal-v1", "kind": "formal", "uri": "formal.json"},
                    {
                        "id": "verification-v1",
                        "kind": "verification",
                        "uri": "verification.json",
                        "source_artefact_id": "formal-v1",
                        "source_content_hash": formal_hash,
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "main.ts").write_text("old\n", encoding="utf-8")
    report = ArtefactInspector().inspect(tmp_path)
    provider = FakeProvider(_diff())
    agent = CodingAgent(provider, FakeAnalysisModule(_passing_checks()))

    proposal = asyncio.run(agent.propose(_task(), report))
    payload = json.loads(provider.user_prompts[0])

    assert proposal.status is ProposalStatus.PENDING_REVIEW
    assert {item["id"] for item in payload["approved_artefacts"]} == {"formal-v1"}
    assert any("failed or inconclusive" in warning for warning in proposal.input_warnings)
    assert any("no linked approved passing verification" in warning for warning in proposal.input_warnings)
