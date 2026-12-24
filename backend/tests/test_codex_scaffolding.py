import json

import pytest

from app.codex.foundation import ArtefactInspector, ArtefactReport
from app.codex.scaffolding import (
    DependencyResolutionError,
    DependencyResolver,
    ScaffoldingEngine,
    TemplateRegistry,
)


@pytest.mark.parametrize("template_name", ["web-app", "api-service", "fullstack"])
def test_each_template_creates_a_project_and_reports_missing_inputs(
    tmp_path,
    template_name,
) -> None:
    inspection = ArtefactInspector().inspect(tmp_path)

    report = ScaffoldingEngine().create_project(
        inspection,
        template_name=template_name,
        output_dir=f"generated-{template_name}",
    )

    project_dir = tmp_path / f"generated-{template_name}"
    package_manifest = json.loads(
        (project_dir / "package.json").read_text(encoding="utf-8")
    )
    assert report.status == "created"
    assert report.template_name == template_name
    assert report.output_path == str(project_dir)
    assert "package.json" in report.generated_files
    assert len(report.missing_inputs) == 5
    assert not report.invalid_inputs
    assert any("Missing inputs remain unresolved" in item for item in report.assumptions)
    assert report.verification_status == "not_run"
    assert report.human_approval_required is True
    assert package_manifest["name"] == f"generated-{template_name}"
    assert not (project_dir / "package-lock.json").exists()
    assert not (project_dir / "node_modules").exists()


def test_default_template_is_fullstack_and_outputs_only_inside_workspace(tmp_path) -> None:
    inspection = ArtefactInspector().inspect(tmp_path)

    report = ScaffoldingEngine().create_project(inspection)

    project_dir = tmp_path / "codex-project"
    assert report.status == "created"
    assert report.output_path == str(project_dir)
    assert "src/server.ts" in report.generated_files
    assert "src/main.tsx" in report.generated_files
    assert (project_dir / "vite.config.ts").is_file()
    assert any("fullstack template is the default" in item for item in report.assumptions)


def test_fabricated_report_is_rejected_before_writing(tmp_path) -> None:
    report = ArtefactReport(
        workspace_uri=str(tmp_path),
        present=(),
        missing=(),
        invalid=(),
    )

    with pytest.raises(ValueError, match="ArtefactInspector report"):
        ScaffoldingEngine().create_project(report)

    assert not (tmp_path / "codex-project").exists()


def test_existing_destination_is_not_overwritten(tmp_path) -> None:
    destination = tmp_path / "codex-project"
    destination.mkdir()
    marker = destination / "keep.txt"
    marker.write_text("preserve", encoding="utf-8")
    inspection = ArtefactInspector().inspect(tmp_path)

    report = ScaffoldingEngine().create_project(inspection)

    assert report.status == "blocked"
    assert report.generated_files == ()
    assert "already exists" in report.errors[0]
    assert marker.read_text(encoding="utf-8") == "preserve"


def test_output_path_outside_workspace_is_blocked(tmp_path) -> None:
    inspection = ArtefactInspector().inspect(tmp_path)

    report = ScaffoldingEngine().create_project(
        inspection,
        output_dir=tmp_path.parent / "outside-project",
    )

    assert report.status == "blocked"
    assert report.generated_files == ()
    assert "inside the inspected workspace" in report.errors[0]
    assert not (tmp_path.parent / "outside-project").exists()


def test_missing_workspace_is_not_created_by_scaffolder(tmp_path) -> None:
    inspection = ArtefactInspector().inspect(tmp_path / "missing-workspace")

    report = ScaffoldingEngine().create_project(inspection)

    assert report.status == "blocked"
    assert report.generated_files == ()
    assert "not an existing directory" in report.errors[0]
    assert not (tmp_path / "missing-workspace").exists()


def test_invalid_manifest_is_reported_while_generic_scaffold_proceeds(tmp_path) -> None:
    (tmp_path / "codex-artefacts.json").write_text("{invalid", encoding="utf-8")
    inspection = ArtefactInspector().inspect(tmp_path)

    report = ScaffoldingEngine().create_project(inspection, template_name="api-service")

    assert report.status == "created"
    assert report.invalid_inputs
    assert report.invalid_inputs[0].uri == "codex-artefacts.json"
    assert any("Invalid inputs were excluded" in item for item in report.assumptions)
    assert (tmp_path / "codex-project" / "src" / "server.ts").is_file()


def test_dependency_resolver_merges_identical_pins_and_rejects_conflicts() -> None:
    resolver = DependencyResolver()

    result = resolver.resolve(
        {"typescript": "5.7.2", "react": "18.3.1"},
        {"typescript": "5.7.2"},
    )

    assert result.as_dict() == {"react": "18.3.1", "typescript": "5.7.2"}
    with pytest.raises(DependencyResolutionError, match="conflicting pinned versions"):
        resolver.resolve({"typescript": "5.7.2"}, {"typescript": "5.8.0"})
    with pytest.raises(DependencyResolutionError, match="exact x.y.z"):
        resolver.resolve({"vite": "^6.0.5"})


def test_template_registry_exposes_only_supported_templates() -> None:
    registry = TemplateRegistry()

    assert {template.name for template in registry.list_templates()} == {
        "web-app",
        "api-service",
        "fullstack",
    }
    with pytest.raises(ValueError, match="Unknown project template"):
        registry.get("mobile-app")
