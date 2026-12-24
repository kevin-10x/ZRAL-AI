import json
import subprocess
import sys
from pathlib import Path
from typing import Sequence

import pytest

from app.codex.analysis import (
    BuildBlockedError,
    CommandResult,
    HumanQualityOverride,
    QualityGateEngine,
    QualityGateReport,
    SubprocessToolRunner,
    ToolOutputLimitExceeded,
    require_build_authorized,
)


class FakeToolRunner:
    def __init__(self, results: dict[str, CommandResult]) -> None:
        self.results = results
        self.calls: list[tuple[tuple[str, ...], Path, float]] = []
        self.semgrep_rules: str | None = None

    def run(
        self,
        arguments: Sequence[str],
        *,
        cwd: Path,
        timeout: float,
    ) -> CommandResult:
        command = tuple(arguments)
        self.calls.append((command, cwd, timeout))
        if command[0] == "semgrep":
            config_index = command.index("--config")
            self.semgrep_rules = Path(command[config_index + 1]).read_text(
                encoding="utf-8"
            )
        return self.results[Path(command[0]).name]


class MissingToolRunner:
    def run(
        self,
        arguments: Sequence[str],
        *,
        cwd: Path,
        timeout: float,
    ) -> CommandResult:
        del cwd, timeout
        raise FileNotFoundError(arguments[0])


class TimeoutToolRunner:
    def run(
        self,
        arguments: Sequence[str],
        *,
        cwd: Path,
        timeout: float,
    ) -> CommandResult:
        del cwd
        raise subprocess.TimeoutExpired(arguments, timeout)


def _project(path: Path) -> None:
    (path / "src").mkdir(parents=True)
    (path / "src" / "app.ts").write_text("export const value: number = 1;\n")
    (path / "index.js").write_text("console.log('ready');\n")
    (path / "tsconfig.json").write_text(
        json.dumps({"compilerOptions": {"strict": True}, "include": ["src"]}),
        encoding="utf-8",
    )
    (path / "node_modules").mkdir()
    (path / "node_modules" / "ignored.js").write_text("eval('ignored');\n")


def _passing_runner(project: Path) -> FakeToolRunner:
    return FakeToolRunner(
        {
            "eslint": CommandResult(
                0,
                json.dumps(
                    [{"filePath": str(project / "index.js"), "messages": []}]
                ),
                "",
            ),
            "tsc": CommandResult(0, "", ""),
            "semgrep": CommandResult(0, json.dumps({"results": [], "errors": []}), ""),
        }
    )


def test_runs_all_three_deterministic_gates_without_project_scripts(
    tmp_path: Path,
) -> None:
    _project(tmp_path)
    runner = _passing_runner(tmp_path)

    report = QualityGateEngine(runner=runner).run_quality_gates(tmp_path)

    assert report.status == "passed"
    assert report.build_allowed
    assert {finding.gate for finding in report.findings} == {
        "eslint",
        "typescript",
        "semgrep",
    }
    assert all(finding.status in {"passed", "not_applicable"} for finding in report.findings)
    assert len(runner.calls) == 3
    assert all("npm" not in command[0] for command, _, _ in runner.calls)
    assert all(cwd == tmp_path.resolve() for _, cwd, _ in runner.calls)
    assert runner.semgrep_rules is not None
    assert "zral.javascript.dynamic-eval" in runner.semgrep_rules
    assert "https://" not in runner.semgrep_rules
    authorization = require_build_authorized(report)
    assert authorization.allowed
    assert authorization.waived_gates == ()


def test_failed_gates_block_build_until_a_named_human_waives_them(
    tmp_path: Path,
) -> None:
    _project(tmp_path)
    runner = FakeToolRunner(
        {
            "eslint": CommandResult(
                1,
                json.dumps(
                    [
                        {
                            "filePath": str(tmp_path / "index.js"),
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
                ),
                "",
            ),
            "tsc": CommandResult(
                2,
                "src/app.ts(1,1): error TS2322: Type mismatch.",
                "",
            ),
            "semgrep": CommandResult(
                1,
                json.dumps(
                    {
                        "results": [
                            {
                                "check_id": "zral.javascript.dynamic-eval",
                                "path": "./index.js",
                                "start": {"line": 1},
                                "extra": {"message": "Avoid dynamic evaluation."},
                            }
                        ],
                        "errors": [],
                    }
                ),
                "",
            ),
        }
    )

    report = QualityGateEngine(runner=runner).run_quality_gates(tmp_path)

    assert report.status == "blocked"
    assert not report.build_allowed
    assert {finding.status for finding in report.findings} == {"failed"}
    with pytest.raises(BuildBlockedError) as error:
        require_build_authorized(report)
    assert set(error.value.blocked_gates) == {"eslint", "typescript", "semgrep"}
    authorization = require_build_authorized(
        report,
        HumanQualityOverride(
            reviewer_id="reviewer-7",
            reason="Approved the documented residual risk.",
        ),
    )
    assert authorization.allowed
    assert set(authorization.waived_gates) == {"eslint", "typescript", "semgrep"}
    assert authorization.reviewer_id == "reviewer-7"
    assert authorization.override_reason == "Approved the documented residual risk."


def test_typescript_without_a_project_config_is_checked_from_discovered_sources(
    tmp_path: Path,
) -> None:
    _project(tmp_path)
    (tmp_path / "tsconfig.json").unlink()
    runner = _passing_runner(tmp_path)

    report = QualityGateEngine(runner=runner).run_quality_gates(tmp_path)

    tsc_command = next(command for command, _, _ in runner.calls if command[0] == "tsc")
    assert "./src/app.ts" in tsc_command
    assert "--project" not in tsc_command
    assert next(item for item in report.findings if item.gate == "typescript").status == "passed"


def test_missing_or_timed_out_tools_fail_closed(tmp_path: Path) -> None:
    _project(tmp_path)

    unavailable = QualityGateEngine(runner=MissingToolRunner()).run_quality_gates(
        tmp_path
    )
    timed_out = QualityGateEngine(runner=TimeoutToolRunner()).run_quality_gates(
        tmp_path
    )

    assert unavailable.status == "blocked"
    assert {finding.status for finding in unavailable.findings} == {"unavailable"}
    assert timed_out.status == "blocked"
    assert {finding.status for finding in timed_out.findings} == {"timed_out"}
    with pytest.raises(BuildBlockedError):
        require_build_authorized(unavailable)
    with pytest.raises(ValueError, match="reviewer_id"):
        require_build_authorized(
            unavailable,
            HumanQualityOverride(reviewer_id=" ", reason="Override"),
        )


def test_empty_source_tree_and_invalid_project_path_cannot_authorize_build(
    tmp_path: Path,
) -> None:
    empty_report = QualityGateEngine().run_quality_gates(tmp_path)

    assert empty_report.status == "blocked"
    assert not empty_report.build_allowed
    with pytest.raises(BuildBlockedError):
        require_build_authorized(empty_report)
    with pytest.raises(ValueError, match="could not be resolved"):
        QualityGateEngine().run_quality_gates(tmp_path / "missing")


def test_fabricated_report_cannot_authorize_a_build(tmp_path: Path) -> None:
    fabricated = QualityGateReport(
        project_path=str(tmp_path),
        status="passed",
        findings=(),
        started_at="",
        completed_at="",
    )

    with pytest.raises(ValueError, match="QualityGateEngine"):
        require_build_authorized(fabricated)


def test_subprocess_runner_is_shell_free_and_bounds_tool_output(tmp_path: Path) -> None:
    runner = SubprocessToolRunner()

    result = runner.run(
        [sys.executable, "-c", "print('safe')"],
        cwd=tmp_path,
        timeout=5,
    )

    assert result.returncode == 0
    assert result.stdout == "safe\n"
    with pytest.raises(subprocess.TimeoutExpired):
        runner.run(
            [sys.executable, "-c", "import time; time.sleep(5)"],
            cwd=tmp_path,
            timeout=0.05,
        )
    with pytest.raises(ToolOutputLimitExceeded):
        runner.run(
            [sys.executable, "-c", "print('x' * (3 * 1024 * 1024))"],
            cwd=tmp_path,
            timeout=5,
        )

