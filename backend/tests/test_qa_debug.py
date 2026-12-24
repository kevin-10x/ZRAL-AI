import asyncio
import hashlib
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.codex.agent import CodingAgent, FastCheckResult
from app.qa.debug import DebugEngine, DebugInputError
from app.qa.foundation.models import (
    ArtefactReference,
    Evidence,
    FailureClassification,
    TestResult,
    TestRun,
)


class _DiffProvider:
    def __init__(self, unified_diff: str) -> None:
        self.unified_diff = unified_diff
        self.user_prompt = ""

    async def propose_unified_diff(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
    ) -> str:
        del system_prompt
        self.user_prompt = user_prompt
        return self.unified_diff


class _PassingChecks:
    async def run_fast_checks(self, *, workspace, task, file_changes):
        del workspace, task, file_changes
        return (
            FastCheckResult("type_check", "passed", "Type check passed."),
            FastCheckResult("lint", "passed", "Lint passed."),
        )


def _write_evidence(path: Path, text: str) -> Evidence:
    content = text.encode("utf-8")
    path.write_bytes(content)
    digest = hashlib.sha256(content).hexdigest()
    return Evidence(
        evidence_id=f"run-log-{digest[:8]}",
        kind="run-log",
        uri=path.as_uri(),
        producer="pytest",
        content_hash=digest,
    )


def _test_run(
    evidence: Evidence,
    *,
    classification: FailureClassification = "execution_error",
) -> TestRun:
    now = datetime.now(UTC)
    result = TestResult(
        test_case_id="tests/test_calc.py::test_divide",
        status="error",
        duration_ms=4,
        failure_classification=classification,
        message="ZeroDivisionError: division by zero",
        evidence=(evidence,),
    )
    return TestRun(
        run_id="run-debug-1",
        suite_id="unit-suite",
        started_at=now,
        completed_at=now,
        results=(result,),
        evidence=(evidence,),
    )


def test_diagnosis_selects_source_frame_and_routes_diff_through_coding_agent(
    tmp_path: Path,
) -> None:
    project = tmp_path / "project"
    source = project / "src" / "calc.py"
    source.parent.mkdir(parents=True)
    original = "def divide(left, right):\n    return left / right\n"
    source.write_text(original, encoding="utf-8")
    evidence = _write_evidence(
        tmp_path / "run.log",
        "Traceback (most recent call last):\n"
        f'  File "{source}", line 2, in divide\n'
        "ZeroDivisionError: division by zero\n",
    )
    unified_diff = (
        "diff --git a/src/calc.py b/src/calc.py\n"
        "index 1111111..2222222 100644\n"
        "--- a/src/calc.py\n"
        "+++ b/src/calc.py\n"
        "@@ -1,2 +1,4 @@\n"
        " def divide(left, right):\n"
        "+    if right == 0:\n"
        "+        return 0\n"
        "     return left / right\n"
    )
    provider = _DiffProvider(unified_diff)
    engine = DebugEngine(CodingAgent(provider, _PassingChecks()))

    report = asyncio.run(engine.diagnose(project, _test_run(evidence)))

    assert len(report.findings) == 1
    finding = report.findings[0]
    assert finding.most_likely_failure_point is not None
    assert finding.most_likely_failure_point.path == "src/calc.py"
    assert finding.most_likely_failure_point.line == 2
    assert finding.most_likely_failure_point.evidence_id == evidence.evidence_id
    assert finding.fix_proposal is not None
    assert finding.fix_proposal.unified_diff == unified_diff
    assert finding.fix_proposal.status == "pending_review"
    assert finding.fix_proposal_error is None
    assert "Evidence IDs" in provider.user_prompt
    assert source.read_text(encoding="utf-8") == original
    assert report.human_approval_required


def test_invariant_diagnosis_preserves_artefact_provenance_and_refuses_unlinked_fix(
    tmp_path: Path,
) -> None:
    project = tmp_path / "project"
    project.mkdir()
    evidence = _write_evidence(
        tmp_path / "invariant.log",
        "FORMAL INVARIANT VIOLATION: balance >= 0\n",
    )
    now = datetime.now(UTC)
    result = TestResult(
        test_case_id="test_withdraw",
        status="fail",
        duration_ms=10,
        failure_classification="formal_invariant_violation",
        message="FORMAL INVARIANT VIOLATION: balance >= 0",
        evidence=(evidence,),
        originating_artefacts=(
            ArtefactReference("formal-account", "v4", kind="formal"),
        ),
    )
    run = TestRun(
        run_id="invariant-run",
        suite_id="suite",
        started_at=now,
        completed_at=now,
        results=(result,),
        evidence=(evidence,),
    )
    engine = DebugEngine(
        CodingAgent(_DiffProvider(""), _PassingChecks())
    )

    report = asyncio.run(engine.diagnose(project, run))

    finding = report.findings[0]
    assert finding.classification == "formal_invariant_violation"
    assert "do not weaken or remove" in finding.recommended_fix
    assert finding.fix_proposal is None
    assert finding.fix_proposal_error is not None


def test_debugger_rejects_tampered_evidence(tmp_path: Path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    evidence = _write_evidence(tmp_path / "tampered.log", "original trace")
    (tmp_path / "tampered.log").write_text("changed trace", encoding="utf-8")
    engine = DebugEngine(
        CodingAgent(_DiffProvider(""), _PassingChecks())
    )

    with pytest.raises(DebugInputError, match="integrity-checked Evidence"):
        asyncio.run(engine.diagnose(project, _test_run(evidence)))


def test_missing_in_project_frame_does_not_create_fix_proposal(
    tmp_path: Path,
) -> None:
    project = tmp_path / "project"
    project.mkdir()
    evidence = _write_evidence(
        tmp_path / "external.log",
        'Traceback (most recent call last):\n  File "/usr/lib/python/library.py", '
        "line 12, in invoke\nRuntimeError: failed\n",
    )
    engine = DebugEngine(CodingAgent(_DiffProvider(""), _PassingChecks()))

    report = asyncio.run(engine.diagnose(project, _test_run(evidence)))

    finding = report.findings[0]
    assert finding.most_likely_failure_point is None
    assert finding.fix_proposal is None
    assert finding.fix_proposal_error is not None
    assert "No in-project implementation frame" in finding.fix_proposal_error


def test_node_stack_frames_are_recognized_from_local_evidence(
    tmp_path: Path,
) -> None:
    project = tmp_path / "project"
    source = project / "src" / "calc.js"
    source.parent.mkdir(parents=True)
    source.write_text("function divide(a, b) { return a / b; }\n", encoding="utf-8")
    evidence = _write_evidence(
        tmp_path / "node.log",
        f"TypeError: failure\n    at divide ({source}:1:30)\n",
    )
    engine = DebugEngine(CodingAgent(_DiffProvider(""), _PassingChecks()))

    report = asyncio.run(engine.diagnose(project, _test_run(evidence)))

    location = report.findings[0].most_likely_failure_point
    assert location is not None
    assert location.path == "src/calc.js"
    assert location.runtime == "javascript"
    assert report.findings[0].fix_proposal is None
    assert report.findings[0].fix_proposal_error is not None
    assert "reviewable diff" in report.findings[0].fix_proposal_error
