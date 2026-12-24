from __future__ import annotations

import hashlib
import os
import re
import signal
import stat
import subprocess
import tempfile
import time
from contextlib import contextmanager
from dataclasses import dataclass
from math import isfinite
from pathlib import Path
from typing import BinaryIO, Generator, Protocol, Sequence

from app.codex.build.models import (
    BuildInputError,
    BuildPhase,
    BuildPhaseResult,
    DockerResultStatus,
)

_EXCLUDED_DIRECTORIES = {
    ".git",
    ".next",
    ".venv",
    ".aws",
    ".docker",
    ".ssh",
    "__pycache__",
    "coverage",
    "dist",
    "node_modules",
    "venv",
}
_SECRET_FILE_NAMES = {
    ".env",
    ".env.local",
    ".env.production",
    "id_rsa",
    "id_ed25519",
    ".npmrc",
    ".netrc",
    ".pypirc",
}
_CONTAINER_ID_PATTERN = re.compile(r"^[0-9a-f]{12,64}$")
_IMAGE_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/:@-]*$")
_MAX_PROJECT_FILES = 100_000
_MAX_PROJECT_ENTRIES = 250_000
_MAX_PROJECT_BYTES = 2 * 1024 * 1024 * 1024
_POLL_INTERVAL_SECONDS = 0.02


@dataclass(frozen=True)
class SandboxLimits:
    image: str = "node:22-bookworm-slim"
    memory_mb: int = 1024
    cpus: float = 1.0
    pids_limit: int = 128
    build_timeout_seconds: float = 180.0
    boot_timeout_seconds: float = 45.0
    boot_observation_seconds: float = 5.0
    max_log_bytes: int = 2 * 1024 * 1024

    def __post_init__(self) -> None:
        if not _IMAGE_PATTERN.fullmatch(self.image):
            raise ValueError("A valid pre-installed Docker image is required.")
        if self.memory_mb < 128:
            raise ValueError("memory_mb must be at least 128.")
        if not isfinite(self.cpus) or self.cpus <= 0:
            raise ValueError("cpus must be greater than zero.")
        if self.pids_limit < 1:
            raise ValueError("pids_limit must be at least 1.")
        if (
            not isfinite(self.build_timeout_seconds)
            or not isfinite(self.boot_timeout_seconds)
            or self.build_timeout_seconds <= 0
            or self.boot_timeout_seconds <= 0
        ):
            raise ValueError("Build and boot timeouts must be greater than zero.")
        if (
            not isfinite(self.boot_observation_seconds)
            or self.boot_observation_seconds <= 0
            or self.boot_observation_seconds >= self.boot_timeout_seconds
        ):
            raise ValueError(
                "The boot observation window must be positive and shorter than "
                "the boot timeout."
            )
        if self.max_log_bytes < 1024:
            raise ValueError("max_log_bytes must be at least 1024.")


@dataclass(frozen=True)
class SandboxWorkspace:
    root: Path
    dependencies: tuple[tuple[str, Path], ...]
    warnings: tuple[str, ...]
    content_hash: str


@dataclass(frozen=True)
class _DockerResult:
    status: DockerResultStatus
    exit_code: int | None
    logs: str
    logs_truncated: bool
    duration_ms: int
    summary: str


class DockerExecutor(Protocol):
    def run_container(
        self,
        arguments: Sequence[str],
        *,
        phase: BuildPhase,
        timeout_seconds: float,
        observation_seconds: float,
        max_log_bytes: int,
    ) -> _DockerResult: ...


class DockerCliExecutor:
    """Runs one Docker container, bounds output/time, and removes it afterward."""

    def run_container(
        self,
        arguments: Sequence[str],
        *,
        phase: BuildPhase,
        timeout_seconds: float,
        observation_seconds: float,
        max_log_bytes: int,
    ) -> _DockerResult:
        started = time.monotonic()
        cid_file = _cid_file_from_arguments(arguments)
        try:
            with tempfile.TemporaryFile() as output:
                process = subprocess.Popen(
                    tuple(arguments),
                    stdin=subprocess.DEVNULL,
                    stdout=output,
                    stderr=subprocess.STDOUT,
                    shell=False,
                    close_fds=True,
                )
                deadline = started + timeout_seconds
                container_started: float | None = None
                terminal_status: DockerResultStatus | None = None

                while process.poll() is None:
                    now = time.monotonic()
                    if cid_file.exists() and container_started is None:
                        container_started = now

                    output_size = os.fstat(output.fileno()).st_size
                    if output_size > max_log_bytes:
                        terminal_status = "failed"
                        self._stop_process(process, cid_file)
                        break
                    if now >= deadline:
                        terminal_status = "timed_out"
                        self._stop_process(process, cid_file)
                        break
                    if (
                        phase == "boot"
                        and container_started is not None
                        and now - container_started >= observation_seconds
                    ):
                        terminal_status = "booted"
                        self._stop_process(process, cid_file)
                        break
                    time.sleep(_POLL_INTERVAL_SECONDS)

                exit_code = process.poll()
                if exit_code is None:
                    try:
                        exit_code = process.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        exit_code = process.wait()

                logs, logs_truncated = _read_bounded_output(output, max_log_bytes)
                duration_ms = int((time.monotonic() - started) * 1000)
                if terminal_status is not None:
                    summaries = {
                        "failed": "Docker output exceeded the configured limit.",
                        "timed_out": f"{phase.capitalize()} exceeded its time limit.",
                        "booted": (
                            "Process stayed alive for the configured observation "
                            "window; application readiness was not probed."
                        ),
                    }
                    return _DockerResult(
                        status=terminal_status,
                        exit_code=exit_code,
                        logs=logs,
                        logs_truncated=logs_truncated,
                        duration_ms=duration_ms,
                        summary=summaries[terminal_status],
                    )

                status = (
                    "passed"
                    if phase == "build" and exit_code == 0
                    else "exited"
                    if phase == "boot" and exit_code == 0
                    else "failed"
                )
                summary = (
                    f"{phase.capitalize()} command exited with code {exit_code}."
                    if status in {"passed", "exited"}
                    else f"{phase.capitalize()} command failed with code {exit_code}."
                )
                return _DockerResult(
                    status=status,
                    exit_code=exit_code,
                    logs=logs,
                    logs_truncated=logs_truncated,
                    duration_ms=duration_ms,
                    summary=summary,
                )
        except FileNotFoundError:
            return _DockerResult(
                status="unavailable",
                exit_code=None,
                logs="",
                logs_truncated=False,
                duration_ms=int((time.monotonic() - started) * 1000),
                summary="Docker CLI is not installed or is not available on PATH.",
            )
        except OSError as error:
            return _DockerResult(
                status="error",
                exit_code=None,
                logs="",
                logs_truncated=False,
                duration_ms=int((time.monotonic() - started) * 1000),
                summary=f"Could not start Docker: {error}",
            )
        finally:
            self._remove_container(cid_file)

    @staticmethod
    def _stop_process(process: subprocess.Popen[bytes], cid_file: Path) -> None:
        container_id = _read_container_id(cid_file)
        if container_id is not None:
            _force_remove_container(container_id)
        if process.poll() is None:
            process.send_signal(signal.SIGTERM)
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()

    @staticmethod
    def _remove_container(cid_file: Path) -> None:
        container_id = _read_container_id(cid_file)
        if container_id is not None:
            _force_remove_container(container_id)


class DockerSandboxRunner:
    """Builds and boots package scripts in disposable, network-isolated containers."""

    def __init__(
        self,
        limits: SandboxLimits | None = None,
        executor: DockerExecutor | None = None,
    ) -> None:
        self._limits = limits or SandboxLimits()
        self._executor = executor or DockerCliExecutor()

    def build_and_boot(
        self,
        workspace: SandboxWorkspace,
        *,
        build_command: tuple[str, ...],
        start_command: tuple[str, ...],
    ) -> tuple[BuildPhaseResult, BuildPhaseResult | None, tuple[str, ...]]:
        build = self._run_phase(
            workspace,
            phase="build",
            command=build_command,
            timeout_seconds=self._limits.build_timeout_seconds,
            observation_seconds=0,
        )
        if build.status != "passed":
            return build, None, workspace.warnings

        boot = self._run_phase(
            workspace,
            phase="boot",
            command=start_command,
            timeout_seconds=self._limits.boot_timeout_seconds,
            observation_seconds=self._limits.boot_observation_seconds,
        )
        return build, boot, workspace.warnings

    @contextmanager
    def prepare_workspace(
        self, project_path: str | Path
    ) -> Generator[SandboxWorkspace, None, None]:
        project_root = Path(project_path).resolve(strict=True)
        if not project_root.is_dir():
            raise BuildInputError("Project path must refer to a directory.")
        with tempfile.TemporaryDirectory(prefix="zral-codex-build-") as temporary:
            workspace = _create_snapshot(
                project_root,
                Path(temporary) / "workspace",
            )
            yield workspace

    def _run_phase(
        self,
        snapshot: SandboxWorkspace,
        *,
        phase: BuildPhase,
        command: tuple[str, ...],
        timeout_seconds: float,
        observation_seconds: float,
    ) -> BuildPhaseResult:
        with tempfile.TemporaryDirectory(prefix="zral-codex-control-") as control:
            cid_file = Path(control) / "container.cid"
            arguments = self._docker_arguments(snapshot, command, cid_file)
            result = self._executor.run_container(
                arguments,
                phase=phase,
                timeout_seconds=timeout_seconds,
                observation_seconds=observation_seconds,
                max_log_bytes=self._limits.max_log_bytes,
            )
        return BuildPhaseResult(
            phase=phase,
            status=result.status,
            command=command,
            exit_code=result.exit_code,
            logs=result.logs,
            logs_truncated=result.logs_truncated,
            duration_ms=result.duration_ms,
            summary=result.summary,
        )

    def _docker_arguments(
        self,
        snapshot: SandboxWorkspace,
        command: tuple[str, ...],
        cid_file: Path,
    ) -> tuple[str, ...]:
        workspace_path = str(snapshot.root)
        if "," in workspace_path:
            raise BuildInputError("Docker bind-mount paths cannot contain commas.")
        arguments = [
            "docker",
            "run",
            "--pull=never",
            "--cidfile",
            str(cid_file),
            "--network=none",
            "--memory",
            f"{self._limits.memory_mb}m",
            "--memory-swap",
            f"{self._limits.memory_mb}m",
            "--cpus",
            str(self._limits.cpus),
            "--pids-limit",
            str(self._limits.pids_limit),
            "--read-only",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges:true",
            "--env=CI=true",
            "--env=NO_COLOR=1",
            "--env=HOME=/tmp",
            "--env=npm_config_cache=/tmp/npm-cache",
            "--env=TMPDIR=/tmp",
            "--tmpfs",
            "/tmp:rw,nosuid,size=64m",
            "--workdir=/workspace",
            "--mount",
            f"type=bind,src={workspace_path},dst=/workspace",
        ]
        if not hasattr(os, "getuid") or not hasattr(os, "getgid"):
            raise BuildInputError("The Docker sandbox requires POSIX user IDs.")
        if os.getuid() == 0:
            raise BuildInputError(
                "The Docker sandbox must run under a non-root service account."
            )
        arguments.extend(("--user", f"{os.getuid()}:{os.getgid()}"))
        for relative_path, dependency_path in snapshot.dependencies:
            destination = f"/workspace/{relative_path}"
            if "," in str(dependency_path) or "," in destination:
                raise BuildInputError(
                    "Docker bind-mount paths cannot contain commas."
                )
            arguments.extend(
                (
                    "--mount",
                    f"type=bind,src={dependency_path},dst={destination},readonly",
                )
            )
        arguments.extend((self._limits.image, *command))
        return tuple(arguments)


def _create_snapshot(project_root: Path, destination: Path) -> SandboxWorkspace:
    destination.mkdir(parents=True)
    dependencies: list[tuple[str, Path]] = []
    warnings: list[str] = []
    copied_files = 0
    copied_bytes = 0
    walked_entries = 0
    secret_files_excluded = False

    for current, directory_names, file_names in os.walk(
        project_root, topdown=True, followlinks=False
    ):
        current_path = Path(current)
        relative_directory = current_path.relative_to(project_root)
        walked_entries += len(directory_names) + len(file_names)
        if walked_entries > _MAX_PROJECT_ENTRIES:
            raise BuildInputError(
                f"Project snapshot exceeds {_MAX_PROJECT_ENTRIES} filesystem entries."
            )
        retained_directories: list[str] = []
        for name in directory_names:
            source = current_path / name
            if name in _EXCLUDED_DIRECTORIES:
                if name == "node_modules":
                    if source.is_symlink() or not source.is_dir():
                        raise BuildInputError(
                            f"Dependency directory {source} must be a real directory."
                        )
                    relative = (relative_directory / name).as_posix()
                    dependencies.append((relative, source))
                continue
            if source.is_symlink():
                raise BuildInputError(
                    f"Project contains unsupported symbolic link: {source}"
                )
            retained_directories.append(name)
        directory_names[:] = retained_directories

        target_directory = destination / relative_directory
        target_directory.mkdir(parents=True, exist_ok=True)
        for name in file_names:
            source = current_path / name
            if source.is_symlink():
                raise BuildInputError(
                    f"Project contains unsupported symbolic link: {source}"
                )
            if (
                name in _SECRET_FILE_NAMES
                or (name.startswith(".env.") and name != ".env.example")
                or source.suffix.lower() in {".pem", ".key", ".p12", ".pfx"}
            ):
                secret_files_excluded = True
                continue
            if not source.is_file():
                continue
            flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
            try:
                descriptor = os.open(source, flags)
            except OSError as error:
                raise BuildInputError(
                    f"Could not safely read project file {source}: {error}"
                ) from error
            with os.fdopen(descriptor, "rb") as source_file:
                file_stat = os.fstat(source_file.fileno())
                if not stat.S_ISREG(file_stat.st_mode):
                    raise BuildInputError(
                        f"Project input must be a regular file: {source}"
                    )
                size = file_stat.st_size
                copied_files += 1
                if copied_files > _MAX_PROJECT_FILES:
                    raise BuildInputError(
                        f"Project snapshot exceeds {_MAX_PROJECT_FILES} files."
                    )
                if copied_bytes + size > _MAX_PROJECT_BYTES:
                    raise BuildInputError(
                        "Project snapshot exceeds the 2 GiB source size limit."
                    )
                target = target_directory / name
                with target.open("wb") as target_file:
                    copied_size = 0
                    for block in iter(
                        lambda: source_file.read(1024 * 1024),
                        b"",
                    ):
                        copied_size += len(block)
                        if copied_bytes + copied_size > _MAX_PROJECT_BYTES:
                            raise BuildInputError(
                                "Project snapshot exceeds the 2 GiB source size limit."
                            )
                        target_file.write(block)
                    copied_bytes += copied_size
            target.chmod(stat.S_IMODE(file_stat.st_mode) | stat.S_IWUSR)

    for relative, _ in dependencies:
        (destination / relative).mkdir(parents=True, exist_ok=True)
    if secret_files_excluded:
        warnings.append(
            "Environment and private-key files were excluded from the build snapshot."
        )
    if not dependencies:
        warnings.append(
            "No node_modules directory was provided; dependency installation is "
            "not performed because sandbox networking is disabled."
        )
    if dependencies:
        warnings.append(
            "node_modules is mounted read-only and is not included in the "
            "verified workspace content hash."
        )
    return SandboxWorkspace(
        root=destination,
        dependencies=tuple(dependencies),
        warnings=tuple(warnings),
        content_hash=_hash_workspace(destination),
    )


def _hash_workspace(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        relative_path = path.relative_to(root).as_posix().encode("utf-8")
        digest.update(relative_path)
        digest.update(b"\0")
        with path.open("rb") as source_file:
            for block in iter(lambda: source_file.read(1024 * 1024), b""):
                digest.update(block)
    return digest.hexdigest()


def _cid_file_from_arguments(arguments: Sequence[str]) -> Path:
    try:
        index = arguments.index("--cidfile")
        return Path(arguments[index + 1])
    except (ValueError, IndexError) as error:
        raise ValueError("Docker arguments must include a --cidfile path.") from error


def _read_container_id(cid_file: Path) -> str | None:
    try:
        container_id = cid_file.read_text(encoding="ascii").strip()
    except (OSError, UnicodeError):
        return None
    return container_id if _CONTAINER_ID_PATTERN.fullmatch(container_id) else None


def _run_docker_control(arguments: Sequence[str]) -> bool:
    try:
        result = subprocess.run(
            tuple(arguments),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            shell=False,
            check=False,
            timeout=10,
        )
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def _force_remove_container(container_id: str) -> None:
    if _run_docker_control(("docker", "rm", "--force", container_id)):
        return
    _run_docker_control(("docker", "stop", "--time", "1", container_id))
    _run_docker_control(("docker", "rm", "--force", container_id))


def _read_bounded_output(
    output: BinaryIO, max_bytes: int
) -> tuple[str, bool]:
    size = os.fstat(output.fileno()).st_size
    truncated = size > max_bytes
    if not truncated:
        output.seek(0)
        content = output.read(max_bytes)
    else:
        head_size = max_bytes // 2
        tail_size = max_bytes - head_size
        output.seek(0)
        head = output.read(head_size)
        output.seek(-tail_size, os.SEEK_END)
        tail = output.read(tail_size)
        content = head + b"\n...[middle of log truncated]...\n" + tail
    return content.decode("utf-8", errors="replace"), truncated
