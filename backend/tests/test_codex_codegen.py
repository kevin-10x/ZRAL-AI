import hashlib
import json

import pytest

from app.codex.codegen import CodegenEngine
from app.codex.foundation import (
    ArtefactInspector,
    ArtefactReport,
    CodegenInput,
)


def _write_json(path, value) -> bytes:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(value, separators=(",", ":")).encode()
    path.write_bytes(raw)
    return raw


def _formal_spec() -> dict:
    return {
        "state_variables": [{"name": "balance", "type": "int"}],
        "operations": [],
        "invariants": ["balance >= 0"],
        "states": [{"id": "ready"}, {"id": "finished"}],
        "transitions": [
            {"id": "finish", "source": "ready", "target": "finished"}
        ],
        "initial": "ready",
        "eventually_properties": [],
    }


def _architecture() -> dict:
    empty_area = {"approach": "Defined for the test project.", "technologies": []}
    return {
        "architecture_name": "Test architecture",
        "summary": "Architecture fixture.",
        "architecture_pattern": "layered",
        "pattern_rationale": "Small test fixture.",
        "frontend": empty_area,
        "backend": empty_area,
        "database": empty_area,
        "system_actors": [],
        "functional_requirements_analysis": [],
        "non_functional_requirements_analysis": [],
        "integrations": [],
        "components": [
            {
                "identifier": "api",
                "name": "API",
                "type": "service",
                "description": "Test API",
                "responsibility": "Serve test requests",
            }
        ],
        "interfaces": [],
        "data_flows": [],
        "security_design": [],
        "scalability_design": [],
        "deployment_design": empty_area,
        "assumptions": [],
        "technical_risks": [],
        "unresolved_decisions": [],
        "requirement_traceability": [],
    }


def _screen_spec() -> dict:
    return {
        "metadata": {"screen_type": "dashboard", "platform": "web"},
        "viewport": {"width": 1280, "height": 800, "unit": "px", "orientation": "any"},
        "screen_key": "overview",
        "purpose": "Show account balance",
        "component_references": [
            {
                "id": "balance-card",
                "component_key": "card",
                "purpose": "Display the current balance",
                "properties": {"title": "Balance", "text": "$100"},
            }
        ],
    }


def _build_complete_workspace(workspace) -> str:
    formal_content = _formal_spec()
    formal_raw = _write_json(
        workspace / "formal.json",
        {"artefact_status": "approved", "content": formal_content},
    )
    formal_hash = hashlib.sha256(formal_raw).hexdigest()
    _write_json(
        workspace / "verification.json",
        {
            "artefact_status": "approved",
            "content": {
                "status": "passed",
                "findings": [],
                "explored_configurations": 2,
                "max_depth": 10,
                "max_states": 100,
                "state_cap_hit": False,
                "depth_bound_hit": False,
                "human_approval_required": True,
                "markdown_report": "# Verified fixture",
            },
        },
    )
    _write_json(
        workspace / "requirements.json",
        {
            "artefact_status": "approved",
            "content": {
                "project_summary": "Test requirements",
                "functional_requirements": [
                    {
                        "requirement_code": "REQ-1",
                        "title": "Show balance",
                        "description": "The user can view the balance.",
                        "requirement_type": "functional",
                        "priority": "high",
                    }
                ],
            },
        },
    )
    _write_json(
        workspace / "architecture.json",
        {"artefact_status": "approved", "content": _architecture()},
    )
    _write_json(
        workspace / "screen.json",
        {"artefact_status": "approved", "content": _screen_spec()},
    )
    _write_json(
        workspace / "codex-artefacts.json",
        {
            "artefacts": [
                {"id": "reqs", "kind": "requirement", "uri": "requirements.json", "version": "2"},
                {"id": "arch", "kind": "spec", "uri": "architecture.json", "version": "3"},
                {"id": "screens", "kind": "uux", "uri": "screen.json", "version": "4"},
                {"id": "formal", "kind": "formal", "uri": "formal.json", "version": "5"},
                {
                    "id": "verification-run",
                    "kind": "verification",
                    "uri": "verification.json",
                    "version": "6",
                    "source_artefact_id": "formal",
                    "source_content_hash": formal_hash,
                },
            ]
        },
    )
    return formal_hash


def test_missing_manifest_is_reported_and_codegen_degrades_gracefully(tmp_path) -> None:
    report = ArtefactInspector().inspect(tmp_path)
    codegen_input = CodegenInput.from_report(report)

    generated = CodegenEngine().generate(codegen_input)

    assert len(report.missing) == 5
    assert report.present == ()
    assert generated.files == ()
    assert generated.generation_status == "generated_unverified"
    assert any(item.code == "formal_verification_not_approved" for item in generated.warnings)
    assert sum(item.code == "artefact_missing" for item in generated.warnings) == 5


def test_invalid_and_missing_files_are_reported_without_consumption(tmp_path) -> None:
    (tmp_path / "formal.json").write_text("{invalid json", encoding="utf-8")
    _write_json(
        tmp_path / "codex-artefacts.json",
        {
            "artefacts": [
                {"id": "formal", "kind": "formal", "uri": "formal.json"},
                {"id": "screens", "kind": "uux", "uri": "missing-screen.json"},
            ]
        },
    )

    report = ArtefactInspector().inspect(tmp_path)
    generated = CodegenEngine().generate(CodegenInput.from_report(report))

    assert {item.id for item in report.invalid} == {"formal"}
    assert {item.id for item in report.missing if item.id} == {"screens"}
    assert generated.files == ()
    assert any(item.code == "artefact_invalid" for item in generated.warnings)
    assert any(item.code == "artefact_missing" for item in generated.warnings)


def test_approved_inputs_generate_assertions_state_machine_and_ui_skeleton(tmp_path) -> None:
    formal_hash = _build_complete_workspace(tmp_path)

    inspection = ArtefactInspector().inspect(tmp_path)
    result = CodegenEngine().generate(CodegenInput.from_report(inspection))
    files = {item.path: item for item in result.files}

    assert not inspection.missing
    assert not inspection.invalid
    assert len(files) == 3
    invariant_file = files["src/generated/formal-invariants-formal.ts"]
    assert 'state["balance"] >= 0' in invariant_file.content
    assert "assertInvariants" in invariant_file.content
    assert "formal:formal@5" in invariant_file.content
    assert f"sha256:{formal_hash}" in invariant_file.content

    machine_file = files["src/generated/state-machine-formal.ts"]
    assert "enum StateId" in machine_file.content
    assert "canTransition" in machine_file.content
    assert "Invalid state transition" in machine_file.content

    screen_file = files["src/generated/uiux-components.tsx"]
    assert "GeneratedOverview" in screen_file.content
    assert 'data-zral-component={"card"}' in screen_file.content
    assert "uux:screens@4" in screen_file.content

    assert result.generation_status == "generated_unverified"
    assert result.verification_status == "not_run"
    assert result.human_approval_required is True
    assert not any(
        warning.code in {"formal_verification_not_approved", "formal_spec_not_verified"}
        for warning in result.warnings
    )


def test_codegen_input_cannot_be_constructed_from_an_uninspected_report() -> None:
    report = ArtefactReport(
        workspace_uri="/tmp/workspace",
        present=(),
        missing=(),
        invalid=(),
    )

    with pytest.raises(ValueError, match="ArtefactInspector report"):
        CodegenInput.from_report(report)


def test_approved_but_unlinked_verification_is_not_treated_as_evidence(tmp_path) -> None:
    _build_complete_workspace(tmp_path)
    manifest_path = tmp_path / "codex-artefacts.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["artefacts"][-1]["source_content_hash"] = "0" * 64
    _write_json(manifest_path, manifest)

    inspection = ArtefactInspector().inspect(tmp_path)
    result = CodegenEngine().generate(CodegenInput.from_report(inspection))

    assert any(item.code == "approved_verification_unlinked" for item in result.warnings)
    assert any(item.code == "formal_verification_not_approved" for item in result.warnings)
    assert any(item.code == "formal_spec_not_verified" for item in result.warnings)


def test_unsupported_invariant_does_not_block_state_machine_codegen(tmp_path) -> None:
    formal_spec = _formal_spec()
    formal_spec["invariants"] = ['__import__("os").system("id") == 0']
    _write_json(
        tmp_path / "formal.json",
        {"artefact_status": "approved", "content": formal_spec},
    )
    _write_json(
        tmp_path / "codex-artefacts.json",
        {
            "artefacts": [
                {"id": "formal", "kind": "formal", "uri": "formal.json"},
            ]
        },
    )

    report = ArtefactInspector().inspect(tmp_path)
    result = CodegenEngine().generate(CodegenInput.from_report(report))
    generated_paths = {item.path for item in result.files}

    assert generated_paths == {"src/generated/state-machine-formal.ts"}
    assert any(
        item.code == "formal_invariant_codegen_skipped"
        for item in result.warnings
    )
