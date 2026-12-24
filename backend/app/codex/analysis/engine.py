from __future__ import annotations

import json
import math
import os
import subprocess
import tempfile
import time
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

from app.codex.analysis.models import (
    AnalysisInputError,
    BuildAuthorization,
    BuildBlockedError,
    HumanQualityOverride,
    QualityGateFinding,
    QualityGateName,
    QualityGateReport,
    QualityGateStatus,
    _QUALITY_GATE_REPORT_SEAL,
)

_SOURCE_SUFFIXES = {".cjs", ".js", ".jsx", ".mjs", ".ts", ".tsx", ".mts", ".cts"}
_JAVASCRIPT_SUFFIXES = {".cjs", ".js", ".jsx", ".mjs"}
_IGNORED_DIRECTORIES = {
    ".cache",
    ".git",
    ".next",
    ".parcel-cache",
    ".pnpm-store",
    ".turbo",
    ".venv",
    ".yarn",
    "__pycache__",
    "build",
    "coverage",
    "dist",
    "node_modules",
    "target",
    "venv",
}
_MAX_SOURCE_FILES = 10_000
_MAX_TSCONFIG_FILES = 100
_MAX_WALKED_FILES = 250_000
_MAX_WALKED_DIRECTORIES = 50_000
_MAX_DIAGNOSTICS = 100
_MAX_DIAGNOSTIC_LENGTH = 1000
_MAX_TOOL_OUTPUT_BYTES = 2 * 1024 * 1024
_DEFAULT_TIMEOUT_SECONDS = 60

_LOCAL_SEMGREP_RULES = """rules:
  - id: zral.javascript.dynamic-eval
    languages: [javascript, typescript]
    message: Avoid dynamic evaluation of code.
    severity: ERROR
    pattern: eval(...)
  - id: zral.javascript.dynamic-function
    languages: [javascript, typescript]
    message: Avoid constructing executable code with Function.
    severity: ERROR
    pattern: new Function(...)
  - id: zral.javascript.tls-verification-disabled
    languages: [javascript, typescript]
    message: TLS certificate verification must not be disabled.
    severity: ERROR
    pattern-regex: (?i)rejectUnauthorized\\s*:\\s*false
"""


@dataclass(frozen=True)
class CommandResult:
    returncode: int
    stdout: str
    stderr: str


class ToolOutputLimitExceeded(RuntimeError):
    pass


class ToolRunner(Protocol):
    def run(
        self,
        arguments: Sequence[str],
        *,
        cwd: Path,
        timeout: float,
    ) -> CommandResult: ...


class SubprocessToolRunner:
    """Runs configured host tools directly; never invokes a shell or project script."""

    def run(
        self,
        arguments: Sequence[str],
        *,
        cwd: Path,
        timeout: float,
    ) -> CommandResult:
        environment = os.environ.copy()
        environment.update(
            {
                "CI": "true",
                "NO_COLOR": "1",
                "SEMGREP_ENABLE_VERSION_CHECK": "0",
                "SEMGREP_SEND_METRICS": "off",
            }
        )
        with (
            tempfile.TemporaryFile() as stdout_file,
            tempfile.TemporaryFile() as stderr_file,
        ):
            process = subprocess.Popen(
                tuple(arguments),
                cwd=cwd,
                env=environment,
                stdout=stdout_file,
                stderr=stderr_file,
                shell=False,
                close_fds=True,
            )
            deadline = time.monotonic() + timeout
            while process.poll() is None:
                output_size = (
                    os.fstat(stdout_file.fileno()).st_size
                    + os.fstat(stderr_file.fileno()).st_size
                )
                if output_size > _MAX_TOOL_OUTPUT_BYTES:
                    process.kill()
                    process.wait()
                    raise ToolOutputLimitExceeded(
                        f"Tool output exceeded {_MAX_TOOL_OUTPUT_BYTES} bytes."
                    )
                if time.monotonic() >= deadline:
                    process.kill()
                    process.wait()
                    raise subprocess.TimeoutExpired(arguments, timeout)
                time.sleep(0.02)
            output_size = (
                os.fstat(stdout_file.fileno()).st_size
                + os.fstat(stderr_file.fileno()).st_size
            )
            if output_size > _MAX_TOOL_OUTPUT_BYTES:
                raise ToolOutputLimitExceeded(
                    f"Tool output exceeded {_MAX_TOOL_OUTPUT_BYTES} bytes."
                )
            stdout_file.seek(0)
            stderr_file.seek(0)
            stdout = stdout_file.read(_MAX_TOOL_OUTPUT_BYTES + 1).decode(
                "utf-8",
                errors="replace",
            )
            stderr = stderr_file.read(_MAX_TOOL_OUTPUT_BYTES + 1).decode(
                "utf-8",
                errors="replace",
            )
        return CommandResult(
            returncode=process.wait(),
            stdout=stdout,
            stderr=stderr,
        )


@dataclass(frozen=True)
class QualityToolPaths:
    eslint: str = "eslint"
    typescript: str = "tsc"
    semgrep: str = "semgrep"


class QualityGateEngine:
    def __init__(
        self,
        *,
        runner: ToolRunner | None = None,
        tools: QualityToolPaths | None = None,
        timeout_seconds: float = _DEFAULT_TIMEOUT_SECONDS,
    ) -> None:
        if not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be finite and greater than zero.")
        self._runner = runner or SubprocessToolRunner()
        self._tools = tools or QualityToolPaths()
        self._timeout_seconds = timeout_seconds

    def run_quality_gates(self, project_path: str | Path) -> QualityGateReport:
        root = self._resolve_project(project_path)
        started = datetime.now(UTC)
        sources, tsconfigs = self._discover_project_files(root)
        findings = (
            self._run_eslint(root, sources),
            self._run_typescript(root, sources, tsconfigs),
            self._run_semgrep(root, sources),
        )
        status = (
            "passed"
            if sources and all(
                finding.status in {"passed", "not_applicable"}
                for finding in findings
            )
            else "blocked"
        )
        completed = datetime.now(UTC)
        return QualityGateReport(
            project_path=str(root),
            status=status,
            findings=findings,
            started_at=started.isoformat(),
            completed_at=completed.isoformat(),
            _engine_seal=_QUALITY_GATE_REPORT_SEAL,
        )

    def _run_eslint(
        self,
        root: Path,
        sources: tuple[Path, ...],
    ) -> QualityGateFinding:
        javascript_files = tuple(
            path for path in sources if path.suffix.lower() in _JAVASCRIPT_SUFFIXES
        )
        if not javascript_files:
            return QualityGateFinding(
                gate="eslint",
                status="not_applicable",
                summary="No JavaScript files were found; ESLint was not required.",
            )
        arguments = (
            self._tools.eslint,
            "--no-config-lookup",
            "--no-ignore",
            "--format",
            "json",
            "--rule",
            "no-eval:error",
            "--rule",
            "no-new-func:error",
            "--rule",
            "no-debugger:error",
            "--",
            *(self._target_path(root, path) for path in javascript_files),
        )
        started = time.monotonic()
        result, failure = self._invoke(
            "eslint",
            arguments,
            root,
            started,
        )
        if failure is not None:
            return failure
        assert result is not None
        try:
            output = json.loads(result.stdout or "[]")
            diagnostics = self._eslint_diagnostics(root, output)
        except (json.JSONDecodeError, TypeError, ValueError) as error:
            return self._result_finding(
                "eslint",
                "error",
                f"ESLint returned an unreadable report: {error}",
                arguments,
                result,
                started,
                root,
            )
        if result.returncode and diagnostics:
            return self._result_finding(
                "eslint",
                "failed",
                f"ESLint reported violations (exit code {result.returncode}).",
                arguments,
                result,
                started,
                root,
                diagnostics,
            )
        if result.returncode:
            return self._result_finding(
                "eslint",
                "error",
                f"ESLint could not complete (exit code {result.returncode}).",
                arguments,
                result,
                started,
                root,
                diagnostics,
            )
        return self._result_finding(
            "eslint",
            "passed",
            "ESLint completed without errors.",
            arguments,
            result,
            started,
            root,
            diagnostics,
        )

    def _run_typescript(
        self,
        root: Path,
        sources: tuple[Path, ...],
        tsconfigs: tuple[Path, ...],
    ) -> QualityGateFinding:
        if not any(path.suffix.lower() in {".ts", ".tsx", ".mts", ".cts"} for path in sources):
            return QualityGateFinding(
                gate="typescript",
                status="not_applicable",
                summary="No TypeScript files were found; tsc was not required.",
            )
        configs = tsconfigs or (None,)
        all_diagnostics: list[str] = []
        commands: list[tuple[str, ...]] = []
        started = time.monotonic()
        elapsed_ms = 0
        exit_codes: list[int] = []
        for config_path in configs:
            arguments = (
                (
                    self._tools.typescript,
                    "--noEmit",
                    "--pretty",
                    "false",
                    "--project",
                    str(config_path),
                )
                if config_path
                else (
                    self._tools.typescript,
                    "--noEmit",
                    "--pretty",
                    "false",
                    "--target",
                    "ES2022",
                    "--module",
                    "CommonJS",
                    "--moduleResolution",
                    "Node",
                    "--jsx",
                    "react-jsx",
                    "--skipLibCheck",
                    *(self._target_path(root, path) for path in sources),
                )
            )
            commands.append(arguments)
            remaining = self._timeout_seconds - (time.monotonic() - started)
            if remaining <= 0:
                return QualityGateFinding(
                    gate="typescript",
                    status="timed_out",
                    summary=f"TypeScript checks exceeded the {self._timeout_seconds:g}-second total gate timeout.",
                    diagnostics=self._limit_diagnostics(all_diagnostics),
                    command=tuple(arg for command in commands for arg in command),
                    duration_ms=round((time.monotonic() - started) * 1000),
                )
            command_started = time.monotonic()
            result, failure = self._invoke(
                "typescript",
                arguments,
                root,
                command_started,
                timeout_seconds=remaining,
                command_display=(
                    f"TypeScript check for {config_path.relative_to(root).as_posix()}"
                    if config_path
                    else "TypeScript check"
                ),
            )
            if failure is not None:
                return QualityGateFinding(
                    gate="typescript",
                    status=failure.status,
                    summary=failure.summary,
                    diagnostics=tuple(all_diagnostics) + failure.diagnostics,
                    command=tuple(arg for command in commands for arg in command),
                    exit_code=failure.exit_code,
                    duration_ms=round((time.monotonic() - started) * 1000),
                )
            assert result is not None
            elapsed_ms += round((time.monotonic() - command_started) * 1000)
            exit_codes.append(result.returncode)
            all_diagnostics.extend(
                self._output_diagnostics(root, result.stdout, result.stderr)
            )
        if any(exit_code != 0 for exit_code in exit_codes):
            return QualityGateFinding(
                gate="typescript",
                status="failed",
                summary="TypeScript reported type-check errors.",
                diagnostics=self._limit_diagnostics(all_diagnostics),
                command=tuple(arg for command in commands for arg in command),
                exit_code=next(code for code in exit_codes if code != 0),
                duration_ms=elapsed_ms,
            )
        return QualityGateFinding(
            gate="typescript",
            status="passed",
            summary=f"TypeScript type-check passed for {len(configs)} configuration(s).",
            diagnostics=self._limit_diagnostics(all_diagnostics),
            command=tuple(arg for command in commands for arg in command),
            exit_code=0,
            duration_ms=elapsed_ms,
        )

    def _run_semgrep(
        self,
        root: Path,
        sources: tuple[Path, ...],
    ) -> QualityGateFinding:
        if not sources:
            return QualityGateFinding(
                gate="semgrep",
                status="unavailable",
                summary="No supported JavaScript or TypeScript source files were found; security checks cannot attest this project.",
            )
        started = time.monotonic()
        with tempfile.TemporaryDirectory(prefix="zral-semgrep-rules-") as directory:
            rules_path = Path(directory) / "rules.yml"
            rules_path.write_text(_LOCAL_SEMGREP_RULES, encoding="utf-8")
            arguments = (
                self._tools.semgrep,
                "scan",
                "--config",
                str(rules_path),
                "--json",
                "--metrics=off",
                "--quiet",
                "--",
                *(self._target_path(root, path) for path in sources),
            )
            result, failure = self._invoke("semgrep", arguments, root, started)
            if failure is not None:
                return failure
            assert result is not None
            try:
                output = json.loads(result.stdout or "{}")
                diagnostics, reported_errors = self._semgrep_diagnostics(root, output)
            except (json.JSONDecodeError, TypeError, ValueError) as error:
                return self._result_finding(
                    "semgrep",
                    "error",
                    f"Semgrep returned an unreadable report: {error}",
                    arguments,
                    result,
                    started,
                    root,
                )
            if reported_errors:
                return self._result_finding(
                    "semgrep",
                    "error",
                    "Semgrep could not complete all configured security checks.",
                    arguments,
                    result,
                    started,
                    root,
                    (*diagnostics, *reported_errors),
                )
            if diagnostics:
                return self._result_finding(
                    "semgrep",
                    "failed",
                    "Semgrep found security findings.",
                    arguments,
                    result,
                    started,
                    root,
                    diagnostics,
                )
            if result.returncode != 0:
                return self._result_finding(
                    "semgrep",
                    "error",
                    f"Semgrep could not complete (exit code {result.returncode}).",
                    arguments,
                    result,
                    started,
                    root,
                )
            return self._result_finding(
                "semgrep",
                "passed",
                "Semgrep completed without findings.",
                arguments,
                result,
                started,
                root,
                diagnostics,
            )

    def _invoke(
        self,
        gate: QualityGateName,
        arguments: tuple[str, ...],
        root: Path,
        started: float,
        *,
        timeout_seconds: float | None = None,
        command_display: str | None = None,
    ) -> tuple[CommandResult | None, QualityGateFinding | None]:
        timeout = (
            self._timeout_seconds
            if timeout_seconds is None
            else timeout_seconds
        )
        try:
            result = self._runner.run(
                arguments,
                cwd=root,
                timeout=timeout,
            )
        except FileNotFoundError:
            return None, QualityGateFinding(
                gate=gate,
                status="unavailable",
                summary=f"Required tool '{arguments[0]}' is not installed or not on the trusted PATH.",
                command=arguments,
                duration_ms=round((time.monotonic() - started) * 1000),
            )
        except subprocess.TimeoutExpired:
            return None, QualityGateFinding(
                gate=gate,
                status="timed_out",
                summary=f"{command_display or gate} exceeded the {timeout:g}-second timeout.",
                command=arguments,
                duration_ms=round((time.monotonic() - started) * 1000),
            )
        except ToolOutputLimitExceeded as error:
            return None, QualityGateFinding(
                gate=gate,
                status="error",
                summary=str(error),
                command=arguments,
                duration_ms=round((time.monotonic() - started) * 1000),
            )
        except OSError as error:
            return None, QualityGateFinding(
                gate=gate,
                status="error",
                summary=f"{command_display or gate} could not run: {error}",
                command=arguments,
                duration_ms=round((time.monotonic() - started) * 1000),
            )
        return result, None

    @classmethod
    def _result_finding(
        cls,
        gate: QualityGateName,
        status: QualityGateStatus,
        summary: str,
        arguments: Sequence[str],
        result: CommandResult,
        started: float,
        root: Path,
        diagnostics: Sequence[str] = (),
    ) -> QualityGateFinding:
        extra_output = cls._output_diagnostics(root, "", result.stderr)
        return QualityGateFinding(
            gate=gate,
            status=status,
            summary=summary,
            diagnostics=cls._limit_diagnostics((*diagnostics, *extra_output)),
            command=tuple(
                "<temporary-local-rules>"
                if "zral-semgrep-rules-" in argument
                else argument
                for argument in arguments
            ),
            exit_code=result.returncode,
            duration_ms=round((time.monotonic() - started) * 1000),
        )

    @classmethod
    def _eslint_diagnostics(cls, root: Path, output: object) -> tuple[str, ...]:
        if not isinstance(output, list):
            raise ValueError("expected a JSON list of file results")
        diagnostics: list[str] = []
        for file_result in output:
            if not isinstance(file_result, dict):
                raise ValueError("file result must be an object")
            path = cls._relative_report_path(root, file_result.get("filePath"))
            messages = file_result.get("messages", [])
            if not isinstance(messages, list):
                raise ValueError("file messages must be a list")
            for message in messages:
                if not isinstance(message, dict):
                    raise ValueError("lint message must be an object")
                severity = "error" if message.get("severity") == 2 else "warning"
                line = message.get("line", "?")
                column = message.get("column", "?")
                rule_id = message.get("ruleId") or "eslint"
                text = message.get("message") or "No diagnostic message was provided."
                diagnostics.append(
                    f"{path}:{line}:{column}: {severity} {rule_id}: {text}"
                )
        return cls._limit_diagnostics(diagnostics)

    @classmethod
    def _semgrep_diagnostics(
        cls,
        root: Path,
        output: object,
    ) -> tuple[tuple[str, ...], tuple[str, ...]]:
        if not isinstance(output, dict):
            raise ValueError("expected a JSON object")
        results = output.get("results", [])
        errors = output.get("errors", [])
        if not isinstance(results, list) or not isinstance(errors, list):
            raise ValueError("results and errors must be lists")
        diagnostics: list[str] = []
        for finding in results:
            if not isinstance(finding, dict):
                raise ValueError("finding must be an object")
            start = finding.get("start", {})
            extra = finding.get("extra", {})
            if not isinstance(start, dict) or not isinstance(extra, dict):
                raise ValueError("finding location and details must be objects")
            path = cls._relative_report_path(root, finding.get("path"))
            line = start.get("line", "?")
            rule_id = finding.get("check_id") or "semgrep"
            message = extra.get("message") or "Security rule matched."
            diagnostics.append(f"{path}:{line}: {rule_id}: {message}")
        error_messages: list[str] = []
        for error in errors:
            if isinstance(error, dict):
                message = error.get("message")
                if isinstance(message, str):
                    error_messages.append(message)
            elif isinstance(error, str):
                error_messages.append(error)
        return (
            cls._limit_diagnostics(diagnostics),
            cls._limit_diagnostics(error_messages),
        )

    @classmethod
    def _output_diagnostics(
        cls,
        root: Path,
        stdout: str,
        stderr: str,
    ) -> tuple[str, ...]:
        lines = (stdout + "\n" + stderr).splitlines()
        return cls._limit_diagnostics(
            tuple(line.replace(str(root), ".") for line in lines if line.strip())
        )

    @staticmethod
    def _limit_diagnostics(diagnostics: Sequence[str]) -> tuple[str, ...]:
        limited = tuple(
            item[:_MAX_DIAGNOSTIC_LENGTH]
            for item in diagnostics[:_MAX_DIAGNOSTICS]
        )
        if len(diagnostics) > _MAX_DIAGNOSTICS:
            return (*limited, f"Additional diagnostics omitted: {len(diagnostics) - _MAX_DIAGNOSTICS}.")
        return limited

    @staticmethod
    def _relative_report_path(root: Path, value: object) -> str:
        if not isinstance(value, str) or not value:
            return "<unknown>"
        candidate = Path(value)
        if not candidate.is_absolute():
            candidate = root / candidate
        try:
            return candidate.resolve().relative_to(root).as_posix()
        except (OSError, ValueError):
            return "<outside-project>"

    @staticmethod
    def _target_path(root: Path, path: Path) -> str:
        return "./" + path.relative_to(root).as_posix()

    @staticmethod
    def _resolve_project(project_path: str | Path) -> Path:
        try:
            root = Path(project_path).resolve(strict=True)
        except (OSError, RuntimeError) as error:
            raise AnalysisInputError(
                f"Project path could not be resolved: {error}"
            ) from error
        if not root.is_dir():
            raise AnalysisInputError("Project path must be an existing directory.")
        if root == Path(root.anchor):
            raise AnalysisInputError("Filesystem root cannot be scanned as a project.")
        return root

    @staticmethod
    def _discover_project_files(root: Path) -> tuple[tuple[Path, ...], tuple[Path, ...]]:
        sources: list[Path] = []
        configs: list[Path] = []
        walked_files = 0
        walked_directories = 0

        def fail_walk(error: OSError) -> None:
            raise AnalysisInputError(f"Project files could not be enumerated: {error}") from error

        for current, directories, filenames in os.walk(
            root,
            topdown=True,
            followlinks=False,
            onerror=fail_walk,
        ):
            walked_directories += 1
            if walked_directories > _MAX_WALKED_DIRECTORIES:
                raise AnalysisInputError(
                    f"Project exceeds the {_MAX_WALKED_DIRECTORIES}-directory analysis limit."
                )
            current_path = Path(current)
            directories[:] = sorted(
                directory
                for directory in directories
                if directory not in _IGNORED_DIRECTORIES
                and not (current_path / directory).is_symlink()
            )
            for filename in filenames:
                walked_files += 1
                if walked_files > _MAX_WALKED_FILES:
                    raise AnalysisInputError(
                        f"Project exceeds the {_MAX_WALKED_FILES}-file analysis limit."
                    )
                path = current_path / filename
                if path.is_symlink() or not path.is_file():
                    continue
                if filename == "tsconfig.json" or (
                    filename.startswith("tsconfig.")
                    and filename.endswith(".json")
                    and filename != "tsconfig.base.json"
                ):
                    configs.append(path)
                    if len(configs) > _MAX_TSCONFIG_FILES:
                        raise AnalysisInputError(
                            f"Project exceeds the {_MAX_TSCONFIG_FILES}-configuration type-check limit."
                        )
                if path.suffix.lower() in _SOURCE_SUFFIXES:
                    sources.append(path)
                    if len(sources) > _MAX_SOURCE_FILES:
                        raise AnalysisInputError(
                            f"Project exceeds the {_MAX_SOURCE_FILES}-source-file analysis limit."
                        )
        return tuple(sorted(sources)), tuple(sorted(configs))


def run_quality_gates(project_path: str | Path) -> QualityGateReport:
    """Run ESLint, TypeScript, and local-rule Semgrep checks for a project."""
    return QualityGateEngine().run_quality_gates(project_path)


def require_build_authorized(
    report: QualityGateReport,
    human_override: HumanQualityOverride | None = None,
) -> BuildAuthorization:
    """Fail closed unless all gates pass or a named human explicitly waives them."""
    if not isinstance(report, QualityGateReport) or not report.is_engine_report():
        raise ValueError(
            "Build authorization requires a report produced by QualityGateEngine."
        )
    expected_gates = {"eslint", "typescript", "semgrep"}
    if (
        len(report.findings) != len(expected_gates)
        or {finding.gate for finding in report.findings} != expected_gates
    ):
        raise ValueError("Quality gate report is incomplete and cannot authorize a build.")
    expected_status = (
        "passed"
        if all(
            finding.status in {"passed", "not_applicable"}
            for finding in report.findings
        )
        else "blocked"
    )
    if report.status != expected_status:
        raise ValueError("Quality gate report status does not match its findings.")
    if report.build_allowed:
        return BuildAuthorization(
            allowed=True,
            project_path=report.project_path,
            quality_report=report,
        )
    blocked_gates = tuple(
        finding.gate
        for finding in report.findings
        if finding.status not in {"passed", "not_applicable"}
    )
    if human_override is None:
        blocked = ", ".join(blocked_gates) or "unknown quality gate"
        raise BuildBlockedError(
            f"Build execution is blocked by quality gates: {blocked}.",
            blocked_gates=blocked_gates,
        )
    reviewer_id = human_override.reviewer_id.strip()
    reason = human_override.reason.strip()
    if not reviewer_id:
        raise ValueError("A human quality override requires a reviewer_id.")
    if not reason:
        raise ValueError("A human quality override requires a reason.")
    return BuildAuthorization(
        allowed=True,
        project_path=report.project_path,
        quality_report=report,
        waived_gates=blocked_gates,
        reviewer_id=reviewer_id,
        override_reason=reason,
    )
