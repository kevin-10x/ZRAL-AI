from __future__ import annotations

import hashlib
import re
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import unquote, urlsplit
from uuid import uuid4

from app.codex.agent import (
    AgentInputError,
    AgentProposal,
    AgentTask,
    CodingAgent,
    ProposalStatus,
)
from app.codex.foundation.inspector import ArtefactInspector
from app.codex.foundation.models import ArtefactReport
from app.qa.debug.models import DiagnosisFinding, DiagnosisReport, SourceLocation
from app.qa.foundation.models import Evidence, FailureClassification, TestResult, TestRun

_MAX_EVIDENCE_FILE_BYTES = 2 * 1024 * 1024
_MAX_TOTAL_EVIDENCE_BYTES = 10 * 1024 * 1024
_MAX_FAILURE_MESSAGE_LENGTH = 2000
_PYTHON_FRAME = re.compile(
    r"""File\s+["'](?P<path>.+?)["'],\s*line\s+(?P<line>\d+)(?:,\s*in\s+(?P<function>.+))?"""
)
_EXCLUDED_SOURCE_PARTS = {
    "__pycache__",
    "node_modules",
    "site-packages",
    "dist-packages",
    ".venv",
    "venv",
}


class DebugInputError(ValueError):
    pass


class DebugEngine:
    """Diagnose failed test runs and route code changes through Codex proposals."""

    def __init__(
        self,
        coding_agent: CodingAgent,
        *,
        artefact_inspector: ArtefactInspector | None = None,
    ) -> None:
        self._coding_agent = coding_agent
        self._artefact_inspector = artefact_inspector or ArtefactInspector()

    async def diagnose(
        self,
        project_path: str | Path,
        test_run: TestRun,
    ) -> DiagnosisReport:
        root = Path(project_path).resolve(strict=True)
        if not root.is_dir():
            raise DebugInputError("project_path must refer to a directory.")
        failures = tuple(
            result
            for result in test_run.results
            if result.status in ("fail", "error")
        )
        if not failures:
            raise DebugInputError("TestRun contains no failed or errored results.")

        evidence_contents: dict[tuple[str, str], str] = {}
        verified_evidence: dict[tuple[str, str], Evidence] = {}
        warnings: list[str] = []
        total_bytes = 0
        findings: list[DiagnosisFinding] = []
        all_report_evidence: dict[tuple[str, str], Evidence] = {}
        artefact_report = self._artefact_inspector.inspect(root)

        for result in failures:
            result_evidence = result.evidence or test_run.evidence
            if not result_evidence:
                raise DebugInputError(
                    f"Failed test '{result.test_case_id}' has no attached Evidence."
                )
            usable: list[Evidence] = []
            for item in result_evidence:
                key = (item.evidence_id, item.uri)
                if key not in verified_evidence:
                    try:
                        content, evidence, byte_count = _read_verified_evidence(item)
                    except (OSError, ValueError) as error:
                        warnings.append(
                            f"Evidence '{item.evidence_id}' was not used: {error}"
                        )
                        continue
                    if byte_count + total_bytes > _MAX_TOTAL_EVIDENCE_BYTES:
                        warnings.append(
                            f"Evidence '{item.evidence_id}' was not used because the "
                            "10 MiB diagnosis input limit was reached."
                        )
                        continue
                    total_bytes += byte_count
                    verified_evidence[key] = evidence
                    evidence_contents[key] = content
                usable.append(verified_evidence[key])
                all_report_evidence[key] = verified_evidence[key]
            if not usable:
                raise DebugInputError(
                    f"Failed test '{result.test_case_id}' has no readable, "
                    "integrity-checked Evidence."
                )
            finding, finding_warnings = await self._diagnose_result(
                root,
                result,
                tuple(usable),
                evidence_contents,
                artefact_report,
            )
            findings.append(finding)
            warnings.extend(finding_warnings)

        return DiagnosisReport(
            test_run_id=test_run.run_id,
            findings=tuple(findings),
            created_at=datetime.now(UTC),
            evidence=tuple(all_report_evidence.values()),
            evidence_warnings=tuple(dict.fromkeys(warnings)),
        )

    async def _diagnose_result(
        self,
        root: Path,
        result: TestResult,
        evidence: tuple[Evidence, ...],
        evidence_contents: dict[tuple[str, str], str],
        artefact_report: ArtefactReport,
    ) -> tuple[DiagnosisFinding, tuple[str, ...]]:
        frames: list[SourceLocation] = []
        for item in evidence:
            text = evidence_contents[(item.evidence_id, item.uri)]
            frames.extend(_extract_source_frames(root, text, item.evidence_id))
        frame = _most_likely_frame(frames)
        stack_analysis = _stack_analysis(frames, frame, evidence)
        summary = _failure_summary(result)
        recommended_fix = _recommended_fix(result, frame)

        proposal: AgentProposal | None = None
        proposal_error: str | None = None
        finding_warnings: list[str] = []
        target_file = _safe_target_file(root, frame)
        if target_file is None:
            proposal_error = (
                "No in-project implementation frame was identified; the diff "
                "proposal was not sent to the coding agent."
            )
        else:
            task = AgentTask(
                id=f"debug-{uuid4()}",
                title=f"Fix failing test: {result.test_case_id[:180]}",
                description=_build_fix_task(result, frame, evidence),
                target_files=(target_file,),
            )
            try:
                candidate = await self._coding_agent.propose(task, artefact_report)
                if (
                    candidate.status != ProposalStatus.PENDING_REVIEW
                    or not candidate.unified_diff
                ):
                    reasons = "; ".join(candidate.rejection_reasons)
                    proposal_error = (
                        "Codex did not produce a reviewable diff."
                        + (f" {reasons}" if reasons else "")
                    )
                else:
                    proposal = candidate
            except AgentInputError as error:
                proposal_error = f"Codex rejected the debug target: {error}"
                finding_warnings.append(proposal_error)

        classification: FailureClassification = (
            result.failure_classification or "execution_error"
        )
        return (
            DiagnosisFinding(
                test_case_id=result.test_case_id,
                classification=classification,
                summary=summary,
                most_likely_failure_point=frame,
                stack_trace_analysis=stack_analysis,
                recommended_fix=recommended_fix,
                fix_proposal=proposal,
                fix_proposal_error=proposal_error,
                evidence=evidence,
            ),
            tuple(finding_warnings),
        )


def _read_verified_evidence(item: Evidence) -> tuple[str, Evidence, int]:
    parsed = urlsplit(item.uri)
    if (
        parsed.scheme != "file"
        or parsed.netloc not in ("", "localhost")
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("Only local file Evidence can be analyzed.")
    path = Path(unquote(parsed.path)).resolve(strict=True)
    if not path.is_file():
        raise ValueError("Evidence URI does not point to a regular file.")
    byte_count = path.stat().st_size
    if byte_count > _MAX_EVIDENCE_FILE_BYTES:
        raise ValueError(
            f"Evidence exceeds the {_MAX_EVIDENCE_FILE_BYTES}-byte per-file limit."
        )
    content = path.read_bytes()
    actual_hash = hashlib.sha256(content).hexdigest()
    if item.content_hash is not None and actual_hash != item.content_hash:
        raise ValueError("Evidence content hash does not match its recorded hash.")
    verified = replace(item, content_hash=actual_hash)
    return content.decode("utf-8", errors="replace"), verified, len(content)


def _extract_source_frames(
    root: Path,
    text: str,
    evidence_id: str,
) -> list[SourceLocation]:
    frames: list[SourceLocation] = []
    for line in text.splitlines():
        python_match = _PYTHON_FRAME.search(line)
        if python_match:
            location = _in_project_location(
                root,
                python_match.group("path"),
                int(python_match.group("line")),
                python_match.group("function"),
                "python",
                evidence_id,
            )
            if location is not None:
                frames.append(location)
            continue
        if not line.lstrip().startswith("at "):
            continue
        frame = _parse_node_frame(root, line, evidence_id)
        if frame is not None:
            frames.append(frame)
    return frames


def _parse_node_frame(
    root: Path,
    line: str,
    evidence_id: str,
) -> SourceLocation | None:
    value = line.strip()[3:]
    function: str | None = None
    if " (" in value and value.endswith(")"):
        function, value = value.rsplit(" (", 1)
        value = value[:-1]
    parts = value.rsplit(":", 2)
    if len(parts) != 3 or not parts[-2].isdigit():
        return None
    return _in_project_location(
        root,
        parts[0],
        int(parts[-2]),
        function,
        "javascript",
        evidence_id,
    )


def _in_project_location(
    root: Path,
    raw_path: str,
    line_number: int,
    function: str | None,
    runtime: str,
    evidence_id: str,
) -> SourceLocation | None:
    path = Path(raw_path)
    if not path.is_absolute():
        path = root / path
    resolved = path.resolve()
    try:
        relative = resolved.relative_to(root)
    except ValueError:
        return None
    if (
        line_number < 1
        or not resolved.is_file()
        or _is_test_or_library_path(relative)
    ):
        return None
    return SourceLocation(
        path=relative.as_posix(),
        line=line_number,
        function=function.strip() if function else None,
        runtime=runtime,
        evidence_id=evidence_id,
    )


def _is_test_or_library_path(path: Path) -> bool:
    if any(part.lower() in _EXCLUDED_SOURCE_PARTS for part in path.parts):
        return True
    name = path.name.lower()
    return (
        any(part.lower() in {"test", "tests", "__tests__"} for part in path.parts)
        or name.startswith("test_")
        or name.endswith((".test.js", ".test.ts", ".spec.js", ".spec.ts"))
    )


def _most_likely_frame(
    frames: list[SourceLocation],
) -> SourceLocation | None:
    application_frames = [frame for frame in frames if not _is_test_or_library_path(Path(frame.path))]
    python_frames = [frame for frame in application_frames if frame.runtime == "python"]
    if python_frames:
        return python_frames[-1]
    javascript_frames = [
        frame for frame in application_frames if frame.runtime == "javascript"
    ]
    return javascript_frames[0] if javascript_frames else None


def _stack_analysis(
    frames: list[SourceLocation],
    selected: SourceLocation | None,
    evidence: tuple[Evidence, ...],
) -> tuple[str, ...]:
    evidence_ids = ", ".join(item.evidence_id for item in evidence)
    if selected is None:
        return (
            "No in-project application frame could be extracted from the supplied "
            f"stack Evidence ({evidence_ids}).",
        )
    if selected.runtime == "python":
        rationale = "selected the deepest in-project Python frame"
    else:
        rationale = "selected the first in-project JavaScript frame"
    return (
        f"Parsed {len(frames)} in-project stack frame(s) from Evidence "
        f"{evidence_ids}.",
        f"The {rationale}: {selected.path}:{selected.line}"
        + (f" in {selected.function}" if selected.function else "")
        + f" (Evidence {selected.evidence_id}).",
    )


def _failure_summary(result: TestResult) -> str:
    return (
        f"{result.failure_classification or 'execution_error'} in "
        f"'{result.test_case_id}': "
        f"{_redact(result.message or 'No failure message was recorded.')}"
    )


def _recommended_fix(
    result: TestResult,
    frame: SourceLocation | None,
) -> str:
    location = (
        f"{frame.path}:{frame.line}"
        if frame is not None
        else "the failing test and its verified trace"
    )
    if result.failure_classification == "formal_invariant_violation":
        return (
            f"Inspect the state update at {location} and restore the originating "
            "formal invariant; do not weaken or remove the generated assertion."
        )
    if result.failure_classification in {
        "environment_error",
        "execution_error",
    }:
        return (
            f"Resolve the execution or environment failure at {location}, then rerun "
            "the test before treating it as an application defect."
        )
    return (
        f"Correct the implementation at {location} to satisfy the failing test "
        "contract; preserve the assertion and rerun the test."
    )


def _build_fix_task(
    result: TestResult,
    frame: SourceLocation,
    evidence: tuple[Evidence, ...],
) -> str:
    origin = ", ".join(
        f"{item.artefact_id}@{item.version}"
        for item in result.originating_artefacts
    ) or "none recorded"
    message = _redact(result.message or "No failure message recorded.")
    return (
        "Propose the smallest fix for this failed test. Do not edit the test or "
        "weaken assertions. The diagnosis is a hypothesis; use the in-project "
        "source and deterministic checks to validate the diff. "
        f"Test: {result.test_case_id}. "
        f"Classification: {result.failure_classification}. "
        f"Failure message: {message[:_MAX_FAILURE_MESSAGE_LENGTH]}. "
        f"Most likely point: {frame.path}:{frame.line} "
        f"({frame.runtime}, {frame.evidence_id}). "
        f"Originating artefacts: {origin}. "
        "Evidence IDs: " + ", ".join(item.evidence_id for item in evidence)
    )


def _safe_target_file(root: Path, frame: SourceLocation | None) -> str | None:
    if frame is None:
        return None
    path = root / frame.path
    if path.is_symlink() or not path.is_file():
        return None
    return frame.path


def _redact(value: str) -> str:
    value = re.sub(
        r"(?i)(authorization|password|passwd|secret|token|api[_-]?key)"
        r"(\s*[:=]\s*)([^\s,;]+)",
        r"\1\2[REDACTED]",
        value,
    )
    return value[:_MAX_FAILURE_MESSAGE_LENGTH]
