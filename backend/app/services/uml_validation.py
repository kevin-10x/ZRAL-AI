from collections.abc import Iterable
import re
from typing import Any
from uuid import UUID

from pydantic import ValidationError

from app.models.entities import Architecture, DiagramType, Requirement
from app.schemas.uml import UMLDiagramOutput, UMLValidationResult


CHECKS = [
    "required_fields",
    "diagram_type_structure",
    "unique_identifiers",
    "relationship_references",
    "diagram_specific_references",
    "requirement_traceability",
    "architecture_consistency",
    "missing_information",
]


def validate_uml_diagram(
    diagram: UMLDiagramOutput | dict[str, Any],
    requirements: Iterable[Requirement],
    architecture: Architecture,
    expected_type: DiagramType | None = None,
) -> UMLValidationResult:
    try:
        value = diagram if isinstance(diagram, UMLDiagramOutput) else UMLDiagramOutput.model_validate(diagram)
    except ValidationError as exc:
        return UMLValidationResult(
            status="invalid",
            errors=[f"diagram_schema: {error['msg']}" for error in exc.errors()],
            checks_performed=["required_fields"],
        )

    errors: list[str] = []
    warnings: list[str] = []
    requirement_list = list(requirements)
    valid_requirement_ids = {str(item.id) for item in requirement_list}
    architecture_id = str(architecture.id)
    if expected_type is not None and value.diagram_type is not expected_type:
        errors.append(f"diagram type must be '{expected_type.value}'")
    if value.source_architecture_id != architecture_id:
        errors.append("diagram source_architecture_id does not match the selected project architecture")

    source_ids = set(value.source_requirement_ids)
    invalid_requirements = sorted(source_ids - valid_requirement_ids)
    if invalid_requirements:
        errors.append("diagram references unknown requirement IDs: " + ", ".join(invalid_requirements))
    if not source_ids:
        warnings.append("diagram has no source requirement traceability")

    groups: dict[str, list[str]] = {
        "actors": [item.id for item in value.actors],
        "nodes": [item.id for item in value.nodes],
        "classes": [item.id for item in value.classes],
        "relationships": [item.id for item in value.relationships],
        "messages": [item.id for item in value.messages],
        "activities": [item.id for item in value.activities],
        "decision_branches": [item.id for item in value.decision_branches],
        "components": [item.id for item in value.components],
        "interfaces": [item.id for item in value.interfaces],
        "deployment_nodes": [item.id for item in value.deployment_nodes],
        "connections": [item.id for item in value.connections],
    }
    all_ids: set[str] = set()
    for group_name, identifiers in groups.items():
        for identifier in identifiers:
            if re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", identifier) is None:
                errors.append(f"{group_name} identifier '{identifier}' is not renderer-safe")
        duplicates = sorted({identifier for identifier in identifiers if identifiers.count(identifier) > 1})
        if duplicates:
            errors.append(f"{group_name} contain duplicate identifiers: {', '.join(duplicates)}")
        collisions = sorted(all_ids.intersection(identifiers))
        if collisions:
            errors.append("diagram identifiers must be globally unique: " + ", ".join(collisions))
        all_ids.update(identifiers)

    def check_reference(kind: str, item_id: str, reference: str) -> None:
        if reference not in all_ids:
            errors.append(f"{kind} '{item_id}' references unknown identifier '{reference}'")

    for relationship in value.relationships:
        check_reference("relationship", relationship.id, relationship.source_id)
        check_reference("relationship", relationship.id, relationship.target_id)
    for message in value.messages:
        check_reference("message", message.id, message.source_id)
        check_reference("message", message.id, message.target_id)
    for activity in value.activities:
        for next_id in activity.next_ids:
            check_reference("activity", activity.id, next_id)
    for branch in value.decision_branches:
        check_reference("decision branch", branch.id, branch.decision_activity_id)
        check_reference("decision branch", branch.id, branch.target_activity_id)
    for component in value.components:
        for interface_id in component.interface_ids:
            if interface_id not in {item.id for item in value.interfaces}:
                errors.append(f"component '{component.id}' references unknown interface '{interface_id}'")
    for connection in value.connections:
        check_reference("connection", connection.id, connection.source_id)
        check_reference("connection", connection.id, connection.target_id)

    if value.diagram_type is DiagramType.USE_CASE and (not value.actors or not value.nodes):
        errors.append("use case diagrams require at least one actor and one use-case node")
    elif value.diagram_type is DiagramType.CLASS and not value.classes:
        errors.append("class diagrams require at least one class")
    elif value.diagram_type is DiagramType.SEQUENCE and not value.messages:
        errors.append("sequence diagrams require at least one message")
    elif value.diagram_type is DiagramType.ACTIVITY and not value.activities:
        errors.append("activity diagrams require at least one activity")
    elif value.diagram_type is DiagramType.COMPONENT and not value.components:
        errors.append("component diagrams require at least one component")
    elif value.diagram_type is DiagramType.DEPLOYMENT and not value.deployment_nodes:
        errors.append("deployment diagrams require at least one deployment node")
    if value.diagram_type is DiagramType.ACTIVITY and value.activities:
        if not any(item.kind == "start" for item in value.activities):
            warnings.append("activity diagram has no explicit start activity")
        if not any(item.kind == "end" for item in value.activities):
            warnings.append("activity diagram has no explicit end activity")
    if value.unresolved_questions:
        warnings.append("diagram contains unresolved questions requiring stakeholder clarification")

    if errors:
        status = "invalid"
    elif value.unresolved_questions:
        status = "needs_clarification"
    elif warnings:
        status = "warning"
    else:
        status = "valid"
    return UMLValidationResult(
        status=status,
        errors=errors,
        warnings=warnings,
        checks_performed=CHECKS,
        traceability_summary={
            "approved_requirements": len(requirement_list),
            "requirements_referenced": len(source_ids),
            "valid_requirement_references": len(source_ids - set(invalid_requirements)),
            "invalid_requirement_references": len(invalid_requirements),
            "architecture_id": architecture_id,
        },
    )
