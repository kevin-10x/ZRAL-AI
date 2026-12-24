from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from ipaddress import ip_address
from typing import ContextManager, Generator, Protocol
from urllib.parse import urlsplit

from app.codex.build.dashboard import serialize_build_report
from app.codex.build.models import BuildReport


_SUCCESSFUL_BUILD_STATUSES = {"succeeded", "succeeded_with_waiver"}


@dataclass(frozen=True)
class BuiltService:
    build_report: BuildReport
    base_url: str

    def __post_init__(self) -> None:
        if self.build_report.status not in _SUCCESSFUL_BUILD_STATUSES:
            raise IntegrationBuildError(
                f"Build status '{self.build_report.status}' cannot be integration-tested.",
                build_report=self.build_report,
            )
        _validate_local_base_url(self.base_url)


class BuildProject(Protocol):
    def build_project(self, project_path: str) -> BuildReport: ...


class ServiceEndpointProvider(Protocol):
    def start(
        self,
        project_path: str,
        build_report: BuildReport,
    ) -> ContextManager[str]:
        """Start the exact successful build and yield its local HTTP base URL."""


class BuildServiceAdapter(Protocol):
    def build_and_serve(self, project_path: str) -> ContextManager[BuiltService]: ...


class IntegrationBuildError(RuntimeError):
    def __init__(
        self,
        message: str,
        *,
        build_report: BuildReport | None = None,
    ) -> None:
        super().__init__(message)
        self.build_report = build_report


class CodexBuildAdapter:
    """Adapt Codex build reports to a live local service endpoint.

    BuildEngine currently terminates its boot container after observing startup.
    A provider is therefore required to expose that exact verified build to the
    integration runner; without one this adapter fails closed.
    """

    def __init__(
        self,
        build_engine: BuildProject,
        endpoint_provider: ServiceEndpointProvider | None = None,
    ) -> None:
        self._build_engine = build_engine
        self._endpoint_provider = endpoint_provider

    @contextmanager
    def build_and_serve(
        self,
        project_path: str,
    ) -> Generator[BuiltService, None, None]:
        report = self._build_engine.build_project(project_path)
        if report.status not in _SUCCESSFUL_BUILD_STATUSES:
            raise IntegrationBuildError(
                report.failure_reason or f"Build finished with status {report.status}.",
                build_report=report,
            )
        if self._endpoint_provider is None:
            raise IntegrationBuildError(
                "The Codex build completed, but BuildEngine does not expose a live "
                "service endpoint. TODO: configure a ServiceEndpointProvider that "
                "starts this exact verified build before integration tests.",
                build_report=report,
            )

        with self._endpoint_provider.start(project_path, report) as base_url:
            try:
                service = BuiltService(report, base_url)
            except ValueError as error:
                raise IntegrationBuildError(
                    f"Endpoint provider returned an invalid local service URL: {error}",
                    build_report=report,
                ) from error
            yield service


def build_report_json(report: BuildReport) -> dict[str, object]:
    return serialize_build_report(report)


def _validate_local_base_url(base_url: str) -> None:
    parsed = urlsplit(base_url)
    if (
        parsed.scheme not in {"http", "https"}
        or parsed.hostname is None
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path not in ("", "/")
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("Integration base_url must be a local HTTP(S) origin.")
    hostname = parsed.hostname.lower()
    if hostname == "localhost":
        return
    try:
        address = ip_address(hostname)
    except ValueError as error:
        raise ValueError(
            "Integration tests may only target localhost or a loopback IP address."
        ) from error
    if not address.is_loopback:
        raise ValueError(
            "Integration tests may only target localhost or a loopback IP address."
        )
