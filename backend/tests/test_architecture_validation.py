from types import SimpleNamespace
from uuid import UUID, uuid4

from app.services.architecture_validation import validate_architecture


def base_output(requirement_id: str) -> dict:
    return {
        "architecture_name": "System", "summary": "Summary", "architecture_pattern": "layered", "pattern_rationale": "Boundaries.",
        "frontend": {"approach": "Web", "technologies": []}, "backend": {"approach": "API", "technologies": []},
        "database": {"approach": "SQL", "technologies": []}, "deployment_design": {"approach": "Container", "technologies": []},
        "components": [{"identifier": "api", "name": "API", "type": "service", "description": "API", "responsibility": "Handles requests", "dependencies": ["missing"], "related_requirement_ids": [requirement_id]}],
        "interfaces": [{"identifier": "bad", "name": "Bad", "source_component_id": "api", "target_component_id": "missing", "protocol": "HTTP", "description": "Bad", "related_requirement_ids": []}],
        "data_flows": [], "integrations": [], "security_design": [], "scalability_design": [], "assumptions": [], "technical_risks": [], "unresolved_decisions": [],
        "requirement_traceability": [{"requirement_id": requirement_id, "requirement_code": "FR-001", "architectural_elements": ["api"], "rationale": "Maps the requirement."}],
    }


def test_validation_reports_invalid_dependencies_and_interfaces() -> None:
    requirement_id = str(uuid4())
    result = validate_architecture(base_output(requirement_id), [SimpleNamespace(id=UUID(requirement_id), requirement_code="FR-001")])
    assert result.status == "invalid"
    assert any("unknown component" in error for error in result.errors)
    assert any("interface" in error for error in result.errors)


def test_validation_rejects_unknown_requirement_traceability() -> None:
    requirement_id = str(uuid4())
    result = validate_architecture(base_output(requirement_id), [])
    assert result.status == "invalid"
    assert result.traceability_summary["invalid_references"] == 1


def test_validation_rejects_duplicate_components_and_missing_fields() -> None:
    requirement_id = str(uuid4())
    output = base_output(requirement_id)
    output["components"].append(output["components"][0].copy())
    result = validate_architecture(output, [])
    assert result.status == "invalid"
    assert any("unique" in error for error in result.errors)
