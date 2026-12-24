from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from math import ceil, isfinite
from pathlib import Path
from typing import Any, TextIO
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from app.codex.build.dashboard import serialize_build_report
from app.codex.testing import ApiTestBinding
from app.qa.foundation.models import Evidence
from app.qa.integration import BuildServiceAdapter, BuiltService, IntegrationBuildError
from app.qa.perf.models import (
    CapacityReport,
    PerformanceRunReport,
    PerformanceRunStatus,
    PerformanceStageResult,
)

_RUN_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_MAX_CONCURRENCY = 100
_MAX_LEVELS = 10
_MAX_DURATION_PER_LEVEL_SECONDS = 60.0
_MAX_TOTAL_PROFILE_SECONDS = 300.0
_MAX_TOTAL_REQUESTS = 100_000
_MAX_RESPONSE_BYTES = 10 * 1024 * 1024
_ALLOWED_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE"}


@dataclass(frozen=True)
class PerformanceTestProfile:
    concurrency_levels: tuple[int, ...] = (1, 5, 10, 20)
    duration_seconds_per_level: float = 5.0
    request_timeout_seconds: float = 5.0
    max_p95_latency_ms: float = 1000.0
    max_error_rate: float = 0.01
    max_requests: int = 50_000
    max_response_bytes: int = 256 * 1024

    def __post_init__(self) -> None:
        levels = self.concurrency_levels
        if (
            not levels
            or len(levels) > _MAX_LEVELS
            or any(
                not isinstance(level, int)
                or isinstance(level, bool)
                or level < 1
                or level > _MAX_CONCURRENCY
                for level in levels
            )
            or tuple(sorted(set(levels))) != levels
        ):
            raise ValueError(
                f"concurrency_levels must be strictly increasing values from 1 to "
                f"{_MAX_CONCURRENCY}, with at most {_MAX_LEVELS} levels."
            )
        if (
            not isfinite(self.duration_seconds_per_level)
            or self.duration_seconds_per_level <= 0
            or self.duration_seconds_per_level > _MAX_DURATION_PER_LEVEL_SECONDS
            or self.duration_seconds_per_level * len(levels)
            > _MAX_TOTAL_PROFILE_SECONDS
        ):
            raise ValueError(
                "The per-level duration must be positive and the total profile "
                f"duration cannot exceed {_MAX_TOTAL_PROFILE_SECONDS} seconds."
            )
        if (
            not isfinite(self.request_timeout_seconds)
            or self.request_timeout_seconds <= 0
            or self.request_timeout_seconds > 60
        ):
            raise ValueError("request_timeout_seconds must be between 0 and 60.")
        if (
            not isfinite(self.max_p95_latency_ms)
            or self.max_p95_latency_ms <= 0
        ):
            raise ValueError("max_p95_latency_ms must be greater than zero.")
        if (
            not isfinite(self.max_error_rate)
            or self.max_error_rate < 0
            or self.max_error_rate > 1
        ):
            raise ValueError("max_error_rate must be between 0 and 1.")
        if (
            not isinstance(self.max_requests, int)
            or isinstance(self.max_requests, bool)
            or self.max_requests < 1
            or self.max_requests > _MAX_TOTAL_REQUESTS
        ):
            raise ValueError(
                f"max_requests must be between 1 and {_MAX_TOTAL_REQUESTS}."
            )
        if (
            not isinstance(self.max_response_bytes, int)
            or isinstance(self.max_response_bytes, bool)
            or self.max_response_bytes < 1024
            or self.max_response_bytes > _MAX_RESPONSE_BYTES
        ):
            raise ValueError(
                f"max_response_bytes must be between 1024 and {_MAX_RESPONSE_BYTES}."
            )


class _NoRedirectHandler(HTTPRedirectHandler):
    def redirect_request(
        self,
        request: Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        new_url: str,
    ) -> None:
        del request, fp, code, msg, headers, new_url
        return None


class PerformanceTestRunner:
    """Run a bounded concurrency ramp against a built local service."""

    def __init__(
        self,
        build_adapter: BuildServiceAdapter,
        *,
        profile: PerformanceTestProfile | None = None,
        evidence_directory: str | Path | None = None,
    ) -> None:
        self._build_adapter = build_adapter
        self._profile = profile or PerformanceTestProfile()
        self._evidence_directory = (
            Path(evidence_directory)
            if evidence_directory is not None
            else Path(tempfile.gettempdir())
            / f"zral-qa-performance-{_current_uid()}"
        )
        self._http = build_opener(_NoRedirectHandler())

    def run(
        self,
        project_path: str | Path,
        binding: ApiTestBinding,
        *,
        run_id: str | None = None,
    ) -> PerformanceRunReport:
        run_id = run_id or str(uuid.uuid4())
        if not _RUN_ID_PATTERN.fullmatch(run_id):
            raise ValueError("run_id must be a safe path component.")
        project_root = Path(project_path).resolve(strict=True)
        if not project_root.is_dir():
            raise ValueError("project_path must refer to a directory.")
        _validate_binding(binding)
        run_directory = self._create_run_directory(run_id)
        started = datetime.now(UTC)

        try:
            with self._build_adapter.build_and_serve(str(project_root)) as service:
                return self._run_profile(
                    service,
                    binding,
                    run_id=run_id,
                    project_root=project_root,
                    run_directory=run_directory,
                    started=started,
                )
        except IntegrationBuildError as error:
            build_report = error.build_report
            evidence = (
                _write_evidence(
                    run_directory / "build-report.json",
                    serialize_build_report(build_report),
                    producer="codex-build",
                )
                if build_report is not None
                else _write_evidence(
                    run_directory / "build-error.json",
                    {"error": str(error)},
                    producer="codex-build-adapter",
                )
            )
            return PerformanceRunReport(
                run_id=run_id,
                status="blocked",
                build_report=build_report,
                stages=(),
                capacity_report=None,
                started_at=started.isoformat(),
                completed_at=datetime.now(UTC).isoformat(),
                evidence=(evidence,),
                failure_reason=str(error),
            )

    def _run_profile(
        self,
        service: BuiltService,
        binding: ApiTestBinding,
        *,
        run_id: str,
        project_root: Path,
        run_directory: Path,
        started: datetime,
    ) -> PerformanceRunReport:
        build_evidence = _write_evidence(
            run_directory / "build-report.json",
            serialize_build_report(service.build_report),
            producer="codex-build",
        )
        samples_path = run_directory / "request-samples.jsonl"
        request_counter = _RequestCounter(self._profile.max_requests)
        stage_results: list[PerformanceStageResult] = []
        sample_evidence: Evidence

        with samples_path.open("w", encoding="utf-8") as samples:
            for index, concurrency in enumerate(
                self._profile.concurrency_levels,
                start=1,
            ):
                stage = self._run_stage(
                    service,
                    binding,
                    concurrency,
                    index,
                    samples,
                    request_counter,
                )
                stage_results.append(stage)
                if request_counter.limit_reached or stage.degraded or not stage.request_count:
                    break

        sample_evidence = _file_evidence(samples_path, "zral-performance-runner")
        stage_results = [
            PerformanceStageResult(
                **{
                    **asdict(stage),
                    "evidence": (*stage.evidence, sample_evidence),
                }
            )
            for stage in stage_results
        ]
        degraded_stage = next((stage for stage in stage_results if stage.degraded), None)
        stable_stages: list[PerformanceStageResult] = []
        for stage in stage_results:
            if stage.degraded:
                break
            if stage.request_count > 0:
                stable_stages.append(stage)
        if degraded_stage is None:
            no_traffic_stage = next(
                (stage for stage in stage_results if stage.request_count == 0),
                None,
            )
            status: PerformanceRunStatus = (
                "incomplete"
                if request_counter.limit_reached or no_traffic_stage is not None
                else "within_capacity"
            )
            if no_traffic_stage is not None:
                conclusion = (
                    "Capacity is inconclusive: no requests completed at "
                    f"{no_traffic_stage.concurrency} concurrent workers."
                )
            else:
                conclusion = (
                    f"No degradation observed through {stage_results[-1].concurrency} "
                    "concurrent requests; this is the tested ceiling, not a claim "
                    "about higher loads."
                )
        else:
            status = "degraded"
            conclusion = (
                f"Degradation first observed at {degraded_stage.concurrency} "
                f"concurrent requests ({degraded_stage.throughput_rps:.2f} requests/s)."
            )
        if request_counter.limit_reached:
            conclusion += (
                f" Profile stopped at the configured {self._profile.max_requests}-"
                "request safety limit."
            )

        metrics_path = run_directory / "metrics.json"
        metrics_evidence = _write_evidence(
            metrics_path,
            {
                "run_id": run_id,
                "project_path_hash": hashlib.sha256(
                    str(project_root).encode()
                ).hexdigest(),
                "build_report_id": service.build_report.id,
                "request": {
                    "method": binding.method.upper(),
                    "path": binding.path,
                    "expected_statuses": list(binding.expected_statuses),
                },
                "profile": asdict(self._profile),
                "stages": [_stage_data(stage) for stage in stage_results],
                "capacity": {
                    "tested_concurrency_levels": [
                        stage.concurrency for stage in stage_results
                    ],
                    "degraded_at_concurrency": (
                        degraded_stage.concurrency if degraded_stage else None
                    ),
                    "degraded_at_throughput_rps": (
                        degraded_stage.throughput_rps if degraded_stage else None
                    ),
                    "max_stable_concurrency": (
                        stable_stages[-1].concurrency if stable_stages else None
                    ),
                    "max_stable_throughput_rps": (
                        stable_stages[-1].throughput_rps if stable_stages else None
                    ),
                    "request_limit_reached": request_counter.limit_reached,
                    "conclusion": conclusion,
                },
            },
            producer="zral-performance-runner",
        )
        capacity_report = CapacityReport(
            tested_concurrency_levels=tuple(
                stage.concurrency for stage in stage_results
            ),
            degraded_at_concurrency=(
                degraded_stage.concurrency if degraded_stage else None
            ),
            degraded_at_throughput_rps=(
                degraded_stage.throughput_rps if degraded_stage else None
            ),
            max_stable_concurrency=(
                stable_stages[-1].concurrency if stable_stages else None
            ),
            max_stable_throughput_rps=(
                stable_stages[-1].throughput_rps if stable_stages else None
            ),
            max_p95_latency_ms=self._profile.max_p95_latency_ms,
            max_error_rate=self._profile.max_error_rate,
            request_limit_reached=request_counter.limit_reached,
            conclusion=conclusion,
            evidence=(metrics_evidence, sample_evidence),
        )
        return PerformanceRunReport(
            run_id=run_id,
            status=status,
            build_report=service.build_report,
            stages=tuple(stage_results),
            capacity_report=capacity_report,
            started_at=started.isoformat(),
            completed_at=datetime.now(UTC).isoformat(),
            evidence=(build_evidence, metrics_evidence, sample_evidence),
        )

    def _run_stage(
        self,
        service: BuiltService,
        binding: ApiTestBinding,
        concurrency: int,
        stage_number: int,
        sample_file: TextIO,
        request_counter: _RequestCounter,
    ) -> PerformanceStageResult:
        latencies: list[float] = []
        successful = 0
        failures = 0
        lock = threading.Lock()
        start_event = threading.Event()

        def worker(worker_id: int) -> None:
            nonlocal successful, failures
            start_event.wait()
            while time.monotonic() < deadline:
                if not request_counter.reserve():
                    return
                request_started = time.monotonic()
                status_code, error = self._send_request(service, binding)
                latency_ms = (time.monotonic() - request_started) * 1000
                passed = error is None and status_code in binding.expected_statuses
                sample = {
                    "stage": stage_number,
                    "concurrency": concurrency,
                    "worker": worker_id,
                    "latency_ms": round(latency_ms, 3),
                    "status_code": status_code,
                    "success": passed,
                    "error": error,
                }
                with lock:
                    latencies.append(latency_ms)
                    if passed:
                        successful += 1
                    else:
                        failures += 1
                    sample_file.write(json.dumps(sample, separators=(",", ":")) + "\n")
                if request_counter.limit_reached:
                    return

        stage_start = time.monotonic()
        deadline = stage_start + self._profile.duration_seconds_per_level
        with ThreadPoolExecutor(max_workers=concurrency) as executor:
            futures = [
                executor.submit(worker, worker_id)
                for worker_id in range(concurrency)
            ]
            start_event.set()
            for future in futures:
                future.result()
        actual_duration = max(time.monotonic() - stage_start, 0.001)
        request_count = successful + failures
        error_rate = failures / request_count if request_count else 0.0
        throughput = request_count / actual_duration
        percentiles = _latency_percentiles(latencies)
        reasons: list[str] = []
        if percentiles[1] is not None and percentiles[1] > self._profile.max_p95_latency_ms:
            reasons.append(
                f"p95 latency {percentiles[1]:.2f} ms exceeded "
                f"{self._profile.max_p95_latency_ms:.2f} ms"
            )
        if error_rate > self._profile.max_error_rate:
            reasons.append(
                f"error rate {error_rate:.2%} exceeded "
                f"{self._profile.max_error_rate:.2%}"
            )
        stage_evidence = _write_evidence(
            Path(sample_file.name).parent / f"stage-{stage_number:02d}.json",
            {
                "concurrency": concurrency,
                "duration_seconds": actual_duration,
                "request_count": request_count,
                "successful_requests": successful,
                "error_count": failures,
                "throughput_rps": throughput,
                "error_rate": error_rate,
                "p50_latency_ms": percentiles[0],
                "p95_latency_ms": percentiles[1],
                "p99_latency_ms": percentiles[2],
                "degradation_reasons": reasons,
            },
            producer="zral-performance-runner",
        )
        return PerformanceStageResult(
            concurrency=concurrency,
            duration_seconds=actual_duration,
            request_count=request_count,
            successful_requests=successful,
            error_count=failures,
            throughput_rps=throughput,
            error_rate=error_rate,
            p50_latency_ms=percentiles[0],
            p95_latency_ms=percentiles[1],
            p99_latency_ms=percentiles[2],
            degraded=bool(reasons),
            degradation_reasons=tuple(reasons),
            evidence=(stage_evidence,),
        )

    def _send_request(
        self,
        service: BuiltService,
        binding: ApiTestBinding,
    ) -> tuple[int | None, str | None]:
        query = urlencode(binding.query_params or {}, doseq=True)
        url = f"{service.base_url.rstrip('/')}{binding.path}"
        if query:
            url = f"{url}?{query}"
        body = (
            json.dumps(
                binding.request_json,
                separators=(",", ":"),
                allow_nan=False,
            ).encode("utf-8")
            if binding.request_json is not None
            else None
        )
        headers = {"Accept": "application/json"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        request = Request(
            url,
            data=body,
            headers=headers,
            method=binding.method.upper(),
        )
        try:
            try:
                response = self._http.open(
                    request,
                    timeout=self._profile.request_timeout_seconds,
                )
            except HTTPError as error:
                response = error
            with closing(response):
                response_body = response.read(self._profile.max_response_bytes + 1)
                status_code = response.status
            if len(response_body) > self._profile.max_response_bytes:
                return status_code, "response exceeded configured byte limit"
            return status_code, None
        except (OSError, TimeoutError, URLError, ValueError, UnicodeError) as error:
            return None, f"{type(error).__name__}: {str(error)[:512]}"

    def _create_run_directory(self, run_id: str) -> Path:
        self._evidence_directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        run_directory = self._evidence_directory / run_id
        run_directory.mkdir(mode=0o700)
        return run_directory


class _RequestCounter:
    def __init__(self, maximum: int) -> None:
        self.maximum = maximum
        self.started = 0
        self._lock = threading.Lock()

    def reserve(self) -> bool:
        with self._lock:
            if self.started >= self.maximum:
                return False
            self.started += 1
            return True

    @property
    def limit_reached(self) -> bool:
        with self._lock:
            return self.started >= self.maximum


def _validate_binding(binding: ApiTestBinding) -> None:
    if binding.method.upper() not in _ALLOWED_METHODS:
        raise ValueError(f"Unsupported performance-test method: {binding.method}")
    path = binding.path
    if (
        not path.startswith("/")
        or path.startswith("//")
        or "\\" in path
        or "?" in path
        or "#" in path
        or any(ord(character) < 32 for character in path)
        or any(segment == ".." for segment in path.split("/"))
    ):
        raise ValueError("Performance-test path must be a safe relative URL path.")
    if (
        not binding.expected_statuses
        or any(
            not isinstance(status, int)
            or isinstance(status, bool)
            or not 100 <= status <= 599
            for status in binding.expected_statuses
        )
    ):
        raise ValueError("Performance test requires valid expected status codes.")
    try:
        json.dumps(
            {
                "request_json": binding.request_json,
                "query_params": binding.query_params,
            },
            allow_nan=False,
        )
    except (TypeError, ValueError) as error:
        raise ValueError("Performance-test inputs must be JSON-compatible.") from error


def _latency_percentiles(
    latencies: list[float],
) -> tuple[float | None, float | None, float | None]:
    if not latencies:
        return None, None, None
    ordered = sorted(latencies)

    def percentile(value: float) -> float:
        rank = max(1, ceil(value * len(ordered)))
        return round(ordered[rank - 1], 3)

    return percentile(0.50), percentile(0.95), percentile(0.99)


def _stage_data(stage: PerformanceStageResult) -> dict[str, Any]:
    data = asdict(stage)
    data["evidence"] = [
        {
            "evidence_id": item.evidence_id,
            "kind": item.kind,
            "uri": item.uri,
            "content_hash": item.content_hash,
        }
        for item in stage.evidence
    ]
    return data


def _write_evidence(path: Path, value: Any, *, producer: str) -> Evidence:
    content = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    path.write_bytes(content)
    return _file_evidence(path, producer)


def _file_evidence(path: Path, producer: str) -> Evidence:
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return Evidence(
        evidence_id=f"sha256:{digest}",
        kind="trace",
        uri=path.resolve().as_uri(),
        producer=producer,
        content_hash=digest,
    )


def _current_uid() -> str:
    return str(os.getuid()) if hasattr(os, "getuid") else "default"
