from __future__ import annotations

import ast
import hashlib
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import uuid
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import UTC, datetime
from math import isfinite
from pathlib import Path
from typing import BinaryIO, Mapping

from app.qa.foundation.classification import classify_test_result
from app.qa.foundation.models import (
    ArtefactReference,
    Evidence,
    TestCase,
    TestResult,
    TestResultStatus,
    TestRun,
)

_EXCLUDED_DIRECTORIES = {
    ".git",
    ".hg",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".tox",
    ".venv",
    "__pycache__",
    "build",
    "dist",
    "node_modules",
    "venv",
}
_TEST_FILE_PATTERNS = ("test_*.py", "*_test.py")
_SOURCE_HEADER = re.compile(
    r"^# Source: (?P<kind>[^:\s]+):(?P<id>[^@\s]+)@(?P<version>[^\s]+)"
    r"(?: \(sha256:(?P<hash>[a-fA-F0-9]{64})\))?$"
)
_RUN_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_FORMAL_INVARIANT_MARKER = "FORMAL INVARIANT VIOLATION"
_ENVIRONMENT_ERROR_MARKERS = (
    "ModuleNotFoundError",
    "ImportError",
    "No module named",
    "MemoryError",
    "ERROR collecting",
)
_BOOTSTRAP = (
    "import os, resource, sys; "
    "limit = int(sys.argv[1]); "
    "resource.setrlimit(resource.RLIMIT_AS, (limit, limit)); "
    "os.execv(sys.executable, "
    "[sys.executable, '-m', 'pytest', *sys.argv[2:]])"
)
_MAX_SOURCE_FILE_BYTES = 2 * 1024 * 1024


@dataclass(frozen=True)
class UnitTestRunnerLimits:
    """Limits include a per-process virtual address-space cap on POSIX."""

    timeout_seconds: float = 120.0
    memory_mb: int = 1024
    max_log_bytes: int = 2 * 1024 * 1024
    max_report_bytes: int = 16 * 1024 * 1024

    def __post_init__(self) -> None:
        if not isfinite(self.timeout_seconds) or self.timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be greater than zero.")
        if self.memory_mb < 128:
            raise ValueError("memory_mb must be at least 128.")
        if self.max_log_bytes < 1024:
            raise ValueError("max_log_bytes must be at least 1024.")
        if self.max_report_bytes < 1024:
            raise ValueError("max_report_bytes must be at least 1024.")


class UnitTestRunner:
    """Run pytest with POSIX resource limits; this is not a security sandbox."""

    def __init__(
        self,
        limits: UnitTestRunnerLimits | None = None,
        *,
        python_executable: str | Path = sys.executable,
        evidence_directory: str | Path | None = None,
        environment: Mapping[str, str] | None = None,
    ) -> None:
        self._limits = limits or UnitTestRunnerLimits()
        self._python_executable = str(python_executable)
        self._evidence_directory = (
            Path(evidence_directory)
            if evidence_directory is not None
            else Path(tempfile.gettempdir()) / f"zral-qa-unit-{_current_uid()}"
        )
        self._environment = dict(environment or {})

    def run(
        self,
        project_path: str | Path,
        *,
        run_id: str | None = None,
    ) -> TestRun:
        started = datetime.now(UTC)
        started_monotonic = time.monotonic()
        run_id = run_id or str(uuid.uuid4())
        if not _RUN_ID_PATTERN.fullmatch(run_id):
            raise ValueError("run_id must be a safe path component.")

        root = Path(project_path).resolve(strict=True)
        if not root.is_dir():
            raise ValueError("project_path must refer to a directory.")
        run_directory = self._create_run_directory(run_id)
        log_path = run_directory / "run.log"
        report_path = run_directory / "junit.xml"
        temp_path = run_directory / "tmp"
        home_path = run_directory / "home"
        temp_path.mkdir()
        home_path.mkdir()

        test_files = _discover_test_files(root)
        source_by_file: dict[Path, tuple[ArtefactReference, ...]] = {}
        static_errors = _validate_test_files(test_files, source_by_file)
        suite_id = f"unit-{hashlib.sha256(str(root).encode()).hexdigest()[:16]}"

        results: tuple[TestResult, ...]
        if not test_files:
            log_path.write_text("No pytest test files were discovered.\n", encoding="utf-8")
            log_evidence = _evidence(log_path, "pytest")
            results = (
                _synthetic_result(
                    "unit-runner:no-tests",
                    "No pytest test files were discovered.",
                    status="error",
                    evidence=(log_evidence,),
                ),
            )
        elif static_errors:
            log_path.write_text(
                "\n".join(
                    f"{path.relative_to(root).as_posix()}: {message}"
                    for path, message in static_errors.items()
                )
                + "\n",
                encoding="utf-8",
            )
            log_evidence = _evidence(log_path, "pytest-static-validator")
            results = tuple(
                _synthetic_result(
                    f"static-validation:{path.relative_to(root).as_posix()}",
                    message,
                    status="error",
                    evidence=(log_evidence,),
                )
                for path, message in static_errors.items()
            )
        else:
            return self._execute(
                root,
                run_id=run_id,
                suite_id=suite_id,
                started=started,
                started_monotonic=started_monotonic,
                log_path=log_path,
                report_path=report_path,
                temp_path=temp_path,
                home_path=home_path,
                test_files=test_files,
                source_by_file=source_by_file,
            )

        completed = datetime.now(UTC)
        return TestRun(
            run_id=run_id,
            suite_id=suite_id,
            started_at=started,
            completed_at=completed,
            results=results,
            evidence=(log_evidence,),
        )

    def _execute(
        self,
        root: Path,
        *,
        run_id: str,
        suite_id: str,
        started: datetime,
        started_monotonic: float,
        log_path: Path,
        report_path: Path,
        temp_path: Path,
        home_path: Path,
        test_files: tuple[Path, ...],
        source_by_file: dict[Path, tuple[ArtefactReference, ...]],
    ) -> TestRun:
        command = [
            self._python_executable,
            "-c",
            _BOOTSTRAP,
            str(self._limits.memory_mb * 1024 * 1024),
            "--junitxml",
            str(report_path),
            "-p",
            "no:cacheprovider",
            "-q",
            *(str(path) for path in test_files),
        ]
        environment = {
            "PATH": os.environ.get("PATH", os.defpath),
            "LANG": os.environ.get("LANG", "C.UTF-8"),
            "LC_ALL": os.environ.get("LC_ALL", ""),
            "TZ": os.environ.get("TZ", "UTC"),
            "CI": "true",
            "NO_COLOR": "1",
            "PYTHONNOUSERSITE": "1",
            "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
            "HOME": str(home_path),
            "TMPDIR": str(temp_path),
            **self._environment,
        }
        terminal_error: str | None = None
        exit_code: int | None = None
        process: subprocess.Popen[bytes] | None = None
        with tempfile.TemporaryFile() as output:
            try:
                process = subprocess.Popen(
                    command,
                    cwd=root,
                    env=environment,
                    stdin=subprocess.DEVNULL,
                    stdout=output,
                    stderr=subprocess.STDOUT,
                    shell=False,
                    close_fds=True,
                    start_new_session=True,
                )
                deadline = started_monotonic + self._limits.timeout_seconds
                while process.poll() is None:
                    if time.monotonic() >= deadline:
                        terminal_error = "Unit test run exceeded its time limit."
                        _stop_process_group(process)
                        break
                    if os.fstat(output.fileno()).st_size > self._limits.max_log_bytes:
                        terminal_error = "Unit test output exceeded its configured limit."
                        _stop_process_group(process)
                        break
                    if (
                        report_path.exists()
                        and report_path.stat().st_size > self._limits.max_report_bytes
                    ):
                        terminal_error = (
                            "JUnit report exceeded its configured size limit."
                        )
                        _stop_process_group(process)
                        break
                    time.sleep(0.02)
                exit_code = process.poll()
                if exit_code is None:
                    exit_code = process.wait(timeout=2)
                log_bytes = _read_bounded_output(output, self._limits.max_log_bytes)
            except OSError as error:
                terminal_error = f"Could not start pytest: {error}"
                log_bytes = str(error).encode("utf-8", errors="replace")

        if terminal_error is not None:
            log_bytes += f"\n[runner] {terminal_error}\n".encode()
        log_path.write_bytes(log_bytes[: self._limits.max_log_bytes])
        report_present = report_path.exists()
        if report_present and report_path.stat().st_size > self._limits.max_report_bytes:
            report_path.unlink()
            report_present = False

        log_evidence = _evidence(log_path, "pytest")
        evidence = [log_evidence]
        if report_present:
            evidence.append(_evidence(report_path, "pytest-junitxml"))
        output_text = log_bytes.decode("utf-8", errors="replace")

        if terminal_error is not None:
            results = (
                _synthetic_result(
                    "unit-runner:resource-limit",
                    terminal_error,
                    status="error",
                    evidence=tuple(evidence),
                ),
            )
        elif report_present:
            try:
                results = _parse_junit_report(
                    report_path,
                    root,
                    source_by_file,
                    tuple(evidence),
                )
            except (ET.ParseError, OSError, ValueError) as error:
                results = (
                    _synthetic_result(
                        "unit-runner:invalid-report",
                        f"pytest produced an unreadable JUnit report: {error}",
                        status="error",
                        evidence=tuple(evidence),
                    ),
                )
        elif exit_code == 5:
            results = (
                _synthetic_result(
                    "unit-runner:no-tests",
                    "pytest completed without collecting any tests.",
                    status="error",
                    evidence=tuple(evidence),
                ),
            )
        else:
            detail = output_text.strip() or f"pytest exited with code {exit_code}."
            results = (
                _synthetic_result(
                    "unit-runner:environment-error",
                    detail,
                    status="error",
                    evidence=tuple(evidence),
                ),
            )

        completed = datetime.now(UTC)
        return TestRun(
            run_id=run_id,
            suite_id=suite_id,
            started_at=started,
            completed_at=completed,
            results=results,
            evidence=tuple(evidence),
        )

    def _create_run_directory(self, run_id: str) -> Path:
        self._evidence_directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        run_directory = self._evidence_directory / run_id
        run_directory.mkdir(mode=0o700)
        return run_directory


def _discover_test_files(root: Path) -> tuple[Path, ...]:
    found: list[Path] = []
    for current, directories, filenames in os.walk(root, followlinks=False):
        directories[:] = sorted(
            name
            for name in directories
            if name not in _EXCLUDED_DIRECTORIES
            and not (Path(current) / name).is_symlink()
        )
        for filename in sorted(filenames):
            path = Path(current) / filename
            if path.is_symlink() or not any(
                path.match(pattern) for pattern in _TEST_FILE_PATTERNS
            ):
                continue
            found.append(path.resolve(strict=True))
    return tuple(found)


def _validate_test_files(
    test_files: tuple[Path, ...],
    source_by_file: dict[Path, tuple[ArtefactReference, ...]],
) -> dict[Path, str]:
    errors: dict[Path, str] = {}
    for path in test_files:
        try:
            content = path.read_bytes()
            if len(content) > _MAX_SOURCE_FILE_BYTES:
                errors[path] = "Test file exceeds the static validation size limit."
                continue
            text = content.decode("utf-8")
            ast.parse(text, filename=str(path))
            source_by_file[path] = _source_references(text)
        except (OSError, UnicodeDecodeError, SyntaxError, ValueError) as error:
            errors[path] = f"Static test validation failed: {error}"
    return errors


def _source_references(text: str) -> tuple[ArtefactReference, ...]:
    references: list[ArtefactReference] = []
    for line in text.splitlines()[:20]:
        match = _SOURCE_HEADER.fullmatch(line.strip())
        if match is None:
            continue
        references.append(
            ArtefactReference(
                artefact_id=match.group("id"),
                version=match.group("version"),
                kind=match.group("kind"),
                content_hash=match.group("hash"),
            )
        )
    return tuple(references)


def _parse_junit_report(
    report_path: Path,
    project_root: Path,
    source_by_file: dict[Path, tuple[ArtefactReference, ...]],
    evidence: tuple[Evidence, ...],
) -> tuple[TestResult, ...]:
    root = ET.parse(report_path).getroot()
    test_cases = list(root.iter("testcase"))
    if not test_cases:
        return (
            _synthetic_result(
                "unit-runner:no-tests",
                "pytest completed without collecting any tests.",
                status="error",
                evidence=evidence,
            ),
        )

    results: list[TestResult] = []
    for case in test_cases:
        class_name = case.attrib.get("classname", "")
        file_attribute = case.attrib.get("file")
        candidate = (
            (project_root / file_attribute).resolve()
            if file_attribute
            else _file_from_classname(project_root, class_name, source_by_file)
        )
        artifacts = source_by_file.get(candidate, ())
        failure = case.find("failure")
        error = case.find("error")
        skipped = case.find("skipped")
        outcome = failure if failure is not None else error
        captured = "\n".join(
            value
            for value in (
                outcome.attrib.get("message", "") if outcome is not None else "",
                outcome.text or "" if outcome is not None else "",
                case.findtext("system-out", default=""),
                case.findtext("system-err", default=""),
            )
            if value
        )
        if skipped is not None:
            status = "skipped"
        elif failure is not None:
            status = "fail"
        elif error is not None:
            status = "error"
        else:
            status = "pass"

        environment_error = (
            status != "pass"
            and any(marker.casefold() in captured.casefold() for marker in _ENVIRONMENT_ERROR_MARKERS)
        )
        is_invariant_failure = (
            status in ("fail", "error")
            and _FORMAL_INVARIANT_MARKER.casefold() in captured.casefold()
        )
        if is_invariant_failure and not artifacts:
            classification_message = (
                "Formal invariant assertion detected, but no originating artefact "
                "version was present in the generated test header. "
            )
            result = classify_test_result(
                _test_case_for(
                    case,
                    artifacts,
                    classification_message + (outcome.attrib.get("message", "") if outcome is not None else ""),
                ),
                "error",
                duration_ms=_duration_ms(case.attrib.get("time")),
                message=classification_message.rstrip(),
                evidence=evidence,
                environment_error=True,
            )
        else:
            result = classify_test_result(
                _test_case_for(case, artifacts),
                status,
                duration_ms=_duration_ms(case.attrib.get("time")),
                failure_output=captured,
                message=(
                    outcome.attrib.get("message") or (outcome.text or "").strip()
                    if outcome is not None
                    else None
                ),
                evidence=evidence,
                environment_error=environment_error,
            )
        results.append(result)
    return tuple(results)


def _file_from_classname(
    root: Path,
    classname: str,
    source_by_file: dict[Path, tuple[ArtefactReference, ...]],
) -> Path:
    suffix = f"{classname.replace('.', '/')}.py"
    candidate = (root / suffix).resolve()
    if candidate in source_by_file:
        return candidate
    module = classname.rsplit(".", 1)[0]
    matches = [
        path
        for path in source_by_file
        if path.stem == module.rsplit(".", 1)[-1]
    ]
    return matches[0] if len(matches) == 1 else candidate


def _test_case_for(
    case: ET.Element,
    source_artefacts: tuple[ArtefactReference, ...],
    description: str | None = None,
) -> TestCase:
    class_name = case.attrib.get("classname", "")
    name = case.attrib.get("name", "unnamed")
    test_id = f"{class_name}::{name}" if class_name else name
    return TestCase(
        test_case_id=test_id,
        name=name,
        description=description or f"Pytest case {test_id}",
        source_artefacts=source_artefacts,
    )


def _synthetic_result(
    test_case_id: str,
    message: str,
    *,
    status: TestResultStatus,
    evidence: tuple[Evidence, ...],
) -> TestResult:
    return classify_test_result(
        TestCase(test_case_id, test_case_id, message),
        status,
        duration_ms=0,
        message=message,
        evidence=evidence,
        environment_error=True,
    )


def _evidence(path: Path, producer: str) -> Evidence:
    content_hash = hashlib.sha256(path.read_bytes()).hexdigest()
    return Evidence(
        evidence_id=f"sha256:{content_hash}",
        kind="run-log",
        uri=path.resolve().as_uri(),
        producer=producer,
        content_hash=content_hash,
    )


def _duration_ms(value: str | None) -> int:
    try:
        return max(0, round(float(value or 0) * 1000))
    except ValueError:
        return 0


def _read_bounded_output(output: BinaryIO, max_bytes: int) -> bytes:
    output.seek(0)
    return output.read(max_bytes)


def _stop_process_group(process: subprocess.Popen[bytes]) -> None:
    try:
        os.killpg(process.pid, signal.SIGTERM)
        process.wait(timeout=1)
    except (ProcessLookupError, subprocess.TimeoutExpired):
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait()


def _current_uid() -> str:
    return str(os.getuid()) if hasattr(os, "getuid") else "default"
