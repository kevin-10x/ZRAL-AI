from typing import Any
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.api.v1.routes.designs import EDIT_ROLES
from app.main import app
from app.dependencies.project import ProjectAccess, require_project_role
from app.models.entities import Architecture, DesignStatus, Diagram, DiagramType, Project, ProjectStatus, WorkspaceMember, WorkspaceRole
from app.schemas.designs import ArchitectureCreate, ArchitectureUpdate, DiagramCreate, DiagramUpdate
from app.services.design_service import create_architecture, create_diagram, update_architecture, update_diagram


class FakeResult:
    def __init__(self, values: list[Any] | None = None) -> None:
        self.values = values or []

    def all(self) -> list[Any]:
        return self.values


class FakeSession:
    def __init__(self, scalar_values: list[Any] | None = None) -> None:
        self.scalar_values = list(scalar_values or [])
        self.added: list[Any] = []
        self.commits = 0

    def scalar(self, statement: Any) -> Any:
        del statement
        return self.scalar_values.pop(0) if self.scalar_values else None

    def scalars(self, statement: Any) -> FakeResult:
        del statement
        return FakeResult()

    def add(self, value: Any) -> None:
        if getattr(value, "id", None) is None:
            value.id = uuid4()
        self.added.append(value)

    def commit(self) -> None:
        self.commits += 1

    def refresh(self, value: Any) -> None:
        del value

    def rollback(self) -> None:
        pass


def project() -> Project:
    return Project(id=uuid4(), workspace_id=uuid4(), created_by=uuid4(), name="Atlas", project_type="web", status=ProjectStatus.DRAFT)


def test_architecture_schema_requires_non_empty_component_fields() -> None:
    with pytest.raises(ValidationError):
        ArchitectureCreate(name="Atlas", architecture_type="modular", components=[{"name": "", "component_type": "api", "responsibility": "Routes"}])


def test_diagram_schema_rejects_unknown_diagram_type() -> None:
    with pytest.raises(ValidationError):
        DiagramCreate(name="Flow", diagram_type="unknown")


def test_architecture_create_and_update_persist_structured_content() -> None:
    item_project = project()
    db = FakeSession()
    created = create_architecture(
        db,
        item_project,
        item_project.created_by,
        ArchitectureCreate(
            name="Modular architecture",
            architecture_type="modular_monolith",
            components=[{"name": "API", "component_type": "service", "responsibility": "Handles HTTP requests", "inputs": ["JSON"]}],
        ),
    )
    assert isinstance(created, Architecture)
    assert created.components[0]["name"] == "API"
    assert created.status is DesignStatus.DRAFT

    update_architecture(db, created, ArchitectureUpdate(description="Updated design", status=DesignStatus.UNDER_REVIEW))
    assert created.description == "Updated design"
    assert created.status is DesignStatus.UNDER_REVIEW
    assert db.commits == 2

    reviewer = uuid4()
    update_architecture(db, created, ArchitectureUpdate(status=DesignStatus.APPROVED), reviewer)
    assert created.reviewed_by == reviewer
    assert created.approved_at is not None


def test_diagram_create_and_update_preserve_editable_source_of_truth() -> None:
    item_project = project()
    db = FakeSession()
    created = create_diagram(
        db,
        item_project,
        item_project.created_by,
        DiagramCreate(name="Class diagram", diagram_type=DiagramType.CLASS, specification={"nodes": []}, mermaid_source="classDiagram"),
    )
    assert isinstance(created, Diagram)
    assert created.specification == {"nodes": []}
    assert created.mermaid_source == "classDiagram"

    update_diagram(db, created, DiagramUpdate(name="Updated class diagram", specification={"nodes": [{"id": "User"}]}))
    assert created.name == "Updated class diagram"
    assert created.specification["nodes"][0]["id"] == "User"


def test_diagram_updates_keep_editor_metadata_separate_from_canonical_specification() -> None:
    item_project = project()
    db = FakeSession()
    created = create_diagram(
        db,
        item_project,
        item_project.created_by,
        DiagramCreate(name="Class diagram", diagram_type=DiagramType.CLASS, specification={"classes": []}),
    )
    metadata = {"uml_editor_positions": {"User": {"x": 180, "y": 120}}, "legacy": {"source": "import"}}
    update_diagram(db, created, DiagramUpdate(metadata_json=metadata))

    assert created.specification == {"classes": []}
    assert created.metadata_json == metadata
    version_snapshot = [item for item in db.added if item.__class__.__name__ == "DiagramVersion"][-1]
    assert version_snapshot.snapshot["metadata_json"] == metadata


def test_cross_project_architecture_reference_is_rejected() -> None:
    item_project = project()
    other_architecture_id = uuid4()
    db = FakeSession(scalar_values=[None])
    with pytest.raises(LookupError):
        create_diagram(
            db,
            item_project,
            item_project.created_by,
            DiagramCreate(name="Sequence", diagram_type=DiagramType.SEQUENCE, architecture_id=other_architecture_id),
        )


def test_design_routes_are_registered_and_mutation_roles_exclude_viewer() -> None:
    paths = app.openapi()["paths"]
    assert "/api/v1/projects/{project_id}/architectures" in paths
    assert "/api/v1/architectures/{architecture_id}" in paths
    assert "/api/v1/projects/{project_id}/diagrams" in paths
    assert "/api/v1/diagrams/{diagram_id}" in paths
    assert WorkspaceRole.VIEWER not in EDIT_ROLES


def test_viewer_project_access_dependency_rejects_design_mutation() -> None:
    access = ProjectAccess(project=project(), member=WorkspaceMember(workspace_id=uuid4(), user_id=uuid4(), role=WorkspaceRole.VIEWER))
    dependency = require_project_role(*EDIT_ROLES)
    with pytest.raises(HTTPException) as error:
        dependency(access)
    assert error.value.status_code == 403
