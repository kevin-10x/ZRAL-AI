from __future__ import annotations

import ast
import base64
import hashlib
import json
import os
import re
import tempfile
import time
import uuid
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from math import isfinite
from pathlib import Path
from typing import Any, Mapping
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import (
    HTTPRedirectHandler,
    Request,
    build_opener,
)

from app.codex.foundation.inspector import ArtefactInspector
from app.codex.testing import ApiTestBinding, GeneratedTestFile, TestingEngine
from app.codex.testing.models import TestGenerationWarning
from app.qa.foundation.classification import classify_test_result
from app.qa.foundation.models import (
    ArtefactReference,
    Evidence,
    TestCase,
    TestResult,
    TestResultStatus,
    TestRun,
)
from app.qa.integration.build_adapter import (
    BuildServiceAdapter,
    BuiltService,
    IntegrationBuildError,
    build_report_json,
)
from app.qa.integration.models import IntegrationRunReport, IntegrationRunStatus

_API_TEST_PATH = "tests/generated/test_api_requirements.py"
_SOURCE_HEADER = re.compile(
    r"^# Source: (?P<kind>[^:\s]+):(?P<id>[^@\s]+)@(?P<version>[^\s]+)"
    r"(?: \(sha256:(?P<hash>[a-fA-F0-9]{64})\))?$"
)
_RUN_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_MAX_GENERATED_TEST_BYTES = 2 * 1024 * 1024


@dataclass(frozen=True)
class IntegrationTestRunnerLimits:
    request_timeout_seconds: float = 10.0
    max_response_bytes: int = 2 * 1024 * 1024

    def __post_init__(self) -> None:
        if (
            not isfinite(self.request_timeout_seconds)
            or self.request_timeout_seconds <= 0
        ):
            raise ValueError("request_timeout_seconds must be greater than zero.")
        if self.max_response_bytes < 1024:
            raise ValueError("max_response_bytes must be at least 1024.")


class _NoRedirectHandler(HTTPRedirectHandler):
    def redirect_request(
        self,
        _request: Request,
        _response: Any,
        _code: int,
        _message: str,
        _headers: Mapping[str, str],
        _new_url: str,
    ) -> None:
        del _request, _response, _code, _message, _headers, _new_url
        return None


class IntegrationTestRunner:
    """Generate API cases from Codex contracts and execute them against a build."""

    def __init__(
        self,
        build_adapter: BuildServiceAdapter,
        *,
        limits: IntegrationTestRunnerLimits | None = None,
        evidence_directory: str | Path | None = None,
        test_generator: TestingEngine | None = None,
        artefact_inspector: ArtefactInspector | None = None,
    ) -> None:
        self._build_adapter = build_adapter
        self._limits = limits or IntegrationTestRunnerLimits()
        self._evidence_directory = (
            Path(evidence_directory)
            if evidence_directory is not None
            else Path(tempfile.gettempdir())
            / f"zral-qa-integration-{_current_uid()}"
        )
        self._test_generator = test_generator or TestingEngine()
        self._artefact_inspector = artefact_inspector or ArtefactInspector()
        self._http = build_opener(_NoRedirectHandler())

    def run(
        self,
        project_path: str | Path,
        bindings: tuple[ApiTestBinding, ...],
        *,
        run_id: str | None = None,
    ) -> IntegrationRunReport:
        run_id = run_id or str(uuid.uuid4())
        if not _RUN_ID_PATTERN.fullmatch(run_id):
            raise ValueError("run_id must be a safe path component.")
        project_root = Path(project_path).resolve(strict=True)
        if not project_root.is_dir():
            raise ValueError("project_path must refer to a directory.")
        run_directory = self._create_run_directory(run_id)
        started = datetime.now(UTC)

        artefact_report = self._artefact_inspector.inspect(project_root)
        generation = self._test_generator.generate(artefact_report, bindings)
        generated_api = next(
            (item for item in generation.files if item.path == _API_TEST_PATH),
            None,
        )
        if generated_api is None:
            reason = (
                "No API tests were generated from approved project requirements "
                "and API bindings."
            )
            generation_evidence = self._write_json_evidence(
                run_directory / "generation.json",
                {
                    "warnings": [_warning_dict(item) for item in generation.warnings],
                    "missing_inputs": [
                        issue.message for issue in generation.missing_inputs
                    ],
                    "invalid_inputs": [
                        issue.message for issue in generation.invalid_inputs
                    ],
                },
                producer="codex-testing",
            )
            return self._report_without_build(
                run_id,
                project_root,
                started,
                reason,
                status="blocked",
                evidence=(generation_evidence,),
                generation_warnings=generation.warnings,
            )

        try:
            cases = _read_generated_api_cases(generated_api)
        except (SyntaxError, ValueError, TypeError) as error:
            evidence = self._write_text_evidence(
                run_directory / "generated_api_tests.py",
                generated_api.content,
                producer="codex-testing",
            )
            reason = f"Generated API tests failed static validation: {error}"
            return self._report_without_build(
                run_id,
                project_root,
                started,
                reason,
                status="blocked",
                evidence=(evidence,),
                generation_warnings=generation.warnings,
            )

        generated_evidence = self._write_text_evidence(
            run_directory / "generated_api_tests.py",
            generated_api.content,
            producer="codex-testing",
        )
        generation_evidence = self._write_json_evidence(
            run_directory / "generation.json",
            {"warnings": [_warning_dict(item) for item in generation.warnings]},
            producer="codex-testing",
        )

        try:
            with self._build_adapter.build_and_serve(str(project_root)) as service:
                return self._run_cases(
                    service,
                    cases,
                    generated_api,
                    run_id=run_id,
                    project_root=project_root,
                    started=started,
                    run_directory=run_directory,
                    generation_warnings=generation.warnings,
                    initial_evidence=(generated_evidence, generation_evidence),
                )
        except IntegrationBuildError as error:
            report = error.build_report
            build_evidence = (
                self._write_json_evidence(
                    run_directory / "build-report.json",
                    build_report_json(report),
                    producer="codex-build",
                )
                if report is not None
                else self._write_json_evidence(
                    run_directory / "build-error.json",
                    {"error": str(error)},
                    producer="codex-build-adapter",
                )
            )
            return self._report_without_build(
                run_id,
                project_root,
                started,
                str(error),
                status="blocked",
                build_report=report,
                evidence=(generated_evidence, generation_evidence, build_evidence),
                generation_warnings=generation.warnings,
            )

    def _run_cases(
        self,
        service: BuiltService,
        cases: tuple[dict[str, Any], ...],
        generated_api: GeneratedTestFile,
        *,
        run_id: str,
        project_root: Path,
        started: datetime,
        run_directory: Path,
        generation_warnings: tuple[TestGenerationWarning, ...],
        initial_evidence: tuple[Evidence, ...],
    ) -> IntegrationRunReport:
        build_evidence = self._write_json_evidence(
            run_directory / "build-report.json",
            build_report_json(service.build_report),
            producer="codex-build",
        )
        results: list[TestResult] = []
        all_evidence = list(initial_evidence)
        all_evidence.append(build_evidence)
        source_artefacts = _source_references(generated_api)

        for index, case in enumerate(cases, start=1):
            request_evidence_path = run_directory / f"exchange-{index:04d}.request.json"
            response_evidence_path = run_directory / f"exchange-{index:04d}.response.json"
            result, evidence_items = self._execute_case(
                service.base_url,
                case,
                request_evidence_path,
                response_evidence_path,
                source_artefacts,
            )
            results.append(result)
            all_evidence.extend(evidence_items)

        for warning in generation_warnings:
            if warning.code not in {
                "api_bindings_missing",
                "api_binding_unknown_requirement",
            }:
                continue
            message = f"{warning.code}: {warning.message}"
            results.append(
                _synthetic_result(
                    f"integration:contract-coverage:{warning.code}",
                    message,
                    status="fail",
                    environment_error=False,
                    evidence=initial_evidence,
                )
            )

        if not cases:
            reason = (
                "Approved requirements had no reviewed API bindings; no requests "
                "were sent."
            )
            warning_evidence = self._write_text_evidence(
                run_directory / "coverage-gap.log",
                reason,
                producer="codex-testing",
            )
            all_evidence.append(warning_evidence)
            results.append(
                _synthetic_result(
                    "integration:missing-bindings",
                    reason,
                    status="fail",
                    environment_error=False,
                    evidence=tuple(all_evidence),
                )
            )

        completed = datetime.now(UTC)
        suite_id = f"integration-{hashlib.sha256(str(project_root).encode()).hexdigest()[:16]}"
        test_run = TestRun(
            run_id=run_id,
            suite_id=suite_id,
            started_at=started,
            completed_at=completed,
            results=tuple(results),
            evidence=tuple(all_evidence),
        )
        failed = any(result.status in ("fail", "error") for result in results)
        return IntegrationRunReport(
            status="failed" if failed else "passed",
            test_run=test_run,
            build_report=service.build_report,
            generation_warnings=generation_warnings,
            failure_reason=(
                "One or more integration cases did not pass." if failed else None
            ),
        )

    def _execute_case(
        self,
        base_url: str,
        case: dict[str, Any],
        request_path: Path,
        response_path: Path,
        source_artefacts: tuple[ArtefactReference, ...],
    ) -> tuple[TestResult, tuple[Evidence, ...]]:
        started = time.monotonic()
        method = case["method"]
        path = case["path"]
        query = urlencode(case.get("query_params") or {}, doseq=True)
        url = f"{base_url.rstrip('/')}{path}"
        if query:
            url = f"{url}?{query}"
        request_body = (
            json.dumps(
                case["request_json"],
                ensure_ascii=False,
                separators=(",", ":"),
                allow_nan=False,
            ).encode("utf-8")
            if case.get("request_json") is not None
            else None
        )
        request_headers = {"Accept": "application/json"}
        if request_body is not None:
            request_headers["Content-Type"] = "application/json"
        request_record = {
            "method": method,
            "url": url,
            "headers": request_headers,
            "body_base64": (
                base64.b64encode(request_body).decode("ascii")
                if request_body is not None
                else None
            ),
        }
        request_evidence = self._write_json_evidence(
            request_path,
            request_record,
            producer="zral-integration-runner",
        )
        test_case = TestCase(
            test_case_id=case["test_id"],
            name=case["title"],
            description=case["description"],
            source_artefacts=source_artefacts,
        )

        request = Request(url, data=request_body, headers=request_headers, method=method)
        try:
            try:
                response = self._http.open(
                    request,
                    timeout=self._limits.request_timeout_seconds,
                )
            except HTTPError as error:
                response = error
        except (OSError, TimeoutError, URLError) as error:
            message = f"Could not complete API request: {error}"
            result = classify_test_result(
                test_case,
                "error",
                duration_ms=_elapsed_ms(started),
                message=message,
                evidence=(request_evidence,),
                environment_error=True,
            )
            return result, (request_evidence,)

        with closing(response):
            status_code = response.status
            response_headers = _safe_headers(response.headers.items())
            try:
                response_body = response.read(self._limits.max_response_bytes + 1)
            except (OSError, TimeoutError) as error:
                response_evidence = self._write_json_evidence(
                    response_path,
                    {
                        "status_code": status_code,
                        "headers": response_headers,
                        "body_base64": "",
                        "truncated": False,
                        "read_error": str(error),
                    },
                    producer="zral-integration-runner",
                )
                evidence_items = (request_evidence, response_evidence)
                result = classify_test_result(
                    test_case,
                    "error",
                    duration_ms=_elapsed_ms(started),
                    message=f"Could not read API response: {error}",
                    evidence=evidence_items,
                    environment_error=True,
                )
                return result, evidence_items

        response_truncated = len(response_body) > self._limits.max_response_bytes
        response_body = response_body[: self._limits.max_response_bytes]
        response_record = {
            "status_code": status_code,
            "headers": response_headers,
            "body_base64": base64.b64encode(response_body).decode("ascii"),
            "truncated": response_truncated,
        }
        response_evidence = self._write_json_evidence(
            response_path,
            response_record,
            producer="zral-integration-runner",
        )
        evidence_items = (request_evidence, response_evidence)
        if response_truncated:
            status = "error"
            message = (
                "API response exceeded the configured "
                f"{self._limits.max_response_bytes}-byte limit."
            )
            env_error = True
        else:
            message = _assert_response_contract(case, status_code, response_body)
            status = "pass" if message is None else "fail"
            env_error = False
        result = classify_test_result(
            test_case,
            status,
            duration_ms=_elapsed_ms(started),
            failure_output=message or "",
            message=message,
            evidence=evidence_items,
            environment_error=env_error,
        )
        return result, evidence_items

    def _report_without_build(
        self,
        run_id: str,
        project_root: Path,
        started: datetime,
        reason: str,
        *,
        status: IntegrationRunStatus,
        evidence: tuple[Evidence, ...],
        build_report: Any = None,
        generation_warnings: tuple[TestGenerationWarning, ...] = (),
    ) -> IntegrationRunReport:
        test_result = _synthetic_result(
            f"integration:{status}",
            reason,
            status="error",
            environment_error=True,
            evidence=evidence,
        )
        test_run = TestRun(
            run_id=run_id,
            suite_id=f"integration-{hashlib.sha256(str(project_root).encode()).hexdigest()[:16]}",
            started_at=started,
            completed_at=datetime.now(UTC),
            results=(test_result,),
            evidence=evidence,
        )
        return IntegrationRunReport(
            status=status,
            test_run=test_run,
            build_report=build_report,
            generation_warnings=generation_warnings,
            failure_reason=reason,
        )

    def _create_run_directory(self, run_id: str) -> Path:
        self._evidence_directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        run_directory = self._evidence_directory / run_id
        run_directory.mkdir(mode=0o700)
        return run_directory

    @staticmethod
    def _write_json_evidence(
        path: Path,
        value: Any,
        *,
        producer: str,
    ) -> Evidence:
        encoded = json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
        path.write_bytes(encoded)
        return _evidence(path, producer)

    @staticmethod
    def _write_text_evidence(path: Path, text: str, *, producer: str) -> Evidence:
        path.write_text(text, encoding="utf-8")
        return _evidence(path, producer)


def _read_generated_api_cases(
    generated_file: GeneratedTestFile,
) -> tuple[dict[str, Any], ...]:
    if len(generated_file.content.encode("utf-8")) > _MAX_GENERATED_TEST_BYTES:
        raise ValueError("Generated API test file exceeds static validation limit.")
    tree = ast.parse(generated_file.content, filename=generated_file.path)
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        if not any(
            isinstance(target, ast.Name) and target.id == "API_REQUIREMENT_CASES"
            for target in node.targets
        ):
            continue
        value = ast.literal_eval(node.value)
        if not isinstance(value, list):
            raise ValueError("API_REQUIREMENT_CASES must be a literal list.")
        cases: list[dict[str, Any]] = []
        for case in value:
            if not isinstance(case, dict):
                raise ValueError("Each generated API case must be a literal object.")
            if not all(
                isinstance(case.get(key), str)
                for key in ("test_id", "title", "description", "method", "path")
            ):
                raise ValueError("Generated API case has invalid string fields.")
            statuses = case.get("expected_statuses")
            if not isinstance(statuses, list) or not statuses:
                raise ValueError("Generated API case requires expected status codes.")
            if any(
                not isinstance(code, int) or isinstance(code, bool) or not 100 <= code <= 599
                for code in statuses
            ):
                raise ValueError("Generated API case contains an invalid status code.")
            cases.append(case)
        return tuple(cases)
    return ()


def _assert_response_contract(
    case: dict[str, Any],
    status_code: int,
    response_body: bytes,
) -> str | None:
    requirement_code = case["requirement_code"]
    expected_statuses = case["expected_statuses"]
    if status_code not in expected_statuses:
        return (
            f"API REQUIREMENT VIOLATION [{requirement_code}]: expected status in "
            f"{expected_statuses}, got {status_code}"
        )
    expected_json = case.get("expected_json")
    if expected_json is None:
        return None
    try:
        actual = json.loads(response_body)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        return (
            f"API REQUIREMENT VIOLATION [{requirement_code}]: response is not valid "
            f"JSON: {error}"
        )
    if not isinstance(actual, dict):
        return (
            f"API REQUIREMENT VIOLATION [{requirement_code}]: "
            "response is not a JSON object"
        )
    difference = _first_json_difference(actual, expected_json)
    if difference is not None:
        return f"API REQUIREMENT VIOLATION [{requirement_code}]: {difference}"
    return None


def _first_json_difference(actual: dict[str, Any], expected: dict[str, Any]) -> str | None:
    for key, expected_value in expected.items():
        if key not in actual:
            return f"missing JSON field {key!r}"
        actual_value = actual[key]
        if isinstance(expected_value, dict):
            if not isinstance(actual_value, dict):
                return f"field {key!r} is not a JSON object"
            nested_difference = _first_json_difference(actual_value, expected_value)
            if nested_difference is not None:
                return f"field {key!r}: {nested_difference}"
        elif type(actual_value) is not type(expected_value) or actual_value != expected_value:
            return f"field {key!r}: expected {expected_value!r}, got {actual_value!r}"
    return None


def _source_references(
    generated_file: GeneratedTestFile,
) -> tuple[ArtefactReference, ...]:
    references: list[ArtefactReference] = []
    for line in generated_file.content.splitlines()[:20]:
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


def _safe_headers(headers: Any) -> list[tuple[str, str]]:
    sensitive = {"set-cookie", "set-cookie2", "authorization", "proxy-authorization"}
    return [
        (
            str(key),
            "<redacted>" if str(key).casefold() in sensitive else str(value),
        )
        for key, value in headers
    ]


def _warning_dict(warning: TestGenerationWarning) -> dict[str, str | None]:
    return {
        "code": warning.code,
        "message": warning.message,
        "artefact_id": warning.artefact_id,
    }


def _synthetic_result(
    test_case_id: str,
    message: str,
    *,
    status: TestResultStatus,
    environment_error: bool,
    evidence: tuple[Evidence, ...],
) -> TestResult:
    return classify_test_result(
        TestCase(test_case_id, test_case_id, message),
        status,
        duration_ms=0,
        message=message,
        evidence=evidence,
        environment_error=environment_error,
    )


def _evidence(path: Path, producer: str) -> Evidence:
    content_hash = hashlib.sha256(path.read_bytes()).hexdigest()
    return Evidence(
        evidence_id=f"sha256:{content_hash}",
        kind="trace",
        uri=path.resolve().as_uri(),
        producer=producer,
        content_hash=content_hash,
    )


def _current_uid() -> str:
    return str(os.getuid()) if hasattr(os, "getuid") else "default"


def _elapsed_ms(started: float) -> int:
    return max(0, round((time.monotonic() - started) * 1000))
