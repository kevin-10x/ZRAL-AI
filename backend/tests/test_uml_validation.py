from uuid import uuid4

import pytest

from app.models.entities import Architecture, Diagram, DiagramType, Project, ProjectStatus, Requirement, RequirementPriority, RequirementStatus, RequirementType
from app.schemas.uml import UMLDiagramValidationRequest
from app.services.uml_renderer import render_mermaid
from app.services.uml_service import validate_saved_diagram
from app.services.uml_validation import validate_uml_diagram


def context() -> tuple[Project, Architecture, Requirement]:
    project = Project(id=uuid4(), workspace_id=uuid4(), created_by=uuid4(), name="Atlas", project_type="web", status=ProjectStatus.DRAFT)
    architecture = Architecture(id=uuid4(), project_id=project.id, created_by=project.created_by, name="Atlas Architecture", architecture_type="layered")
    requirement = Requirement(id=uuid4(), project_id=project.id, requirement_code="FR-001", title="Register users", description="The system registers users.", requirement_type=RequirementType.FUNCTIONAL, priority=RequirementPriority.HIGH, status=RequirementStatus.APPROVED)
    return project, architecture, requirement


def output(diagram_type: DiagramType, architecture: Architecture, requirement: Requirement) -> dict:
    value = {
        "diagram_type": diagram_type.value, "title": "Atlas diagram", "description": "A structured diagram.",
        "source_architecture_id": str(architecture.id), "source_requirement_ids": [str(requirement.id)],
        "actors": [], "nodes": [], "classes": [], "relationships": [], "messages": [], "activities": [], "decision_branches": [],
        "components": [], "interfaces": [], "deployment_nodes": [], "connections": [], "assumptions": [], "unresolved_questions": [],
    }
    if diagram_type is DiagramType.USE_CASE:
        value["actors"] = [{"id": "user", "name": "User"}]
        value["nodes"] = [{"id": "register", "label": "Register user", "node_type": "use_case"}]
        value["relationships"] = [{"id": "uses", "source_id": "user", "target_id": "register", "relationship_type": "uses"}]
    elif diagram_type is DiagramType.CLASS:
        value["classes"] = [{"id": "User", "name": "User", "attributes": [{"name": "email", "type": "string"}], "methods": []}]
    elif diagram_type is DiagramType.SEQUENCE:
        value["nodes"] = [{"id": "client", "label": "Client", "node_type": "actor"}, {"id": "api", "label": "API", "node_type": "service"}]
        value["messages"] = [{"id": "request", "sequence": 1, "source_id": "client", "target_id": "api", "message": "register user"}]
    elif diagram_type is DiagramType.ACTIVITY:
        value["activities"] = [{"id": "start", "name": "Start", "kind": "start", "next_ids": ["end"]}, {"id": "end", "name": "End", "kind": "end", "next_ids": []}]
    elif diagram_type is DiagramType.COMPONENT:
        value["interfaces"] = [{"id": "http", "name": "HTTP API", "operations": ["register"]}]
        value["components"] = [{"id": "api", "name": "API", "responsibility": "Handles requests", "interface_ids": ["http"]}]
    elif diagram_type is DiagramType.DEPLOYMENT:
        value["deployment_nodes"] = [{"id": "server", "name": "Application server", "node_type": "server"}]
    return value


@pytest.mark.parametrize("diagram_type", list(DiagramType)[0:6])
def test_supported_diagram_types_have_type_specific_valid_structures(diagram_type: DiagramType) -> None:
    _, architecture, requirement = context()
    result = validate_uml_diagram(output(diagram_type, architecture, requirement), [requirement], architecture, diagram_type)
    assert result.status == "valid"
    assert result.traceability_summary["valid_requirement_references"] == 1


def test_validation_rejects_duplicate_ids_and_unknown_relationship_endpoints() -> None:
    _, architecture, requirement = context()
    value = output(DiagramType.USE_CASE, architecture, requirement)
    value["nodes"].append({"id": "register", "label": "Duplicate", "node_type": "use_case"})
    value["relationships"][0]["target_id"] = "missing"
    result = validate_uml_diagram(value, [requirement], architecture, DiagramType.USE_CASE)
    assert result.status == "invalid"
    assert any("duplicate" in error for error in result.errors)
    assert any("unknown identifier" in error for error in result.errors)


def test_validation_requires_traceability_and_selected_architecture() -> None:
    _, architecture, requirement = context()
    value = output(DiagramType.CLASS, architecture, requirement)
    value["source_requirement_ids"] = [str(uuid4())]
    value["source_architecture_id"] = str(uuid4())
    result = validate_uml_diagram(value, [requirement], architecture, DiagramType.CLASS)
    assert result.status == "invalid"
    assert any("requirement IDs" in error for error in result.errors)
    assert any("source_architecture_id" in error for error in result.errors)


def test_unresolved_questions_require_clarification() -> None:
    _, architecture, requirement = context()
    value = output(DiagramType.CLASS, architecture, requirement)
    value["unresolved_questions"] = [{"statement": "Which identity provider is approved?"}]
    result = validate_uml_diagram(value, [requirement], architecture, DiagramType.CLASS)
    assert result.status == "needs_clarification"


def test_mermaid_renderer_escapes_user_labels() -> None:
    _, architecture, requirement = context()
    value = output(DiagramType.USE_CASE, architecture, requirement)
    value["actors"][0]["name"] = '<script>alert("x")</script>'
    value["nodes"][0]["label"] = "A|B [C]"
    result = validate_uml_diagram(value, [requirement], architecture, DiagramType.USE_CASE)
    assert result.status == "valid"
    mermaid = render_mermaid(__import__("app.schemas.uml", fromlist=["UMLDiagramOutput"]).UMLDiagramOutput.model_validate(value))
    assert "<script>" not in mermaid
    assert "&lt;script&gt;" in mermaid


def test_unsaved_specification_validation_does_not_replace_persisted_diagram() -> None:
    project, architecture, requirement = context()
    persisted = {"diagram_type": "class", "invalid": "stored"}
    diagram = Diagram(
        id=uuid4(),
        project_id=project.id,
        architecture_id=architecture.id,
        created_by=project.created_by,
        name="Atlas diagram",
        diagram_type=DiagramType.CLASS,
        specification=persisted,
        validation_results=[],
    )
    updated = output(DiagramType.CLASS, architecture, requirement)

    class Result:
        def all(self) -> list[Requirement]:
            return [requirement]

    class Session:
        def scalar(self, statement: object) -> Architecture:
            del statement
            return architecture

        def scalars(self, statement: object) -> Result:
            del statement
            return Result()

    request = UMLDiagramValidationRequest(specification=updated)
    result = validate_saved_diagram(Session(), diagram, request.specification)

    assert result.status == "valid"
    assert diagram.specification == persisted
    assert diagram.validation_results == []
