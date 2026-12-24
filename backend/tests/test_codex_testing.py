import ast
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from app.codex.foundation import ArtefactInspector, ArtefactReport
from app.codex.testing import ApiTestBinding, TestingEngine


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


def _formal_spec() -> dict[str, Any]:
    return {
        "state_variables": [
            {"name": "balance", "type": "int"},
            {"name": "quota", "type": "int"},
        ],
        "operations": [
            {
                "name": "withdraw",
                "parameters": {"amount": "int"},
                "preconditions": ["amount > 0"],
                "postconditions": ["balance_prime == balance - amount"],
            }
        ],
        "invariants": ["balance >= 0", "quota >= 0"],
        "states": [
            {"id": "process"},
            {"id": "ready", "parent_id": "process", "initial": True},
            {"id": "completed", "parent_id": "process"},
            {"id": "unreachable"},
        ],
        "transitions": [
            {"id": "complete", "source": "ready", "target": "completed"},
            {"id": "unused", "source": "unreachable", "target": "completed"},
        ],
        "initial": "process",
        "eventually_properties": [],
    }


def _requirement() -> dict[str, Any]:
    return {
        "project_summary": "Account API requirements.",
        "functional_requirements": [
            {
                "requirement_code": "REQ-1",
                "title": "Create an account",
                "description": "A client can create an account.",
                "requirement_type": "functional",
                "priority": "high",
                "acceptance_criteria": ["A successful request returns an account id."],
            },
            {
                "requirement_code": "REQ-2",
                "title": "Read an account",
                "description": "A client can read an account.",
                "requirement_type": "functional",
                "priority": "medium",
                "acceptance_criteria": ["The account balance is returned."],
            },
        ],
    }


def _build_workspace(
    workspace: Path,
    *,
    formal_status: str = "approved",
    requirement_status: str = "approved",
) -> None:
    _write_json(
        workspace / "formal.json",
        {"artefact_status": formal_status, "content": _formal_spec()},
    )
    _write_json(
        workspace / "requirements.json",
        {"artefact_status": requirement_status, "content": _requirement()},
    )
    _write_json(
        workspace / "codex-artefacts.json",
        {
            "artefacts": [
                {"id": "formal-v1", "kind": "formal", "uri": "formal.json", "version": "1"},
                {
                    "id": "requirements-v1",
                    "kind": "requirement",
                    "uri": "requirements.json",
                    "version": "1",
                },
            ]
        },
    )


def _generate(workspace: Path, bindings: tuple[ApiTestBinding, ...] = ()):
    report = ArtefactInspector().inspect(workspace)
    return TestingEngine().generate(report, bindings)


def test_generates_contract_boundaries_and_hierarchical_transition_paths(
    tmp_path: Path,
) -> None:
    _build_workspace(tmp_path)

    report = _generate(
        tmp_path,
        (
            ApiTestBinding(
                requirement_code="REQ-1",
                method="POST",
                path="/accounts",
                expected_statuses=(201,),
                request_json={"name": "Example"},
                expected_json={"id": "account-1"},
            ),
        ),
    )

    contract = next(file for file in report.files if "formal_contracts" in file.path)
    state_machine = next(file for file in report.files if "state_machine" in file.path)
    api_tests = next(file for file in report.files if "api_requirements" in file.path)
    for generated in report.files:
        ast.parse(generated.content)
        assert "generated_unverified" in generated.content
        assert generated.source_artefacts
    assert "FORMAL INVARIANT VIOLATION" in contract.content
    assert "amount > 0" in contract.content
    assert "parameters': {'amount': 1}" in contract.content
    assert "FRAME CONDITION VIOLATION: operation withdraw changed quota" in contract.content
    assert "'expected_state': 'completed'" in state_machine.content
    assert "api_client.request" in api_tests.content
    assert "POST" in api_tests.content
    assert "/accounts" in api_tests.content
    assert "REQ-2" in api_tests.content
    assert any(warning.code == "api_bindings_missing" for warning in report.warnings)
    assert any(warning.code == "unreachable_transitions" for warning in report.warnings)
    assert any(warning.code == "formal_spec_not_verified" for warning in report.warnings)


def test_generated_formal_test_fails_loudly_on_invariant_violation(
    tmp_path: Path,
) -> None:
    _build_workspace(tmp_path)
    report = _generate(tmp_path)
    contract = next(
        file for file in report.files if "formal_contracts" in file.path
    )
    test_path = tmp_path / "generated" / "test_contracts.py"
    test_path.parent.mkdir(parents=True)
    test_path.write_text(contract.content, encoding="utf-8")
    (test_path.parent / "conftest.py").write_text(
        "import pytest\n"
        "\n"
        "class ViolatingTarget:\n"
        "    def invoke(self, operation, before, parameters):\n"
        "        return {'balance': -1, 'quota': before['quota']}\n"
        "\n"
        "@pytest.fixture\n"
        "def codex_contract_target():\n"
        "    return ViolatingTarget()\n",
        encoding="utf-8",
    )

    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", str(test_path)],
        capture_output=True,
        text=True,
        cwd=tmp_path,
        timeout=30,
        check=False,
    )

    assert result.returncode != 0
    assert "FORMAL INVARIANT VIOLATION" in result.stdout + result.stderr


def test_api_binding_is_explicit_and_unsafe_paths_are_rejected(tmp_path: Path) -> None:
    _build_workspace(tmp_path)

    report = _generate(
        tmp_path,
        (
            ApiTestBinding(
                requirement_code="REQ-1",
                method="POST",
                path="/accounts?admin=true",
                expected_statuses=(201,),
            ),
        ),
    )

    assert not any(file.path.endswith("test_api_requirements.py") for file in report.files)
    assert any(warning.code == "api_test_generation_failed" for warning in report.warnings)


@pytest.mark.parametrize("status", ["draft", "verified"])
def test_non_approved_formal_spec_is_not_used(tmp_path: Path, status: str) -> None:
    _build_workspace(tmp_path, formal_status=status)

    report = _generate(tmp_path)

    assert not any("formal_contracts" in file.path for file in report.files)
    assert not any("state_machine" in file.path for file in report.files)
    assert any(warning.code == "formal_spec_not_approved" for warning in report.warnings)


def test_missing_invalid_and_fabricated_inspection_inputs_are_reported(
    tmp_path: Path,
) -> None:
    missing_report = TestingEngine().generate(ArtefactInspector().inspect(tmp_path))
    assert not missing_report.files
    assert any(warning.code == "input_missing" for warning in missing_report.warnings)

    _write_json(
        tmp_path / "formal.json",
        {"artefact_status": "approved", "content": {"not": "a formal spec"}},
    )
    _write_json(
        tmp_path / "codex-artefacts.json",
        {"artefacts": [{"id": "broken", "kind": "formal", "uri": "formal.json"}]},
    )
    invalid_report = TestingEngine().generate(ArtefactInspector().inspect(tmp_path))
    assert not invalid_report.files
    assert any(warning.code == "input_invalid" for warning in invalid_report.warnings)

    fabricated = ArtefactReport(
        workspace_uri=str(tmp_path),
        present=(),
        missing=(),
        invalid=(),
    )
    with pytest.raises(ValueError, match="ArtefactInspector report"):
        TestingEngine().generate(fabricated)
