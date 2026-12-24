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
from app.qa.integration import BuiltService
from app.qa.perf import PerformanceTestProfile, PerformanceTestRunner


class _PerformanceHandler(BaseHTTPRequestHandler):
    status_code = 200

    def do_GET(self) -> None:
        body = b'{"ok":true}'
        self.send_response(self.status_code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        del format, args


def _build_report(project: Path) -> BuildReport:
    now = datetime.now(UTC).isoformat()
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
    return BuildReport(
        id="build-performance",
        project_path=str(project),
        verified_snapshot_hash="b" * 64,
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


class _BuildAdapter:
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


def _run(
    tmp_path: Path,
    project: Path,
    server: ThreadingHTTPServer,
    profile: PerformanceTestProfile,
    run_id: str,
):
    return PerformanceTestRunner(
        _BuildAdapter(
            _build_report(project),
            f"http://127.0.0.1:{server.server_port}",
        ),
        profile=profile,
        evidence_directory=tmp_path / "evidence",
    ).run(
        project,
        ApiTestBinding(
            requirement_code="REQ-LOAD",
            method="GET",
            path="/health",
            expected_statuses=(200,),
        ),
        run_id=run_id,
    )


def test_load_ramp_records_latency_throughput_errors_and_evidence(
    tmp_path: Path,
) -> None:
    project = tmp_path / "project"
    project.mkdir()
    _PerformanceHandler.status_code = 200
    server = ThreadingHTTPServer(("127.0.0.1", 0), _PerformanceHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        report = _run(
            tmp_path,
            project,
            server,
            PerformanceTestProfile(
                concurrency_levels=(1, 2),
                duration_seconds_per_level=0.15,
                request_timeout_seconds=1,
                max_p95_latency_ms=1000,
                max_error_rate=0,
            ),
            "healthy-load",
        )
    finally:
        server.shutdown()
        thread.join(timeout=2)
        server.server_close()

    assert report.status == "within_capacity"
    assert report.capacity_report is not None
    assert report.capacity_report.tested_concurrency_levels == (1, 2)
    assert report.capacity_report.degraded_at_concurrency is None
    assert len(report.stages) == 2
    for stage in report.stages:
        assert stage.request_count > 0
        assert stage.successful_requests == stage.request_count
        assert stage.error_rate == 0
        assert stage.throughput_rps > 0
        assert stage.p50_latency_ms is not None
        assert stage.p95_latency_ms is not None
        assert stage.p99_latency_ms is not None
        assert stage.evidence

    metrics_evidence = next(
        item for item in report.evidence if item.uri.endswith("metrics.json")
    )
    metrics = json.loads(Path(metrics_evidence.uri.removeprefix("file://")).read_text())
    assert metrics["stages"][0]["p95_latency_ms"] is not None
    sample_evidence = next(
        item for item in report.evidence if item.uri.endswith("request-samples.jsonl")
    )
    samples = Path(sample_evidence.uri.removeprefix("file://")).read_text().splitlines()
    assert len(samples) == sum(stage.request_count for stage in report.stages)


def test_capacity_report_identifies_first_error_rate_degradation(
    tmp_path: Path,
) -> None:
    project = tmp_path / "project"
    project.mkdir()
    _PerformanceHandler.status_code = 503
    server = ThreadingHTTPServer(("127.0.0.1", 0), _PerformanceHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        report = _run(
            tmp_path,
            project,
            server,
            PerformanceTestProfile(
                concurrency_levels=(1, 2),
                duration_seconds_per_level=0.1,
                request_timeout_seconds=1,
                max_error_rate=0,
            ),
            "degraded-load",
        )
    finally:
        server.shutdown()
        thread.join(timeout=2)
        server.server_close()

    assert report.status == "degraded"
    assert report.capacity_report is not None
    assert report.capacity_report.degraded_at_concurrency == 1
    assert report.capacity_report.max_stable_concurrency is None
    assert report.stages[0].error_rate == 1
    assert "error rate" in report.stages[0].degradation_reasons[0]


def test_request_cap_stops_ramp_and_marks_capacity_incomplete(
    tmp_path: Path,
) -> None:
    project = tmp_path / "project"
    project.mkdir()
    _PerformanceHandler.status_code = 200
    server = ThreadingHTTPServer(("127.0.0.1", 0), _PerformanceHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        report = _run(
            tmp_path,
            project,
            server,
            PerformanceTestProfile(
                concurrency_levels=(1, 2),
                duration_seconds_per_level=0.1,
                request_timeout_seconds=1,
                max_requests=1,
            ),
            "bounded-load",
        )
    finally:
        server.shutdown()
        thread.join(timeout=2)
        server.server_close()

    assert report.status == "incomplete"
    assert report.capacity_report is not None
    assert report.capacity_report.request_limit_reached
    assert report.capacity_report.tested_concurrency_levels == (1,)
    assert report.stages[0].request_count == 1


@pytest.mark.parametrize(
    "values",
    [
        {"concurrency_levels": (0,)},
        {"concurrency_levels": (2, 1)},
        {"duration_seconds_per_level": 61},
        {"max_error_rate": 1.1},
    ],
)
def test_profile_rejects_unsafe_or_invalid_limits(values: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        PerformanceTestProfile(**values)
