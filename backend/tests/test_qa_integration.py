import base64
import json
import threading
from contextlib import contextmanager
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Generator

import pytest

from app.codex.build.models import BuildPhaseResult, BuildReport
from app.codex.testing import ApiTestBinding
from app.qa.integration import (
    BuiltService,
    CodexBuildAdapter,
    IntegrationTestRunner,
)


def _write_project_contract(
    project: Path,
    *,
    additional_requirement: bool = False,
) -> None:
    requirements = {
        "project_summary": "Account service contract.",
        "functional_requirements": [
            {
                "requirement_code": "REQ-1",
                "title": "Create an account",
                "description": "Create an account and return its identifier.",
                "requirement_type": "functional",
                "priority": "high",
                "acceptance_criteria": ["A successful response contains an id."],
            },
            *(
                [
                    {
                        "requirement_code": "REQ-2",
                        "title": "List accounts",
                        "description": "List all accounts.",
                        "requirement_type": "functional",
                        "priority": "medium",
                        "acceptance_criteria": ["A successful response is an array."],
                    }
                ]
                if additional_requirement
                else []
            ),
        ],
    }
    (project / "requirements.json").write_text(
        json.dumps({"artefact_status": "approved", "content": requirements}),
        encoding="utf-8",
    )
    (project / "codex-artefacts.json").write_text(
        json.dumps(
            {
                "artefacts": [
                    {
                        "id": "requirements-v2",
                        "kind": "requirement",
                        "uri": "requirements.json",
                        "version": "2",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )


def _build_report(project: Path) -> BuildReport:
    phase = BuildPhaseResult(
        phase="build",
        status="passed",
        command=("npm", "run", "build"),
        exit_code=0,
        logs="build complete",
        logs_truncated=False,
        duration_ms=10,
        summary="build complete",
    )
    boot = BuildPhaseResult(
        phase="boot",
        status="booted",
        command=("npm", "run", "start"),
        exit_code=None,
        logs="service booted",
        logs_truncated=False,
        duration_ms=10,
        summary="service observed",
    )
    now = datetime.now(UTC).isoformat()
    return BuildReport(
        id="build-1",
        project_path=str(project),
        verified_snapshot_hash="a" * 64,
        status="succeeded",
        quality_report=None,
        authorization=None,
        build=phase,
        boot=boot,
        invariant_traces=(),
        warnings=(),
        failure_reason=None,
        started_at=now,
        completed_at=now,
    )


class _FakeBuildAdapter:
    def __init__(self, report: BuildReport, base_url: str) -> None:
        self.report = report
        self.base_url = base_url

    @contextmanager
    def build_and_serve(
        self,
        project_path: str,
    ) -> Generator[BuiltService, None, None]:
        assert self.report.project_path == project_path
        yield BuiltService(self.report, self.base_url)


class _AccountHandler(BaseHTTPRequestHandler):
    seen_requests: list[tuple[str, bytes]] = []

    def do_POST(self) -> None:
        body = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        self.seen_requests.append((self.path, body))
        payload = json.dumps({"id": "account-7", "name": "Example"}).encode()
        self.send_response(201)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format: str, *args: object) -> None:
        del format, args


def test_generates_contract_cases_runs_against_build_and_records_exchanges(
    tmp_path: Path,
) -> None:
    project = tmp_path / "project"
    project.mkdir()
    _write_project_contract(project)
    _AccountHandler.seen_requests = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), _AccountHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        runner = IntegrationTestRunner(
            _FakeBuildAdapter(
                _build_report(project),
                f"http://127.0.0.1:{server.server_port}",
            ),
            evidence_directory=tmp_path / "evidence",
        )
        run = runner.run(
            project,
            (
                ApiTestBinding(
                    requirement_code="REQ-1",
                    method="POST",
                    path="/accounts",
                    expected_statuses=(201,),
                    request_json={"name": "Example"},
                    query_params={"source": "qa"},
                    expected_json={"id": "account-7"},
                ),
            ),
            run_id="account-api",
        )
    finally:
        server.shutdown()
        thread.join(timeout=2)
        server.server_close()

    assert run.status == "passed"
    assert run.build_report is not None
    assert len(run.test_run.results) == 1
    result = run.test_run.results[0]
    assert result.status == "pass"
    assert result.originating_artefacts[0].version == "2"
    assert len(result.evidence) == 2
    request_evidence = next(item for item in result.evidence if "request" in item.uri)
    response_evidence = next(item for item in result.evidence if "response" in item.uri)
    request_record = json.loads(Path(request_evidence.uri.removeprefix("file://")).read_text())
    response_record = json.loads(Path(response_evidence.uri.removeprefix("file://")).read_text())
    assert request_record["method"] == "POST"
    assert request_record["url"].endswith("/accounts?source=qa")
    assert json.loads(base64.b64decode(request_record["body_base64"])) == {
        "name": "Example"
    }
    assert response_record["status_code"] == 201
    assert json.loads(base64.b64decode(response_record["body_base64"]))["id"] == "account-7"
    assert len(_AccountHandler.seen_requests) == 1


def test_response_contract_mismatch_is_a_deterministic_failure(
    tmp_path: Path,
) -> None:
    project = tmp_path / "project"
    project.mkdir()
    _write_project_contract(project)
    server = ThreadingHTTPServer(("127.0.0.1", 0), _AccountHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        run = IntegrationTestRunner(
            _FakeBuildAdapter(
                _build_report(project),
                f"http://localhost:{server.server_port}",
            ),
            evidence_directory=tmp_path / "evidence",
        ).run(
            project,
            (
                ApiTestBinding(
                    requirement_code="REQ-1",
                    method="POST",
                    path="/accounts",
                    expected_statuses=(201,),
                    request_json={"name": "Example"},
                    expected_json={"id": "wrong-id"},
                ),
            ),
            run_id="mismatch",
        )
    finally:
        server.shutdown()
        thread.join(timeout=2)
        server.server_close()

    assert run.status == "failed"
    result = run.test_run.results[0]
    assert result.status == "fail"
    assert result.failure_classification == "assertion_failure"
    assert "wrong-id" in (result.message or "")
    assert len(result.evidence) == 2


def test_codex_build_adapter_fails_closed_when_no_live_endpoint_is_available(
    tmp_path: Path,
) -> None:
    project = tmp_path / "project"
    project.mkdir()
    _write_project_contract(project)
    build_report = _build_report(project)

    class _BuildOnly:
        def build_project(self, project_path: str) -> BuildReport:
            assert project_path == str(project)
            return build_report

    run = IntegrationTestRunner(
        CodexBuildAdapter(_BuildOnly()),
        evidence_directory=tmp_path / "evidence",
    ).run(
        project,
        (
            ApiTestBinding(
                requirement_code="REQ-1",
                method="GET",
                path="/accounts",
                expected_statuses=(200,),
            ),
        ),
        run_id="no-endpoint",
    )

    assert run.status == "blocked"
    assert run.build_report == build_report
    assert "does not expose a live service endpoint" in (run.failure_reason or "")
    assert run.test_run.results[0].evidence


def test_unbound_approved_requirement_blocks_an_overstated_pass(
    tmp_path: Path,
) -> None:
    project = tmp_path / "project"
    project.mkdir()
    _write_project_contract(project, additional_requirement=True)
    server = ThreadingHTTPServer(("127.0.0.1", 0), _AccountHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        run = IntegrationTestRunner(
            _FakeBuildAdapter(
                _build_report(project),
                f"http://127.0.0.1:{server.server_port}",
            ),
            evidence_directory=tmp_path / "evidence",
        ).run(
            project,
            (
                ApiTestBinding(
                    requirement_code="REQ-1",
                    method="POST",
                    path="/accounts",
                    expected_statuses=(201,),
                    request_json={"name": "Example"},
                ),
            ),
            run_id="coverage-gap",
        )
    finally:
        server.shutdown()
        thread.join(timeout=2)
        server.server_close()

    assert run.status == "failed"
    assert any(
        result.test_case_id.startswith("integration:contract-coverage")
        and result.failure_classification == "assertion_failure"
        for result in run.test_run.results
    )
    assert any(warning.code == "api_bindings_missing" for warning in run.generation_warnings)


def test_built_service_rejects_non_loopback_endpoint(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="loopback"):
        BuiltService(_build_report(tmp_path), "https://example.com")
