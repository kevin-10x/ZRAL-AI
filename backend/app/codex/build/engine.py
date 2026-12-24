from __future__ import annotations

import json
import re
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import ContextManager, Protocol

from app.codex.analysis.engine import require_build_authorized
from app.codex.analysis.models import (
    AnalysisInputError,
    BuildAuthorization,
    BuildBlockedError,
    HumanQualityOverride,
    QualityGateReport,
)
from app.codex.build.models import (
    BuildInputError,
    BuildPhaseResult,
    BuildReport,
    BuildStatus,
    InvariantRuntimeTrace,
)
from app.codex.build.sandbox import DockerSandboxRunner, SandboxWorkspace

_INVARIANT_MARKER = re.compile(
    r"(?:Invariant\s+\d+\s+failed:|FORMAL[_ ]INVARIANT[_ ]VIOLATION)",
    re.IGNORECASE,
)
_MAX_TRACE_LINES = 100
_MAX_TRACE_LINE_LENGTH = 1000
_MAX_PACKAGE_JSON_BYTES = 1024 * 1024


class QualityGateService(Protocol):
    def run_quality_gates(self, project_path: str | Path) -> QualityGateReport: ...


class ProjectSandbox(Protocol):
    def prepare_workspace(
        self, project_path: str | Path
    ) -> ContextManager[SandboxWorkspace]: ...

    def build_and_boot(
        self,
        workspace: SandboxWorkspace,
        *,
        build_command: tuple[str, ...],
        start_command: tuple[str, ...],
    ) -> tuple[BuildPhaseResult, BuildPhaseResult | None, tuple[str, ...]]: ...


class BuildEngine:
    """Authorizes, snapshots, builds, and observes a generated Node.js project."""

    def __init__(
        self,
        quality_gates: QualityGateService,
        sandbox: ProjectSandbox | None = None,
    ) -> None:
        self._quality_gates = quality_gates
        self._sandbox = sandbox or DockerSandboxRunner()

    def build_project(
        self,
        project_path: str | Path,
        *,
        human_override: HumanQualityOverride | None = None,
    ) -> BuildReport:
        started = datetime.now(UTC)
        report_id = str(uuid.uuid4())
        raw_path = str(project_path)
        try:
            root = Path(project_path).resolve(strict=True)
            if not root.is_dir():
                raise BuildInputError("Project path must refer to a directory.")
        except (OSError, BuildInputError) as error:
            return _report(
                report_id=report_id,
                project_path=raw_path,
                status="failed",
                started=started,
                failure_reason=str(error),
            )

        try:
            with self._sandbox.prepare_workspace(root) as workspace:
                try:
                    build_command, start_command = _read_project_commands(
                        workspace.root
                    )
                except BuildInputError as error:
                    return _report(
                        report_id=report_id,
                        project_path=str(root),
                        status="failed",
                        verified_snapshot_hash=workspace.content_hash,
                        started=started,
                        failure_reason=str(error),
                    )
                return self._build_workspace(
                    root,
                    workspace,
                    report_id=report_id,
                    started=started,
                    build_command=build_command,
                    start_command=start_command,
                    human_override=human_override,
                )
        except (OSError, BuildInputError) as error:
            return _report(
                report_id=report_id,
                project_path=str(root),
                status="failed",
                started=started,
                failure_reason=str(error),
            )

    def _build_workspace(
        self,
        project_root: Path,
        workspace: SandboxWorkspace,
        *,
        report_id: str,
        started: datetime,
        build_command: tuple[str, ...],
        start_command: tuple[str, ...],
        human_override: HumanQualityOverride | None,
    ) -> BuildReport:
        try:
            quality_report = self._quality_gates.run_quality_gates(workspace.root)
        except AnalysisInputError as error:
            return _report(
                report_id=report_id,
                project_path=str(project_root),
                status="blocked",
                verified_snapshot_hash=workspace.content_hash,
                started=started,
                failure_reason=f"Quality-gate analysis could not complete: {error}",
            )
        if Path(quality_report.project_path).resolve() != workspace.root:
            raise BuildInputError(
                "Quality-gate report does not match the verified workspace snapshot."
            )
        try:
            authorization = require_build_authorized(
                quality_report,
                human_override,
            )
        except BuildBlockedError as error:
            return _report(
                report_id=report_id,
                project_path=str(project_root),
                status="blocked",
                quality_report=quality_report,
                verified_snapshot_hash=workspace.content_hash,
                started=started,
                failure_reason=str(error),
            )

        try:
            build, boot, sandbox_warnings = self._sandbox.build_and_boot(
                workspace,
                build_command=build_command,
                start_command=start_command,
            )
        except (OSError, BuildInputError) as error:
            return _report(
                report_id=report_id,
                project_path=str(project_root),
                status="failed",
                quality_report=quality_report,
                authorization=authorization,
                verified_snapshot_hash=workspace.content_hash,
                started=started,
                failure_reason=str(error),
            )

        traces = _find_invariant_traces(build, boot)
        warnings = list(sandbox_warnings)
        if authorization.waived_gates:
            warnings.append(
                "Build proceeded with an explicit human quality-gate waiver."
            )

        failure_reason: str | None = None
        if traces:
            status = "failed"
            failure_reason = (
                "A generated runtime invariant assertion fired during "
                f"{traces[0].phase}."
            )
        elif build.status != "passed":
            status = "failed"
            failure_reason = build.summary
        elif boot is None:
            status = "failed"
            failure_reason = "The sandbox did not return a boot result."
        elif boot.status != "booted":
            status = "failed"
            failure_reason = boot.summary
        else:
            status: BuildStatus = (
                "succeeded_with_waiver"
                if authorization.waived_gates
                else "succeeded"
            )

        return _report(
            report_id=report_id,
            project_path=str(project_root),
            status=status,
            quality_report=quality_report,
            authorization=authorization,
            verified_snapshot_hash=workspace.content_hash,
            build=build,
            boot=boot,
            invariant_traces=traces,
            warnings=tuple(warnings),
            started=started,
            failure_reason=failure_reason,
        )


def build_project(
    project_path: str | Path,
    *,
    quality_gates: QualityGateService,
    human_override: HumanQualityOverride | None = None,
    sandbox: ProjectSandbox | None = None,
) -> BuildReport:
    return BuildEngine(quality_gates, sandbox).build_project(
        project_path,
        human_override=human_override,
    )


def _read_project_commands(
    project_root: Path,
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    package_file = project_root / "package.json"
    if package_file.is_symlink() or not package_file.is_file():
        raise BuildInputError("Project requires a regular package.json file.")
    try:
        if package_file.stat().st_size > _MAX_PACKAGE_JSON_BYTES:
            raise BuildInputError(
                f"package.json exceeds the {_MAX_PACKAGE_JSON_BYTES}-byte limit."
            )
        package = json.loads(package_file.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise BuildInputError(f"Could not read package.json: {error}") from error
    if not isinstance(package, dict):
        raise BuildInputError("package.json must contain a JSON object.")
    scripts = package.get("scripts")
    if not isinstance(scripts, dict):
        raise BuildInputError("package.json must define a scripts object.")
    for name, value in scripts.items():
        if not isinstance(name, str) or not isinstance(value, str) or not value.strip():
            raise BuildInputError(
                "Every package.json script must have a non-empty string name and value."
            )

    if "build" not in scripts:
        raise BuildInputError("package.json must define a 'build' script.")
    start_script = next(
        (name for name in ("start", "start:api", "dev") if name in scripts),
        None,
    )
    if start_script is None:
        raise BuildInputError(
            "package.json must define one of the supported startup scripts: "
            "'start', 'start:api', or 'dev'."
        )
    return ("npm", "run", "build"), ("npm", "run", start_script)


def _find_invariant_traces(
    build: BuildPhaseResult,
    boot: BuildPhaseResult | None,
) -> tuple[InvariantRuntimeTrace, ...]:
    traces: list[InvariantRuntimeTrace] = []
    for phase_result in (build, boot):
        if phase_result is None:
            continue
        lines = phase_result.logs.splitlines()
        for index, line in enumerate(lines):
            if not _INVARIANT_MARKER.search(line):
                continue
            start = index
            while start > 0 and _is_trace_line(lines[start - 1]):
                start -= 1
            end = index + 1
            while end < len(lines) and _is_trace_line(lines[end]):
                end += 1
            trace_lines = tuple(
                item[:_MAX_TRACE_LINE_LENGTH]
                for item in lines[start:end][:_MAX_TRACE_LINES]
            )
            traces.append(
                InvariantRuntimeTrace(
                    phase=phase_result.phase,
                    message=line.strip()[:_MAX_TRACE_LINE_LENGTH],
                    trace=trace_lines,
                )
            )
    return tuple(traces)


def _is_trace_line(line: str) -> bool:
    stripped = line.strip()
    return (
        not stripped
        or line.startswith((" ", "\t"))
        or stripped.startswith(("Traceback (most recent call last):", "at "))
    )


def _report(
    *,
    report_id: str,
    project_path: str,
    status: BuildStatus,
    started: datetime,
    verified_snapshot_hash: str | None = None,
    quality_report: QualityGateReport | None = None,
    authorization: BuildAuthorization | None = None,
    build: BuildPhaseResult | None = None,
    boot: BuildPhaseResult | None = None,
    invariant_traces: tuple[InvariantRuntimeTrace, ...] = (),
    warnings: tuple[str, ...] = (),
    failure_reason: str | None = None,
) -> BuildReport:
    return BuildReport(
        id=report_id,
        project_path=project_path,
        verified_snapshot_hash=verified_snapshot_hash,
        status=status,
        quality_report=quality_report,
        authorization=authorization,
        build=build,
        boot=boot,
        invariant_traces=invariant_traces,
        warnings=warnings,
        failure_reason=failure_reason,
        started_at=started.isoformat(),
        completed_at=datetime.now(UTC).isoformat(),
    )
