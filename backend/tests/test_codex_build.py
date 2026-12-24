import json
import signal
from contextlib import contextmanager
from pathlib import Path
import subprocess
from typing import BinaryIO, Generator, Sequence

import pytest

from app.codex.analysis.engine import CommandResult, QualityGateEngine
from app.codex.analysis.models import HumanQualityOverride
from app.codex.build.dashboard import serialize_build_report
from app.codex.build.engine import BuildEngine
from app.codex.build.models import (
    BuildInputError,
    BuildPhase,
    BuildPhaseResult,
    BuildPhaseStatus,
)
from app.codex.build.sandbox import (
    DockerCliExecutor,
    DockerSandboxRunner,
    SandboxLimits,
    SandboxWorkspace,
    _DockerResult,
)


class FakeQualityToolRunner:
    def __init__(self, *, blocked: bool = False) -> None:
        self.blocked = blocked
        self.calls: list[tuple[str, ...]] = []
        self.working_directories: list[Path] = []

    def run(
        self,
        arguments: Sequence[str],
        *,
        cwd: Path,
        timeout: float,
    ) -> CommandResult:
        del timeout
        command = tuple(arguments)
        self.calls.append(command)
        self.working_directories.append(cwd)
        if command[0] == "eslint":
            output = (
                json.dumps(
                    [
                        {
                            "filePath": str(cwd / "src" / "app.js"),
                            "messages": [
                                {
                                    "severity": 2,
                                    "ruleId": "no-eval",
                                    "line": 1,
                                    "column": 1,
                                    "message": "Unexpected eval.",
                                }
                            ],
                        }
                    ]
                )
                if self.blocked
                else "[]"
            )
            return CommandResult(1 if self.blocked else 0, output, "")
        if command[0] == "semgrep":
            output = (
                json.dumps(
                    {
                        "results": [
                            {
                                "check_id": "zral.javascript.dynamic-eval",
                                "path": "src/app.js",
                                "start": {"line": 1},
                                "extra": {"message": "Avoid dynamic evaluation."},
                            }
                        ],
                        "errors": [],
                    }
                )
                if self.blocked
                else json.dumps({"results": [], "errors": []})
            )
            return CommandResult(1 if self.blocked else 0, output, "")
        raise AssertionError(f"Unexpected quality tool: {command[0]}")


class FakeSandbox:
    def __init__(
        self,
        *,
        build_status: BuildPhaseStatus = "passed",
        boot_status: BuildPhaseStatus | None = "booted",
        boot_logs: str = "",
    ) -> None:
        self.build_status = build_status
        self.boot_status = boot_status
        self.boot_logs = boot_logs
        self.calls: list[tuple[Path, tuple[str, ...], tuple[str, ...]]] = []

    @contextmanager
    def prepare_workspace(
        self, project_path: str | Path
    ) -> Generator[SandboxWorkspace, None, None]:
        yield SandboxWorkspace(
            root=Path(project_path),
            dependencies=(),
            warnings=(),
            content_hash="test-snapshot-hash",
        )

    def build_and_boot(
        self,
        workspace: SandboxWorkspace,
        *,
        build_command: tuple[str, ...],
        start_command: tuple[str, ...],
    ) -> tuple[BuildPhaseResult, BuildPhaseResult | None, tuple[str, ...]]:
        root = workspace.root
        self.calls.append((root, build_command, start_command))
        build = BuildPhaseResult(
            phase="build",
            status=self.build_status,
            command=build_command,
            exit_code=0 if self.build_status == "passed" else 1,
            logs="",
            logs_truncated=False,
            duration_ms=10,
            summary="build complete"
            if self.build_status == "passed"
            else "build failed",
        )
        if self.boot_status is None or self.build_status != "passed":
            return build, None, ()
        boot = BuildPhaseResult(
            phase="boot",
            status=self.boot_status,
            command=start_command,
            exit_code=None if self.boot_status == "booted" else 1,
            logs=self.boot_logs,
            logs_truncated=False,
            duration_ms=20,
            summary="boot observed"
            if self.boot_status == "booted"
            else "application exited before boot observation completed",
        )
        return build, boot, ()


class FakeDockerExecutor:
    def __init__(self) -> None:
        self.arguments: list[tuple[str, ...]] = []
        self.phases: list[str] = []
        self.snapshot_files: list[set[str]] = []

    def run_container(
        self,
        arguments: Sequence[str],
        *,
        phase: BuildPhase,
        timeout_seconds: float,
        observation_seconds: float,
        max_log_bytes: int,
    ) -> _DockerResult:
        del timeout_seconds, observation_seconds, max_log_bytes
        args = tuple(arguments)
        self.arguments.append(args)
        self.phases.append(phase)
        workspace_mount = args[args.index("--mount") + 1]
        snapshot_path = Path(workspace_mount.split(",")[1].removeprefix("src="))
        self.snapshot_files.append(
            {
                path.relative_to(snapshot_path).as_posix()
                for path in snapshot_path.rglob("*")
                if path.is_file()
            }
        )
        return _DockerResult(
            status="passed" if phase == "build" else "booted",
            exit_code=0 if phase == "build" else None,
            logs="",
            logs_truncated=False,
            duration_ms=5,
            summary="fake sandbox result",
        )


class HangingDockerProcess:
    def __init__(
        self,
        arguments: Sequence[str],
        *,
        stdout: BinaryIO,
        **kwargs: object,
    ) -> None:
        del arguments, kwargs
        self.stdout = stdout
        self.stdout.write(b"container output\n")
        self.stdout.flush()
        self.returncode: int | None = None

    def poll(self) -> int | None:
        return self.returncode

    def send_signal(self, received_signal: int) -> None:
        self.returncode = -received_signal

    def wait(self, timeout: float | None = None) -> int:
        del timeout
        if self.returncode is None:
            raise subprocess.TimeoutExpired("docker", 1)
        return self.returncode

    def kill(self) -> None:
        self.returncode = -signal.SIGKILL



def _create_project(path: Path) -> None:
    (path / "src").mkdir(parents=True)
    (path / "src" / "app.js").write_text("console.log('ready');\n", encoding="utf-8")
    (path / "node_modules").mkdir()
    (path / "package.json").write_text(
        json.dumps(
            {
                "scripts": {
                    "build": "node build.js",
                    "start": "node server.js",
                    "dev": "vite",
                }
            }
        ),
        encoding="utf-8",
    )


def _engine(
    *,
    blocked: bool = False,
    sandbox: FakeSandbox | None = None,
) -> tuple[BuildEngine, FakeQualityToolRunner, FakeSandbox]:
    tool_runner = FakeQualityToolRunner(blocked=blocked)
    fake_sandbox = sandbox or FakeSandbox()
    quality_gates = QualityGateEngine(runner=tool_runner)
    return BuildEngine(quality_gates, fake_sandbox), tool_runner, fake_sandbox


def test_quality_gates_block_sandbox_before_build_without_human_waiver(
    tmp_path: Path,
) -> None:
    _create_project(tmp_path)
    engine, runner, sandbox = _engine(blocked=True)

    report = engine.build_project(tmp_path)

    assert report.status == "blocked"
    assert report.build is None
    assert "eslint" in (report.failure_reason or "")
    assert len(runner.calls) == 2
    assert sandbox.calls == []


def test_explicit_human_waiver_is_recorded_and_allows_sandbox_execution(
    tmp_path: Path,
) -> None:
    _create_project(tmp_path)
    engine, _, sandbox = _engine(blocked=True)

    report = engine.build_project(
        tmp_path,
        human_override=HumanQualityOverride(
            reviewer_id="reviewer-17",
            reason="Approved for an isolated integration run.",
        ),
    )

    assert report.status == "succeeded_with_waiver"
    assert report.authorization is not None
    assert report.authorization.waived_gates == ("eslint", "semgrep")
    assert report.authorization.reviewer_id == "reviewer-17"
    assert sandbox.calls[0][1:] == (
        ("npm", "run", "build"),
        ("npm", "run", "start"),
    )


def test_runtime_invariant_failure_marks_build_failed_and_surfaces_dashboard_trace(
    tmp_path: Path,
) -> None:
    _create_project(tmp_path)
    sandbox = FakeSandbox(
        boot_logs=(
            "Error: Invariant 1 failed: balance >= 0\n"
            "    at assertInvariants (src/generated/formal-invariants.js:8:11)\n"
            "    at applyChange (src/service.js:21:3)\n"
        )
    )
    engine, _, _ = _engine(sandbox=sandbox)

    report = engine.build_project(tmp_path)

    dashboard_data = serialize_build_report(report)
    assert report.status == "failed"
    assert report.verified_snapshot_hash == "test-snapshot-hash"
    assert report.failure_reason is not None
    assert "invariant" in report.failure_reason.lower()
    assert report.invariant_traces[0].phase == "boot"
    assert report.invariant_traces[0].message.startswith("Error: Invariant 1 failed")
    assert len(report.invariant_traces[0].trace) == 3
    assert dashboard_data["invariant_traces"][0]["phase"] == "boot"
    assert "_engine_seal" not in str(dashboard_data)


def test_failed_build_does_not_attempt_boot(tmp_path: Path) -> None:
    _create_project(tmp_path)
    engine, _, sandbox = _engine(
        sandbox=FakeSandbox(build_status="failed", boot_status=None),
    )

    report = engine.build_project(tmp_path)

    assert report.status == "failed"
    assert report.build is not None
    assert report.build.status == "failed"
    assert report.boot is None
    assert sandbox.calls


def test_invalid_project_scripts_fail_before_running_quality_gates(
    tmp_path: Path,
) -> None:
    (tmp_path / "package.json").write_text('{"scripts": {"dev": "vite"}}')
    engine, runner, sandbox = _engine()

    report = engine.build_project(tmp_path)

    assert report.status == "failed"
    assert report.failure_reason == "package.json must define a 'build' script."
    assert runner.calls == []
    assert sandbox.calls == []


def test_docker_runner_uses_isolated_limits_and_secret_filtered_snapshot(
    tmp_path: Path,
) -> None:
    _create_project(tmp_path)
    (tmp_path / ".env").write_text("TOKEN=do-not-copy", encoding="utf-8")
    (tmp_path / ".env.example").write_text("TOKEN=", encoding="utf-8")
    (tmp_path / "private.pem").write_text("private-key", encoding="utf-8")
    (tmp_path / "config.json").write_text('{"application": true}', encoding="utf-8")
    (tmp_path / "node_modules" / "dependency.js").write_text(
        "module.exports = true;\n",
        encoding="utf-8",
    )
    executor = FakeDockerExecutor()
    runner = DockerSandboxRunner(
        SandboxLimits(
            memory_mb=512,
            cpus=1.5,
            pids_limit=32,
            build_timeout_seconds=20,
            boot_timeout_seconds=10,
            boot_observation_seconds=2,
            max_log_bytes=4096,
        ),
        executor=executor,
    )

    with runner.prepare_workspace(tmp_path) as workspace:
        assert len(workspace.content_hash) == 64
        build, boot, warnings = runner.build_and_boot(
            workspace,
            build_command=("npm", "run", "build"),
            start_command=("npm", "run", "start"),
        )

    assert build.status == "passed"
    assert boot is not None and boot.status == "booted"
    assert executor.phases == ["build", "boot"]
    assert all("--network=none" in arguments for arguments in executor.arguments)
    assert all("--pull=never" in arguments for arguments in executor.arguments)
    assert all("--read-only" in arguments for arguments in executor.arguments)
    assert all("--memory" in arguments for arguments in executor.arguments)
    assert all("--memory-swap" in arguments for arguments in executor.arguments)
    assert all("512m" in arguments for arguments in executor.arguments)
    assert all("1.5" in arguments for arguments in executor.arguments)
    assert all("32" in arguments for arguments in executor.arguments)
    assert all("--cap-drop=ALL" in arguments for arguments in executor.arguments)
    assert "node_modules/dependency.js" not in executor.snapshot_files[0]
    assert ".env" not in executor.snapshot_files[0]
    assert "private.pem" not in executor.snapshot_files[0]
    assert ".env.example" in executor.snapshot_files[0]
    assert "config.json" in executor.snapshot_files[0]
    assert any("excluded" in warning for warning in warnings)
    node_modules_mount = next(
        argument
        for argument in executor.arguments[0]
        if "dst=/workspace/node_modules" in argument
    )
    assert node_modules_mount.endswith(",readonly")


def test_quality_checks_and_containers_use_the_same_verified_snapshot(
    tmp_path: Path,
) -> None:
    _create_project(tmp_path)
    (tmp_path / ".env").write_text("TOKEN=excluded", encoding="utf-8")
    docker_executor = FakeDockerExecutor()
    sandbox = DockerSandboxRunner(executor=docker_executor)
    quality_runner = FakeQualityToolRunner()
    engine = BuildEngine(QualityGateEngine(runner=quality_runner), sandbox)

    report = engine.build_project(tmp_path)

    workspace_mounts = [
        next(
            argument
            for argument in args
            if argument.startswith("type=bind,src=")
            and argument.endswith(",dst=/workspace")
        )
        for args in docker_executor.arguments
    ]
    container_workspaces = {
        Path(mount.split(",")[1].removeprefix("src="))
        for mount in workspace_mounts
    }
    assert report.status == "succeeded"
    assert report.verified_snapshot_hash is not None
    assert len(container_workspaces) == 1
    assert set(quality_runner.working_directories) == container_workspaces
    assert not next(iter(container_workspaces)).exists()
    assert ".env" not in docker_executor.snapshot_files[0]
    assert serialize_build_report(report)["quality_report"]["project_path"] == str(
        tmp_path.resolve()
    )


def test_snapshot_rejects_symbolic_links(tmp_path: Path) -> None:
    _create_project(tmp_path)
    external_file = tmp_path.parent / "outside-secret.txt"
    external_file.write_text("outside workspace", encoding="utf-8")
    (tmp_path / "linked-file").symlink_to(external_file)
    runner = DockerSandboxRunner(executor=FakeDockerExecutor())

    with pytest.raises(BuildInputError, match="symbolic link"):
        with runner.prepare_workspace(tmp_path):
            pytest.fail("A symlinked workspace should not be prepared.")


def test_docker_executor_stops_timed_out_process_and_bounds_captured_logs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_popen(
        arguments: Sequence[str],
        *,
        stdout: BinaryIO,
        **kwargs: object,
    ) -> HangingDockerProcess:
        del kwargs
        assert arguments[0] == "docker"
        return HangingDockerProcess(arguments, stdout=stdout)

    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    output = Path(tmp_path / "docker-output")

    result = DockerCliExecutor().run_container(
        ("docker", "run", "--cidfile", str(output), "node"),
        phase="build",
        timeout_seconds=0.001,
        observation_seconds=0,
        max_log_bytes=1024,
    )

    assert result.status == "timed_out"
    assert "time limit" in result.summary
    assert "container output" in result.logs


def test_docker_executor_stops_run_when_log_limit_is_exceeded(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class NoisyDockerProcess(HangingDockerProcess):
        def __init__(
            self,
            arguments: Sequence[str],
            *,
            stdout: BinaryIO,
            **kwargs: object,
        ) -> None:
            super().__init__(arguments, stdout=stdout, **kwargs)
            stdout.seek(0)
            stdout.truncate()
            stdout.write(b"x" * 2048)
            stdout.flush()

    def fake_popen(
        arguments: Sequence[str],
        *,
        stdout: BinaryIO,
        **kwargs: object,
    ) -> NoisyDockerProcess:
        del kwargs
        return NoisyDockerProcess(arguments, stdout=stdout)

    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    result = DockerCliExecutor().run_container(
        ("docker", "run", "--cidfile", str(tmp_path / "docker-output"), "node"),
        phase="build",
        timeout_seconds=1,
        observation_seconds=0,
        max_log_bytes=1024,
    )

    assert result.status == "failed"
    assert result.logs_truncated
    assert "[middle of log truncated]" in result.logs
