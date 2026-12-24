from collections.abc import Iterable, Mapping
from typing import Any

from pydantic import ValidationError

from app.schemas.architectures import ArchitectureOutput, ArchitectureValidationResult


CHECKS = [
    "required_architecture_fields",
    "component_presence",
    "unique_component_identifiers",
    "component_responsibilities",
    "component_dependencies",
    "requirement_references",
    "traceability_references",
    "interface_component_references",
    "data_flow_component_references",
    "assumption_and_risk_classification",
    "unresolved_decision_identification",
]


def validate_architecture(
    architecture: ArchitectureOutput | Mapping[str, Any],
    requirements: Iterable[Any],
) -> ArchitectureValidationResult:
    errors: list[str] = []
    warnings: list[str] = []
    try:
        value = architecture if isinstance(architecture, ArchitectureOutput) else ArchitectureOutput.model_validate(architecture)
    except ValidationError as exc:
        return ArchitectureValidationResult(
            status="invalid",
            errors=[f"architecture_schema: {error['msg']}" for error in exc.errors()],
            checks_performed=["required_architecture_fields"],
            traceability_summary={"requirements_referenced": 0, "valid_references": 0, "invalid_references": 0},
        )

    requirement_list = list(requirements)
    valid_ids = {str(getattr(item, "id", "")) for item in requirement_list}
    valid_codes = {str(getattr(item, "requirement_code", "")) for item in requirement_list}
    component_ids = [component.identifier for component in value.components]
    component_id_set = set(component_ids)
    if len(component_ids) != len(component_id_set):
        errors.append("component identifiers must be unique")
    for component in value.components:
        if not component.responsibility.strip():
            errors.append(f"component '{component.identifier}' has no meaningful responsibility")
        for dependency in component.dependencies:
            if dependency not in component_id_set:
                errors.append(f"component '{component.identifier}' depends on unknown component '{dependency}'")
            if dependency == component.identifier:
                errors.append(f"component '{component.identifier}' cannot depend on itself")

    referenced_ids = set()
    for component in value.components:
        referenced_ids.update(component.related_requirement_ids)
    for interface in value.interfaces:
        if interface.source_component_id not in component_id_set:
            errors.append(f"interface '{interface.identifier}' references unknown source component '{interface.source_component_id}'")
        if interface.target_component_id not in component_id_set:
            errors.append(f"interface '{interface.identifier}' references unknown target component '{interface.target_component_id}'")
        referenced_ids.update(interface.related_requirement_ids)
    for flow in value.data_flows:
        if flow.source_component_id not in component_id_set:
            errors.append(f"data flow '{flow.identifier}' references unknown source component '{flow.source_component_id}'")
        if flow.target_component_id not in component_id_set:
            errors.append(f"data flow '{flow.identifier}' references unknown target component '{flow.target_component_id}'")
        referenced_ids.update(flow.related_requirement_ids)

    traceability_ids = {item.requirement_id for item in value.requirement_traceability}
    referenced_ids.update(traceability_ids)
    invalid_references = sorted(reference for reference in referenced_ids if reference not in valid_ids and reference not in valid_codes)
    if invalid_references:
        errors.append("architecture contains references to requirements that do not exist: " + ", ".join(invalid_references))

    invalid_traceability = [item.requirement_id for item in value.requirement_traceability if item.requirement_id not in valid_ids]
    if invalid_traceability:
        errors.append("traceability records must reference existing requirement IDs: " + ", ".join(invalid_traceability))
    for item in value.requirement_traceability:
        requirement = next((candidate for candidate in requirement_list if str(getattr(candidate, "id", "")) == item.requirement_id), None)
        if requirement is not None and getattr(requirement, "requirement_code", None) != item.requirement_code:
            errors.append(f"traceability record for '{item.requirement_id}' has an incorrect requirement code")

    if not value.unresolved_decisions:
        warnings.append("architecture has no explicitly unresolved stakeholder decisions")
    for collection_name in ("assumptions", "technical_risks", "unresolved_decisions"):
        collection = getattr(value, collection_name)
        if any(item.classification == "explicit_stakeholder_requirement" for item in collection):
            errors.append(f"{collection_name} cannot classify an item as an explicit stakeholder requirement")

    status = "invalid" if errors else "warning" if warnings else "valid"
    return ArchitectureValidationResult(
        status=status,
        errors=errors,
        warnings=warnings,
        checks_performed=CHECKS,
        traceability_summary={
            "approved_requirements": len(requirement_list),
            "requirements_referenced": len(referenced_ids),
            "valid_references": len(referenced_ids) - len(invalid_references),
            "invalid_references": len(invalid_references),
            "traceability_records": len(value.requirement_traceability),
        },
    )
