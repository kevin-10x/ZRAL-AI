from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import (
    Architecture,
    ConsistencyValidationRun,
    Diagram,
    DiagramType,
    Project,
    Requirement,
    RequirementStatus,
)
from app.schemas.consistency import (
    ArtifactVersion,
    ChangeImpactItem,
    ConsistencyCategoryResult,
    ConsistencyFinding,
    ConsistencyImpactReport,
    ConsistencyValidationReport,
    RequirementCoverageItem,
    RequirementCoverageReport,
    ValidationCategory,
    ValidationSeverity,
    ValidationStatus,
)


@dataclass
class ConsistencyContext:
    project: Project
    requirements: list[Requirement]
    architectures: list[Architecture]
    architecture: Architecture | None
    diagrams: list[Diagram]
    all_architectures_by_id: dict[str, Architecture]
    coverage: RequirementCoverageReport | None = None

    @property
    def approved_requirements(self) -> list[Requirement]:
        return [item for item in self.requirements if item.status is RequirementStatus.APPROVED]

    @property
    def comparison_diagrams(self) -> list[Diagram]:
        if self.architecture is None:
            return self.diagrams
        return [
            diagram for diagram in self.diagrams
            if diagram.architecture_id in (None, self.architecture.id)
        ]


@dataclass(frozen=True)
class ValidationRule:
    rule_id: str
    name: str
    description: str
    category: ValidationCategory
    severity: ValidationSeverity
    applicable_artifact_types: tuple[str, ...]
    execute: Callable[[ConsistencyContext], list[ConsistencyFinding]]


def _finding(
    rule_id: str,
    rule_name: str,
    category: ValidationCategory,
    severity: ValidationSeverity,
    status: ValidationStatus,
    message: str,
    *,
    affected: Iterable[str] = (),
    requirements: Iterable[str] = (),
    resolution: str | None = None,
    evidence: str | None = None,
) -> ConsistencyFinding:
    return ConsistencyFinding(
        rule_id=rule_id,
        rule_name=rule_name,
        category=category,
        severity=severity,
        status=status,
        message=message,
        affected_artifact_ids=list(dict.fromkeys(str(item) for item in affected if item)),
        source_requirement_ids=list(dict.fromkeys(str(item) for item in requirements if item)),
        suggested_resolution=resolution,
        evidence=evidence,
    )


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _dict(value: Any) -> dict[str, Any]:
    return dict(value) if isinstance(value, Mapping) else {}


def _records(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    return [_dict(item) for item in value if isinstance(item, Mapping)]


def _strings(value: Any) -> list[str]:
    return [item.strip() for item in value if isinstance(item, str) and item.strip()] if isinstance(value, list) else []


def _component_rows(architecture: Architecture | None) -> list[dict[str, Any]]:
    if architecture is None:
        return []
    spec_components = _records(_dict(architecture.specification).get("components"))
    return spec_components or _records(architecture.components)


def _component_id(component: Mapping[str, Any]) -> str:
    return _text(component.get("identifier")) or _text(component.get("id"))


def _component_indexes(architecture: Architecture | None) -> tuple[dict[str, dict[str, Any]], dict[str, list[str]]]:
    by_id: dict[str, dict[str, Any]] = {}
    by_name: dict[str, list[str]] = defaultdict(list)
    for component in _component_rows(architecture):
        identifier = _component_id(component)
        name = _text(component.get("name"))
        if identifier:
            by_id.setdefault(identifier, component)
            if name:
                by_name[name.casefold()].append(identifier)
    return by_id, by_name


def _resolve_component(reference: str, by_id: Mapping[str, Any], by_name: Mapping[str, list[str]]) -> str | None:
    if reference in by_id:
        return reference
    matches = by_name.get(reference.casefold(), [])
    return matches[0] if len(matches) == 1 else None


def _requirement_indexes(context: ConsistencyContext) -> tuple[dict[str, Requirement], dict[str, Requirement]]:
    by_id = {str(item.id): item for item in context.requirements}
    by_code = {item.requirement_code: item for item in context.requirements}
    return by_id, by_code


def _architecture_traceability(context: ConsistencyContext) -> list[dict[str, Any]]:
    if context.architecture is None:
        return []
    return _records(_dict(context.architecture.specification).get("requirement_traceability"))


def _component_requirement_references(component: Mapping[str, Any]) -> list[str]:
    return _strings(component.get("related_requirement_ids")) + _strings(component.get("associated_requirement_codes"))


LiteralCoverage = Literal["fully_covered", "partially_covered", "uncovered"]


def _resolve_requirement(reference: str, by_id: Mapping[str, Requirement], by_code: Mapping[str, Requirement]) -> Requirement | None:
    return by_id.get(reference) or by_code.get(reference)


def _build_coverage(context: ConsistencyContext) -> tuple[RequirementCoverageReport, list[ConsistencyFinding]]:
    category: ValidationCategory = "requirements_to_architecture"
    findings: list[ConsistencyFinding] = []
    architecture = context.architecture
    approved = context.approved_requirements
    entries: list[RequirementCoverageItem] = []
    if architecture is None:
        entries = [
            RequirementCoverageItem(
                requirement_id=str(requirement.id),
                requirement_code=requirement.requirement_code,
                status="uncovered",
                explanation="No architecture was selected; no architecture coverage can be established.",
            )
            for requirement in approved
        ]
        if approved:
            findings.append(_finding(
                "REQ_ARCH_NO_ARCHITECTURE", "Architecture is missing", category, "warning", "needs_clarification",
                "Approved requirements cannot be compared because this project has no selected architecture.",
                affected=[str(context.project.id)], requirements=[str(item.id) for item in approved],
                resolution="Create or select a saved architecture before assessing requirement coverage.",
            ))
        return _coverage_report(entries, 0), findings

    by_id, by_code = _requirement_indexes(context)
    components = _component_rows(architecture)
    by_component_id, by_component_name = _component_indexes(architecture)
    approved_ids = {str(item.id) for item in approved}
    coverage_components: dict[str, set[str]] = defaultdict(set)
    attempted: dict[str, bool] = defaultdict(bool)
    invalid_links = 0

    for component in components:
        component_id = _component_id(component)
        for reference in _component_requirement_references(component):
            requirement = _resolve_requirement(reference, by_id, by_code)
            if requirement is None:
                invalid_links += 1
                findings.append(_finding(
                    "REQ_ARCH_INVALID_REQUIREMENT_LINK", "Component requirement reference is invalid",
                    category, "error", "failed",
                    f"Component '{component_id or _text(component.get('name'))}' references unknown requirement '{reference}'.",
                    affected=[str(architecture.id), component_id], resolution="Replace the reference with an existing requirement UUID or requirement code.",
                    evidence=f"Reference value: {reference}",
                ))
                continue
            requirement_id = str(requirement.id)
            attempted[requirement_id] = True
            if requirement.status is not RequirementStatus.APPROVED:
                findings.append(_finding(
                    "REQ_ARCH_REQUIREMENT_NOT_APPROVED", "Requirement is no longer approved",
                    category, "warning", "warning",
                    f"Architecture component '{component_id}' links requirement '{requirement.requirement_code}', whose current status is '{requirement.status.value}'.",
                    affected=[str(architecture.id), component_id, requirement_id], requirements=[requirement_id],
                    resolution="Review the requirement lifecycle status and regenerate or update traceability after approval.",
                    evidence=f"Current requirement status: {requirement.status.value}",
                ))
                continue
            if component_id:
                coverage_components[requirement_id].add(component_id)

    known_non_component_refs = {
        "frontend", "backend", "database", "deployment_design", "security_design", "scalability_design",
        "integrations", "system_actors", "interfaces", "data_flows",
    }
    spec = _dict(architecture.specification)
    interface_refs = {
        reference
        for item in _records(spec.get("interfaces"))
        for reference in (_text(item.get("identifier")), _text(item.get("name")))
        if reference
    }
    for trace in _architecture_traceability(context):
        raw_requirement_id = _text(trace.get("requirement_id"))
        raw_code = _text(trace.get("requirement_code"))
        requirement = by_id.get(raw_requirement_id) or by_code.get(raw_requirement_id) or by_code.get(raw_code)
        if requirement is None:
            invalid_links += 1
            findings.append(_finding(
                "REQ_ARCH_TRACE_UNKNOWN_REQUIREMENT", "Architecture traceability references an unknown requirement",
                category, "error", "failed",
                f"Architecture traceability points to an unknown requirement '{raw_requirement_id or raw_code}'.",
                affected=[str(architecture.id)], requirements=[raw_requirement_id] if raw_requirement_id else [],
                resolution="Use the exact requirement UUID and requirement code from this project.",
                evidence=f"requirement_id={raw_requirement_id!r}, requirement_code={raw_code!r}",
            ))
            continue
        requirement_id = str(requirement.id)
        attempted[requirement_id] = True
        if raw_code and raw_code != requirement.requirement_code:
            invalid_links += 1
            findings.append(_finding(
                "REQ_ARCH_TRACE_CODE_MISMATCH", "Requirement code does not match its identifier",
                category, "error", "failed",
                f"Traceability for requirement '{requirement_id}' uses code '{raw_code}' instead of '{requirement.requirement_code}'.",
                affected=[str(architecture.id), requirement_id], requirements=[requirement_id],
                resolution="Update the traceability code to the current requirement code.",
            ))
        if requirement_id not in approved_ids:
            findings.append(_finding(
                "REQ_ARCH_REQUIREMENT_NOT_APPROVED", "Requirement is no longer approved",
                category, "warning", "warning",
                f"Architecture traceability references '{requirement.requirement_code}', whose current status is '{requirement.status.value}'.",
                affected=[str(architecture.id), requirement_id], requirements=[requirement_id],
                resolution="Re-review the requirement and its traceability before relying on this mapping.",
                evidence=f"Current requirement status: {requirement.status.value}",
            ))
            continue
        elements = _strings(trace.get("architectural_elements"))
        if not elements:
            invalid_links += 1
            findings.append(_finding(
                "REQ_ARCH_TRACE_INCOMPLETE", "Architecture mapping has no target elements",
                category, "warning", "warning",
                f"Traceability for '{requirement.requirement_code}' does not identify any architecture element.",
                affected=[str(architecture.id), requirement_id], requirements=[requirement_id],
                resolution="Name one or more stable architecture component identifiers and provide a rationale.",
            ))
        for element in elements:
            component_id = _resolve_component(element, by_component_id, by_component_name)
            if component_id:
                coverage_components[requirement_id].add(component_id)
                continue
            if element.casefold() in known_non_component_refs or element in interface_refs:
                continue
            if element.casefold() in {
                _text(item.get("name")).casefold()
                for area in ("frontend", "backend", "database", "deployment_design")
                for item in _records(_dict(spec.get(area)).get("technologies"))
            }:
                continue
            invalid_links += 1
            findings.append(_finding(
                "REQ_ARCH_TRACE_UNKNOWN_ELEMENT", "Traceability target is not in the architecture",
                category, "error", "failed",
                f"Requirement '{requirement.requirement_code}' references missing architecture element '{element}'.",
                affected=[str(architecture.id), requirement_id], requirements=[requirement_id],
                resolution="Update the mapping to a current component, interface, data flow, or recognized architecture section.",
                evidence=f"Known component identifiers: {', '.join(sorted(by_component_id)) or '(none)'}",
            ))

    for requirement in approved:
        requirement_id = str(requirement.id)
        linked_ids = sorted(coverage_components.get(requirement_id, set()))
        if linked_ids:
            missing_responsibilities = [
                component_id for component_id in linked_ids
                if not _text(by_component_id.get(component_id, {}).get("responsibility"))
            ]
            if missing_responsibilities:
                status: LiteralCoverage = "partially_covered"
                explanation = "The requirement is linked to components, but one or more linked components have no recorded responsibility."
            else:
                status = "fully_covered"
                explanation = "A stored traceability link resolves to a component with a recorded responsibility; this does not establish that the requirement is satisfied."
            if len(linked_ids) > 1:
                findings.append(_finding(
                    "REQ_ARCH_MULTIPLE_COMPONENTS", "Requirement maps to multiple components",
                    category, "info", "warning",
                    f"Requirement '{requirement.requirement_code}' maps to {len(linked_ids)} architecture components; review whether the coverage is intentional or duplicated.",
                    affected=[str(architecture.id), *linked_ids], requirements=[requirement_id],
                    resolution="Review the component mapping and record rationale for intentional shared responsibility.",
                    evidence=f"Mapped components: {', '.join(linked_ids)}",
                ))
            entries.append(RequirementCoverageItem(
                requirement_id=requirement_id,
                requirement_code=requirement.requirement_code,
                status=status,
                linked_component_ids=linked_ids,
                explanation=explanation,
            ))
        elif attempted.get(requirement_id):
            entries.append(RequirementCoverageItem(
                requirement_id=requirement_id,
                requirement_code=requirement.requirement_code,
                status="partially_covered",
                explanation="A traceability attempt exists, but it does not resolve to a valid architecture component.",
            ))
        else:
            entries.append(RequirementCoverageItem(
                requirement_id=requirement_id,
                requirement_code=requirement.requirement_code,
                status="uncovered",
                explanation="No valid component or architecture traceability link was found.",
            ))
            findings.append(_finding(
                "REQ_ARCH_UNCOVERED", "Approved requirement has no architecture mapping",
                category, "warning", "warning",
                f"Approved requirement '{requirement.requirement_code}' has no architecture component mapping.",
                affected=[str(architecture.id), requirement_id], requirements=[requirement_id],
                resolution="Link the requirement to one or more components and explain the architectural response.",
            ))

    if not approved:
        findings.append(_finding(
            "REQ_ARCH_NO_APPROVED_REQUIREMENTS", "No approved requirements to assess",
            category, "info", "needs_clarification",
            "There are no currently approved requirements; coverage is not calculated.",
            affected=[str(context.project.id)],
            resolution="Approve requirements through the existing human review workflow before assessing coverage.",
        ))
    report = _coverage_report(entries, invalid_links)
    context.coverage = report
    return report, findings


def _coverage_report(items: list[RequirementCoverageItem], invalid_links: int) -> RequirementCoverageReport:
    approved_count = len(items)
    fully = sum(item.status == "fully_covered" for item in items)
    partial = sum(item.status == "partially_covered" for item in items)
    uncovered = sum(item.status == "uncovered" for item in items)
    return RequirementCoverageReport(
        total_approved_requirements=approved_count,
        fully_covered_requirements=fully,
        partially_covered_requirements=partial,
        uncovered_requirements=uncovered,
        invalid_traceability_links=invalid_links,
        coverage_percentage=round(fully / approved_count * 100, 2) if approved_count else None,
        items=items,
    )


def _validate_requirement_architecture(context: ConsistencyContext) -> list[ConsistencyFinding]:
    coverage, findings = _build_coverage(context)
    context.coverage = coverage
    return findings


def _validate_component_graph(context: ConsistencyContext) -> list[ConsistencyFinding]:
    category: ValidationCategory = "component_dependencies"
    architecture = context.architecture
    if architecture is None:
        return [_finding(
            "ARCH_COMPONENTS_NO_ARCHITECTURE", "Architecture is missing", category, "warning", "needs_clarification",
            "Component and dependency consistency cannot be assessed without a selected architecture.",
            affected=[str(context.project.id)], resolution="Create or select a saved architecture.",
        )]
    rows = _component_rows(architecture)
    by_id, _ = _component_indexes(architecture)
    findings: list[ConsistencyFinding] = []
    identifiers = [_component_id(component) for component in rows]
    duplicate_ids = sorted({identifier for identifier in identifiers if identifier and identifiers.count(identifier) > 1})
    for identifier in duplicate_ids:
        findings.append(_finding(
            "ARCH_COMPONENT_DUPLICATE_ID", "Component identifiers are duplicated", category, "error", "failed",
            f"Architecture contains multiple components with identifier '{identifier}'.",
            affected=[str(architecture.id), identifier], resolution="Assign a unique stable identifier to each component.",
        ))
    missing_id = [component for component in rows if not _component_id(component)]
    for component in missing_id:
        findings.append(_finding(
            "ARCH_COMPONENT_MISSING_ID", "Component identifier is missing", category, "warning", "needs_clarification",
            f"Architecture component '{_text(component.get('name')) or '(unnamed)'}' has no stable identifier.",
            affected=[str(architecture.id)], resolution="Add an identifier so dependencies, diagrams, and traceability can resolve the component.",
        ))
    names: dict[str, list[str]] = defaultdict(list)
    for component in rows:
        name = _text(component.get("name"))
        identifier = _component_id(component)
        if name:
            names[name.casefold()].append(identifier or name)
        if not _text(component.get("responsibility")):
            findings.append(_finding(
                "ARCH_COMPONENT_RESPONSIBILITY_MISSING", "Component responsibility is missing", category, "warning", "needs_clarification",
                f"Architecture component '{identifier or name or '(unnamed)'}' has no recorded responsibility.",
                affected=[str(architecture.id), identifier],
                resolution="Record the component's responsibility before relying on requirement coverage.",
            ))
    for name, component_ids in names.items():
        if len(component_ids) > 1:
            findings.append(_finding(
                "ARCH_COMPONENT_DUPLICATE_NAME", "Component names are duplicated", category, "warning", "warning",
                f"Multiple architecture components use the name '{name}'.",
                affected=[str(architecture.id), *component_ids],
                resolution="Confirm that the components are distinct and use stable identifiers in references.",
            ))

    graph: dict[str, set[str]] = {identifier: set() for identifier in by_id}
    used: set[str] = set()
    spec = _dict(architecture.specification)
    interfaces = _records(spec.get("interfaces"))
    flows = _records(spec.get("data_flows"))
    for component in rows:
        source = _component_id(component)
        for target in _strings(component.get("dependencies")):
            if target not in by_id:
                findings.append(_finding(
                    "ARCH_DEPENDENCY_INVALID_TARGET", "Dependency target is missing", category, "error", "failed",
                    f"Component '{source or _text(component.get('name'))}' depends on unknown component '{target}'.",
                    affected=[str(architecture.id), source], resolution="Correct the dependency target to an existing component identifier.",
                ))
            elif target == source:
                findings.append(_finding(
                    "ARCH_DEPENDENCY_SELF_REFERENCE", "Component depends on itself", category, "error", "failed",
                    f"Component '{source}' has a self-dependency.",
                    affected=[str(architecture.id), source], resolution="Remove the self-reference or model the intended internal behavior explicitly.",
                ))
            elif source in graph:
                graph[source].add(target)
                used.update((source, target))

    for item in interfaces:
        source = _text(item.get("source_component_id"))
        target = _text(item.get("target_component_id"))
        identifier = _text(item.get("identifier"))
        if source in by_id and target in by_id:
            used.update((source, target))
            if source != target and target not in graph.get(source, set()):
                findings.append(_finding(
                    "ARCH_INTERFACE_DEPENDENCY_UNDECLARED", "Interface dependency is not listed",
                    "interfaces_data_flows", "warning", "warning",
                    f"Interface '{identifier or _text(item.get('name'))}' connects '{source}' to '{target}', but that dependency is not listed on the source component.",
                    affected=[str(architecture.id), identifier, source, target],
                    requirements=_strings(item.get("related_requirement_ids")),
                    resolution="Confirm whether this relationship belongs in the source component's dependencies.",
                    evidence="An interface endpoint exists; dependency semantics should be reviewed by the design owner.",
                ))
    for item in flows:
        source = _text(item.get("source_component_id"))
        target = _text(item.get("target_component_id"))
        identifier = _text(item.get("identifier"))
        if source in by_id and target in by_id:
            used.update((source, target))
            if source != target and target not in graph.get(source, set()):
                findings.append(_finding(
                    "ARCH_FLOW_DEPENDENCY_UNDECLARED", "Data-flow dependency is not listed",
                    "interfaces_data_flows", "warning", "warning",
                    f"Data flow '{identifier or _text(item.get('name'))}' connects '{source}' to '{target}', but that dependency is not listed on the source component.",
                    affected=[str(architecture.id), identifier, source, target],
                    requirements=_strings(item.get("related_requirement_ids")),
                    resolution="Review whether the data-flow endpoint should also be represented as a component dependency.",
                ))

    for cycle in _directed_cycles(graph):
        findings.append(_finding(
            "ARCH_DEPENDENCY_CYCLE_REVIEW", "Dependency cycle requires architecture-rule review",
            category, "info", "warning",
            f"Stored component dependencies contain a cycle: {' → '.join(cycle)}. No project rule declares all cycles invalid.",
            affected=[str(architecture.id), *cycle],
            resolution="Confirm whether the cycle is permitted by the architecture pattern; break it only if project rules prohibit it.",
            evidence="Cycle detection follows declared component.dependencies edges only.",
        ))
    traced_components = _traceable_component_ids(context)
    used.update(traced_components)
    for identifier in sorted(set(by_id) - used):
        findings.append(_finding(
            "ARCH_COMPONENT_ORPHANED", "Component has no recorded connections or traceability",
            category, "info", "warning",
            f"Component '{identifier}' has no dependency, interface, data-flow, or requirement-traceability link.",
            affected=[str(architecture.id), identifier],
            resolution="Confirm whether the component is intentionally standalone or add its actual relationships.",
        ))
    if not rows:
        findings.append(_finding(
            "ARCH_COMPONENTS_EMPTY", "Architecture has no structured components",
            category, "warning", "needs_clarification",
            "The selected architecture contains no structured component records to validate.",
            affected=[str(architecture.id)], resolution="Add architecture components or document why this architecture has none.",
        ))
    return findings


def _directed_cycles(graph: Mapping[str, set[str]]) -> list[list[str]]:
    state: dict[str, int] = {}
    stack: list[str] = []
    found: list[list[str]] = []
    seen: set[tuple[str, ...]] = set()

    def visit(node: str) -> None:
        state[node] = 1
        stack.append(node)
        for neighbour in sorted(graph.get(node, set())):
            if neighbour not in graph:
                continue
            if state.get(neighbour, 0) == 0:
                visit(neighbour)
            elif state.get(neighbour) == 1:
                start = stack.index(neighbour)
                cycle = stack[start:] + [neighbour]
                core = cycle[:-1]
                smallest = min(range(len(core)), key=lambda index: core[index])
                normalized = tuple(core[smallest:] + core[:smallest])
                if normalized not in seen:
                    seen.add(normalized)
                    found.append(list(normalized) + [normalized[0]])
        stack.pop()
        state[node] = 2

    for node in sorted(graph):
        if state.get(node, 0) == 0:
            visit(node)
    return found


def _traceable_component_ids(context: ConsistencyContext) -> set[str]:
    architecture = context.architecture
    if architecture is None:
        return set()
    by_id, by_name = _component_indexes(architecture)
    refs: set[str] = set()
    for trace in _architecture_traceability(context):
        for element in _strings(trace.get("architectural_elements")):
            resolved = _resolve_component(element, by_id, by_name)
            if resolved:
                refs.add(resolved)
    return refs


def _validate_interfaces_and_flows(context: ConsistencyContext) -> list[ConsistencyFinding]:
    architecture = context.architecture
    if architecture is None:
        return []
    findings: list[ConsistencyFinding] = []
    spec = _dict(architecture.specification)
    by_id, _ = _component_indexes(architecture)
    requirement_by_id, requirement_by_code = _requirement_indexes(context)
    for field, kind, id_field in (
        ("interfaces", "interface", "identifier"),
        ("data_flows", "data flow", "identifier"),
    ):
        records = _records(spec.get(field))
        ids = [_text(item.get(id_field)) for item in records]
        duplicates = sorted({item for item in ids if item and ids.count(item) > 1})
        for identifier in duplicates:
            findings.append(_finding(
                "ARCH_INTERFACE_DUPLICATE_ID" if field == "interfaces" else "ARCH_FLOW_DUPLICATE_ID",
                f"{kind.title()} identifier is duplicated", "interfaces_data_flows", "error", "failed",
                f"Architecture contains multiple {field.replace('_', ' ')} with identifier '{identifier}'.",
                affected=[str(architecture.id), identifier], resolution="Assign unique identifiers to each record.",
            ))
        for record in records:
            if not _text(record.get(id_field)):
                findings.append(_finding(
                    "ARCH_INTERFACE_MISSING_ID" if field == "interfaces" else "ARCH_FLOW_MISSING_ID",
                    f"{kind.title()} identifier is missing", "interfaces_data_flows", "warning", "needs_clarification",
                    f"An architecture {kind} has no stable identifier.",
                    affected=[str(architecture.id)],
                    resolution="Add a stable identifier so UML, traceability, and impact analysis can reference this record.",
                ))
        for record in records:
            identifier = _text(record.get(id_field))
            for reference in _strings(record.get("related_requirement_ids")):
                requirement = _resolve_requirement(reference, requirement_by_id, requirement_by_code)
                if requirement is None:
                    findings.append(_finding(
                        "ARCH_LINK_INVALID_REQUIREMENT", "Interface or flow references an unknown requirement",
                        "interfaces_data_flows", "error", "failed",
                        f"{kind.title()} '{identifier}' references unknown requirement '{reference}'.",
                        affected=[str(architecture.id), identifier], requirements=[reference],
                        resolution="Use an existing project requirement UUID or code.",
                    ))
                elif requirement.status is not RequirementStatus.APPROVED:
                    findings.append(_finding(
                        "ARCH_LINK_REQUIREMENT_NOT_APPROVED", "Interface or flow requirement is not approved",
                        "interfaces_data_flows", "warning", "warning",
                        f"{kind.title()} '{identifier}' links requirement '{requirement.requirement_code}', currently '{requirement.status.value}'.",
                        affected=[str(architecture.id), identifier, str(requirement.id)], requirements=[str(requirement.id)],
                        resolution="Review the requirement's current approval status.",
                    ))
            for endpoint_field in ("source_component_id", "target_component_id"):
                endpoint = _text(record.get(endpoint_field))
                if endpoint not in by_id:
                    findings.append(_finding(
                        "ARCH_INTERFACE_INVALID_ENDPOINT" if field == "interfaces" else "ARCH_DATA_FLOW_INVALID_ENDPOINT",
                        f"{kind.title()} endpoint is missing", "interfaces_data_flows", "error", "failed",
                        f"{kind.title()} '{identifier}' references unknown component '{endpoint}'.",
                        affected=[str(architecture.id), identifier], resolution="Point the endpoint at an existing component identifier.",
                    ))
    for component in _component_rows(architecture):
        component_id = _component_id(component)
        for interface_name in _strings(component.get("interfaces")):
            known = {
                _text(item.get("identifier")) for item in _records(spec.get("interfaces"))
            } | {
                _text(item.get("name")) for item in _records(spec.get("interfaces"))
            }
            if interface_name not in known:
                findings.append(_finding(
                    "ARCH_COMPONENT_INTERFACE_MISSING", "Component references a missing interface",
                    "interfaces_data_flows", "error", "failed",
                    f"Component '{component_id}' references interface '{interface_name}', which is not defined in architecture.interfaces.",
                    affected=[str(architecture.id), component_id],
                    resolution="Define the interface or correct/remove the component's interface reference.",
                ))
    return findings


def _validate_architecture_decisions(context: ConsistencyContext) -> list[ConsistencyFinding]:
    category: ValidationCategory = "component_dependencies"
    architecture = context.architecture
    if architecture is None:
        return []
    spec = _dict(architecture.specification)
    classified: dict[str, set[str]] = defaultdict(set)
    collections = ("assumptions", "technical_risks", "unresolved_decisions", "security_design", "scalability_design", "integrations")
    for field in collections:
        for statement in _records(spec.get(field)):
            text = _text(statement.get("statement"))
            classification = _text(statement.get("classification"))
            if text and classification:
                classified[text.casefold()].add(classification)
    findings: list[ConsistencyFinding] = []
    for statement, classifications in classified.items():
        if len(classifications) > 1:
            findings.append(_finding(
                "ARCH_DECISION_CLASSIFICATION_CONFLICT", "Architecture statements have conflicting classifications",
                category, "warning", "warning",
                f"The same architecture statement is classified in multiple ways: {', '.join(sorted(classifications))}.",
                affected=[str(architecture.id)],
                resolution="Review the statement classification and keep its stakeholder decision status unambiguous.",
                evidence=statement,
            ))
    return findings


def _validate_uml(context: ConsistencyContext) -> list[ConsistencyFinding]:
    category: ValidationCategory = "architecture_to_uml"
    findings: list[ConsistencyFinding] = []
    if not context.diagrams:
        return [_finding(
            "UML_NO_DIAGRAMS", "No saved UML diagrams to compare", category, "info", "passed",
            "No saved diagrams are available for architecture-to-UML consistency checks.",
            affected=[str(context.project.id)],
        )]
    architecture = context.architecture
    if architecture is None:
        findings.append(_finding(
            "UML_NO_SELECTED_ARCHITECTURE", "No architecture selected", category, "warning", "needs_clarification",
            "Saved diagrams cannot be compared with architecture components because no architecture was selected.",
            affected=[str(context.project.id)], resolution="Select a saved architecture to compare linked diagrams.",
        ))
    component_by_id, component_by_name = _component_indexes(architecture)
    architecture_id = str(architecture.id) if architecture else ""
    for diagram in context.diagrams:
        diagram_id = str(diagram.id)
        attached_id = str(diagram.architecture_id) if diagram.architecture_id else ""
        if attached_id and attached_id not in context.all_architectures_by_id:
            findings.append(_finding(
                "UML_ARCHITECTURE_REFERENCE_MISSING", "Diagram architecture reference is unavailable",
                category, "error", "failed",
                f"Diagram '{diagram.name}' references architecture '{attached_id}', which is not available in this project.",
                affected=[diagram_id, attached_id], resolution="Link the diagram to an architecture in this project.",
            ))
            continue
        linked_architecture = context.all_architectures_by_id.get(attached_id) if attached_id else None
        if linked_architecture is not None and linked_architecture.project_id != context.project.id:
            findings.append(_finding(
                "UML_CROSS_PROJECT_ARCHITECTURE", "Diagram links to another project's architecture",
                category, "critical", "failed",
                f"Diagram '{diagram.name}' is linked to an architecture outside its project.",
                affected=[diagram_id, attached_id], resolution="Correct the cross-project architecture reference.",
            ))
            continue
        if architecture is not None and attached_id and attached_id != architecture_id:
            findings.append(_finding(
                "UML_DIFFERENT_ARCHITECTURE_VERSION", "Diagram belongs to a different architecture",
                category, "info", "passed",
                f"Diagram '{diagram.name}' is linked to another saved architecture and was not compared to the selected architecture.",
                affected=[diagram_id, attached_id, architecture_id],
            ))
            continue
        if not attached_id:
            findings.append(_finding(
                "UML_ARCHITECTURE_LINK_MISSING", "Diagram has no architecture link",
                category, "warning", "needs_clarification",
                f"Diagram '{diagram.name}' is not linked to a saved architecture.",
                affected=[diagram_id], resolution="Link this diagram to the architecture it describes before relying on comparison results.",
            ))
        spec = _dict(diagram.specification)
        source_architecture_id = _text(spec.get("source_architecture_id"))
        if source_architecture_id and source_architecture_id not in context.all_architectures_by_id:
            findings.append(_finding(
                "UML_SPEC_ARCHITECTURE_UNKNOWN", "Diagram specification references an unknown architecture",
                category, "error", "failed",
                f"Diagram '{diagram.name}' has source_architecture_id '{source_architecture_id}' that is not in the project.",
                affected=[diagram_id, source_architecture_id], resolution="Regenerate or update the diagram source architecture reference.",
            ))
        elif architecture is not None and source_architecture_id and source_architecture_id != architecture_id:
            findings.append(_finding(
                "UML_SPEC_ARCHITECTURE_MISMATCH", "Diagram specification and selected architecture differ",
                category, "warning", "warning",
                f"Diagram '{diagram.name}' specification was generated from a different architecture identifier.",
                affected=[diagram_id, source_architecture_id, architecture_id],
                resolution="Confirm the diagram still represents this architecture or link it to its original architecture.",
            ))
        if diagram.diagram_type not in {
            DiagramType.USE_CASE, DiagramType.CLASS, DiagramType.SEQUENCE,
            DiagramType.ACTIVITY, DiagramType.COMPONENT, DiagramType.DEPLOYMENT,
        }:
            findings.append(_finding(
                "UML_LEGACY_TYPE_NOT_CHECKABLE", "Legacy diagram type is not structurally comparable",
                category, "info", "needs_clarification",
                f"Diagram '{diagram.name}' uses legacy type '{diagram.diagram_type.value}' without a supported canonical UML structure.",
                affected=[diagram_id], resolution="Review the legacy diagram manually or migrate it through a supported workflow.",
            ))
            continue
        findings.extend(_validate_type_specific_diagram(diagram, spec, architecture, component_by_id, component_by_name))
    return findings


def _validate_type_specific_diagram(
    diagram: Diagram,
    spec: Mapping[str, Any],
    architecture: Architecture | None,
    component_by_id: Mapping[str, Any],
    component_by_name: Mapping[str, list[str]],
) -> list[ConsistencyFinding]:
    category: ValidationCategory = "architecture_to_uml"
    diagram_id = str(diagram.id)
    findings: list[ConsistencyFinding] = []
    def error(rule: str, message: str, affected: Iterable[str] = (), resolution: str | None = None) -> None:
        findings.append(_finding(rule, rule.replace("_", " ").title(), category, "error", "failed", message, affected=[diagram_id, *affected], resolution=resolution))

    diagram_type = diagram.diagram_type
    id_collections = (
        "actors", "nodes", "classes", "relationships", "messages", "activities",
        "decision_branches", "components", "interfaces", "deployment_nodes", "connections",
    )
    identifiers: dict[str, list[str]] = defaultdict(list)
    for collection in id_collections:
        for item in _records(spec.get(collection)):
            identifier = _text(item.get("id"))
            if identifier:
                identifiers[identifier].append(collection)
    for identifier, collections in identifiers.items():
        if len(collections) > 1:
            error(
                "UML_DUPLICATE_IDENTIFIER",
                f"Diagram '{diagram.name}' reuses identifier '{identifier}' across {', '.join(collections)}.",
                [identifier],
                "Assign a globally unique identifier to each canonical UML element and relationship.",
            )

    if diagram_type is DiagramType.USE_CASE:
        actors = _records(spec.get("actors"))
        use_cases = _records(spec.get("nodes"))
        actor_ids = {_text(item.get("id")) for item in actors}
        use_case_ids = {_text(item.get("id")) for item in use_cases}
        if not actors:
            error("UML_USE_CASE_ACTOR_MISSING", f"Use case diagram '{diagram.name}' has no actor.", resolution="Add an actor only if supported by the requirements.")
        if not use_cases:
            error("UML_USE_CASE_ELEMENT_MISSING", f"Use case diagram '{diagram.name}' has no use-case node.", resolution="Add a use-case node for the represented behavior.")
        for relation in _records(spec.get("relationships")):
            endpoints = {_text(relation.get("source_id")), _text(relation.get("target_id"))}
            if not (endpoints & actor_ids and endpoints & use_case_ids):
                error("UML_USE_CASE_ASSOCIATION_ENDPOINT", f"Use case association '{_text(relation.get('id'))}' must connect an actor to a use-case node.", [ _text(relation.get("id")) ], "Connect an actor endpoint to a use-case node endpoint.")
    elif diagram_type is DiagramType.CLASS:
        classes = _records(spec.get("classes"))
        class_ids = {_text(item.get("id")) for item in classes}
        if not classes:
            error("UML_CLASS_ELEMENT_MISSING", f"Class diagram '{diagram.name}' has no class.")
        for relation in _records(spec.get("relationships")):
            for endpoint in (_text(relation.get("source_id")), _text(relation.get("target_id"))):
                if endpoint not in class_ids:
                    error("UML_CLASS_RELATIONSHIP_ENDPOINT", f"Class relationship '{_text(relation.get('id'))}' references non-class or missing endpoint '{endpoint}'.", [_text(relation.get("id")), endpoint], "Update the relationship to reference two existing class identifiers.")
    elif diagram_type is DiagramType.SEQUENCE:
        messages = _records(spec.get("messages"))
        participants = {_text(item.get("id")) for item in _records(spec.get("nodes"))}
        if not messages:
            error("UML_SEQUENCE_MESSAGE_MISSING", f"Sequence diagram '{diagram.name}' has no messages.")
        if not participants and _records(spec.get("messages")):
            error("UML_SEQUENCE_PARTICIPANTS_MISSING", f"Sequence diagram '{diagram.name}' has messages but no participant records.", resolution="Define sequence participants using canonical nodes before connecting messages.")
        for message in messages:
            for endpoint in (_text(message.get("source_id")), _text(message.get("target_id"))):
                if endpoint not in participants:
                    error("UML_SEQUENCE_PARTICIPANT_UNDEFINED", f"Sequence message '{_text(message.get('id'))}' references undefined participant '{endpoint}'.", [_text(message.get("id")), endpoint], "Add the participant to nodes or correct the message endpoint.")
    elif diagram_type is DiagramType.ACTIVITY:
        activities = _records(spec.get("activities"))
        activity_ids = {_text(item.get("id")) for item in activities}
        if not activities:
            error("UML_ACTIVITY_ELEMENT_MISSING", f"Activity diagram '{diagram.name}' has no activities.")
        for activity in activities:
            for endpoint in _strings(activity.get("next_ids")):
                if endpoint not in activity_ids:
                    error("UML_ACTIVITY_FLOW_ENDPOINT", f"Activity '{_text(activity.get('id'))}' flows to missing activity '{endpoint}'.", [_text(activity.get("id")), endpoint], "Correct the next_ids reference.")
        for branch in _records(spec.get("decision_branches")):
            source = _text(branch.get("decision_activity_id"))
            target = _text(branch.get("target_activity_id"))
            source_activity = next((item for item in activities if _text(item.get("id")) == source), None)
            if source not in activity_ids or target not in activity_ids or not source_activity or _text(source_activity.get("kind")) != "decision":
                error("UML_ACTIVITY_DECISION_BRANCH_ENDPOINT", f"Decision branch '{_text(branch.get('id'))}' must connect an existing decision activity to an existing activity.", [_text(branch.get("id")), source, target], "Update the branch endpoints and ensure its source activity has kind 'decision'.")
    elif diagram_type is DiagramType.COMPONENT:
        diagram_components = _records(spec.get("components"))
        diagram_interfaces = _records(spec.get("interfaces"))
        local_ids = {
            _text(item.get("id"))
            for item in (*diagram_components, *diagram_interfaces)
            if _text(item.get("id"))
        }
        if not diagram_components:
            error("UML_COMPONENT_ELEMENT_MISSING", f"Component diagram '{diagram.name}' has no components.")
        local_interface_ids = {_text(item.get("id")) for item in diagram_interfaces}
        for component in diagram_components:
            identifier = _text(component.get("id"))
            for interface_id in _strings(component.get("interface_ids")):
                if interface_id not in local_interface_ids:
                    error("UML_COMPONENT_INTERFACE_UNDEFINED", f"Component '{identifier}' references undefined diagram interface '{interface_id}'.", [identifier, interface_id], "Define the interface in this diagram or correct the interface_ids reference.")
        for connection in _records(spec.get("connections")):
            for endpoint in (_text(connection.get("source_id")), _text(connection.get("target_id"))):
                if endpoint not in local_ids:
                    error("UML_COMPONENT_CONNECTION_ENDPOINT", f"Component connection '{_text(connection.get('id'))}' references undefined endpoint '{endpoint}'.", [_text(connection.get("id")), endpoint], "Connect the relationship to a defined component or interface.")
        if architecture is None:
            findings.append(_finding(
                "UML_COMPONENT_COMPARISON_UNAVAILABLE", "Architecture components are unavailable",
                category, "warning", "needs_clarification",
                f"Component diagram '{diagram.name}' cannot be compared to architecture components.",
                affected=[diagram_id], resolution="Select an architecture with structured component records.",
            ))
        else:
            for component in diagram_components:
                identifier = _text(component.get("id"))
                name = _text(component.get("name"))
                resolved = identifier if identifier in component_by_id else _resolve_component(name, component_by_id, component_by_name)
                if resolved is None:
                    error(
                        "UML_COMPONENT_NOT_IN_ARCHITECTURE",
                        f"Diagram component '{name or identifier}' does not match an architecture component identifier or unique name.",
                        [identifier], "Align the diagram component with an architecture component or update the architecture first.",
                    )
                elif identifier != resolved:
                    findings.append(_finding(
                        "UML_COMPONENT_IDENTIFIER_MISMATCH", "Component identifiers differ between UML and architecture",
                        category, "warning", "warning",
                        f"Diagram component '{name}' uses identifier '{identifier}', while the matching architecture component uses '{resolved}'.",
                        affected=[diagram_id, identifier, str(architecture.id), resolved],
                        resolution="Use the same stable component identifier in both records.",
                        evidence="A unique name match was found; this is a naming mismatch, not proof of a behavioral inconsistency.",
                    ))
                known_interfaces = {
                    _text(item.get("identifier"))
                    for item in _records(_dict(architecture.specification).get("interfaces"))
                }
                for interface_id in _strings(component.get("interface_ids")):
                    if interface_id not in known_interfaces:
                        error(
                            "UML_COMPONENT_INTERFACE_UNKNOWN",
                            f"Diagram component '{name or identifier}' references unknown architecture interface '{interface_id}'.",
                            [identifier, interface_id],
                            "Link the component to an interface identifier present in the selected architecture.",
                        )
            architecture_ids = set(component_by_id)
            diagram_component_ids = {_text(item.get("id")) for item in diagram_components}
            for missing in sorted(architecture_ids - diagram_component_ids):
                findings.append(_finding(
                    "UML_COMPONENT_NOT_SHOWN", "Architecture component is not shown in this diagram",
                    category, "info", "warning",
                    f"Architecture component '{missing}' is not present in diagram '{diagram.name}'. This is not necessarily a defect because diagrams may be scoped.",
                    affected=[diagram_id, str(architecture.id), missing],
                    resolution="Confirm the diagram's intended scope before adding omitted components.",
                ))
    elif diagram_type is DiagramType.DEPLOYMENT:
        deployment_nodes = _records(spec.get("deployment_nodes"))
        deployment_ids = {_text(item.get("id")) for item in deployment_nodes}
        if not deployment_nodes:
            error("UML_DEPLOYMENT_NODE_MISSING", f"Deployment diagram '{diagram.name}' has no deployment nodes.")
        for connection in _records(spec.get("connections")):
            for endpoint in (_text(connection.get("source_id")), _text(connection.get("target_id"))):
                if endpoint not in deployment_ids:
                    error("UML_DEPLOYMENT_CONNECTION_ENDPOINT", f"Deployment connection '{_text(connection.get('id'))}' references undefined node '{endpoint}'.", [_text(connection.get("id")), endpoint], "Connect deployment relationships to defined deployment-node identifiers.")
        deployment = _dict(_dict(architecture.specification).get("deployment_design")) if architecture else {}
        if not _text(deployment.get("approach")):
            findings.append(_finding(
                "UML_DEPLOYMENT_ARCHITECTURE_UNSPECIFIED", "Deployment architecture is not detailed",
                category, "warning", "needs_clarification",
                f"Deployment diagram '{diagram.name}' cannot be checked against a structured deployment design because the architecture has no deployment approach.",
                affected=[diagram_id, str(architecture.id) if architecture else ""],
                resolution="Document the deployment approach or review deployment consistency manually.",
            ))
        else:
            findings.append(_finding(
                "UML_DEPLOYMENT_DATA_LIMITED", "Deployment comparison is limited by the architecture schema",
                category, "info", "needs_clarification",
                "The architecture schema stores deployment approach and technologies, but no structured deployment nodes or artifacts for endpoint comparison.",
                affected=[diagram_id, str(architecture.id) if architecture else ""],
                resolution="Review deployment nodes against the documented approach; this engine cannot verify node-to-node correspondence.",
                evidence=f"Recorded deployment approach: {_text(deployment.get('approach'))[:1200]}",
            ))
    return findings


def _validate_requirement_uml(context: ConsistencyContext) -> list[ConsistencyFinding]:
    category: ValidationCategory = "requirements_to_uml"
    findings: list[ConsistencyFinding] = []
    by_id, by_code = _requirement_indexes(context)
    approved_ids = {str(item.id) for item in context.approved_requirements}
    linked: dict[str, list[Diagram]] = defaultdict(list)
    for diagram in context.diagrams:
        refs = _strings(_dict(diagram.specification).get("source_requirement_ids"))
        if not refs:
            findings.append(_finding(
                "UML_REQUIREMENT_TRACE_MISSING", "Diagram has no source requirement links",
                category, "warning", "warning",
                f"Diagram '{diagram.name}' has no source_requirement_ids.",
                affected=[str(diagram.id)], resolution="Add approved requirement identifiers where this diagram is intended to trace to requirements.",
            ))
        for reference in refs:
            requirement = by_id.get(reference) or by_code.get(reference)
            if requirement is None:
                findings.append(_finding(
                    "UML_REQUIREMENT_TRACE_UNKNOWN", "Diagram references an unknown requirement",
                    category, "error", "failed",
                    f"Diagram '{diagram.name}' references unknown requirement '{reference}'.",
                    affected=[str(diagram.id)], requirements=[reference],
                    resolution="Replace the reference with a requirement UUID that belongs to this project.",
                ))
            elif str(requirement.id) not in approved_ids:
                findings.append(_finding(
                    "UML_REQUIREMENT_NOT_APPROVED", "Diagram requirement is not currently approved",
                    category, "warning", "warning",
                    f"Diagram '{diagram.name}' references requirement '{requirement.requirement_code}', currently '{requirement.status.value}'.",
                    affected=[str(diagram.id), str(requirement.id)], requirements=[str(requirement.id)],
                    resolution="Re-review the requirement and its diagram traceability before relying on the link.",
                ))
            else:
                linked[str(requirement.id)].append(diagram)
    for requirement in context.approved_requirements:
        requirement_id = str(requirement.id)
        if requirement_id not in linked:
            findings.append(_finding(
                "REQ_UML_NOT_REFERENCED", "Approved requirement is not linked from a UML diagram",
                category, "info", "warning",
                f"Approved requirement '{requirement.requirement_code}' is not referenced by any saved UML diagram.",
                affected=[requirement_id], requirements=[requirement_id],
                resolution="Confirm whether this requirement needs a UML view; not every requirement requires a diagram.",
            ))
    return findings


_REQUIREMENT_SIGNALS: tuple[tuple[str, tuple[str, ...], tuple[str, ...], str], ...] = (
    ("authentication", ("authentication", "authenticate", "identity provider", "login", "credentials"), ("security_design", "backend"), "security"),
    ("authorization", ("authorization", "authorize", "access control", "permissions", "role-based"), ("security_design", "backend"), "security"),
    ("data_protection", ("encryption", "encrypt", "privacy", "personal data", "data protection", "confidential"), ("security_design", "database", "backend"), "security"),
    ("audit_logging", ("audit log", "audit trail", "audit logging", "logging"), ("security_design", "backend"), "security"),
    ("availability", ("availability", "uptime", "failover", "redundancy"), ("scalability_design", "deployment_design", "backend"), "availability"),
    ("performance", ("performance", "latency", "throughput", "response time", "response-time"), ("scalability_design", "backend", "database"), "performance"),
    ("reliability", ("reliability", "reliable", "fault tolerant", "fault-tolerant", "resilience", "retry"), ("scalability_design", "deployment_design", "backend"), "reliability"),
    ("scalability", ("scalability", "scalable", "scale horizontally", "horizontal scaling"), ("scalability_design", "deployment_design", "backend"), "scalability"),
    ("backup_recovery", ("backup", "recovery", "restore", "disaster recovery"), ("deployment_design", "database", "security_design"), "recovery"),
)


def _validate_security_nfr(context: ConsistencyContext) -> list[ConsistencyFinding]:
    category: ValidationCategory = "security_non_functional"
    architecture = context.architecture
    findings: list[ConsistencyFinding] = []
    if architecture is None:
        relevant = [item for item in context.approved_requirements if item.requirement_type.value == "non_functional"]
        if relevant:
            findings.append(_finding(
                "NFR_NO_ARCHITECTURE", "Non-functional requirements need architecture review",
                category, "warning", "needs_clarification",
                "Security and non-functional requirements cannot be checked against a missing architecture.",
                affected=[str(context.project.id)], requirements=[str(item.id) for item in relevant],
                resolution="Select an architecture and document the corresponding operational/security design where applicable.",
            ))
        return findings
    spec = _dict(architecture.specification)
    by_id, by_code = _requirement_indexes(context)
    linked_requirement_ids = set()
    for component in _component_rows(architecture):
        linked_requirement_ids.update(
            str(requirement.id)
            for reference in _component_requirement_references(component)
            if (requirement := _resolve_requirement(reference, by_id, by_code)) is not None
        )
    for trace in _architecture_traceability(context):
        reference = _text(trace.get("requirement_id")) or _text(trace.get("requirement_code"))
        requirement = _resolve_requirement(reference, by_id, by_code)
        if requirement:
            linked_requirement_ids.add(str(requirement.id))
    for field in ("interfaces", "data_flows"):
        for item in _records(spec.get(field)):
            for reference in _strings(item.get("related_requirement_ids")):
                requirement = _resolve_requirement(reference, by_id, by_code)
                if requirement:
                    linked_requirement_ids.add(str(requirement.id))

    architecture_text: dict[str, str] = {}
    for field in ("security_design", "scalability_design", "backend", "database", "deployment_design"):
        value = spec.get(field)
        if isinstance(value, list):
            content = " ".join(_text(item.get("statement")) for item in _records(value))
        elif isinstance(value, Mapping):
            content = " ".join([_text(value.get("approach")), *[_text(item.get("name")) + " " + _text(item.get("rationale")) for item in _records(value.get("technologies"))]])
        else:
            content = ""
        architecture_text[field] = content.casefold()
    for requirement in context.approved_requirements:
        statement = f"{requirement.title} {requirement.description}".casefold()
        for signal_name, keywords, fields, design_area in _REQUIREMENT_SIGNALS:
            if not any(keyword in statement for keyword in keywords):
                continue
            evidence_fields = [field for field in fields if any(keyword in architecture_text.get(field, "") for keyword in keywords)]
            requirement_id = str(requirement.id)
            if not evidence_fields:
                findings.append(_finding(
                    f"NFR_{signal_name.upper()}_NO_DESIGN_EVIDENCE", f"{signal_name.replace('_', ' ').title()} design evidence is missing",
                    category, "warning", "needs_clarification",
                    f"Approved requirement '{requirement.requirement_code}' indicates {signal_name.replace('_', ' ')}, but the selected architecture does not record corresponding terms in {design_area} design metadata.",
                    affected=[str(architecture.id), requirement_id], requirements=[requirement_id],
                    resolution="Ask stakeholders for the relevant design details and record them in the appropriate architecture section.",
                    evidence="Keyword matching only identifies a review area; it does not assess adequacy or prove implementation.",
                ))
            elif requirement_id not in linked_requirement_ids:
                findings.append(_finding(
                    f"NFR_{signal_name.upper()}_TRACEABILITY_MISSING", f"{signal_name.replace('_', ' ').title()} design is not traced to the requirement",
                    category, "warning", "warning",
                    f"Architecture metadata mentions {signal_name.replace('_', ' ')}, but no component, interface, data flow, or traceability record links it to requirement '{requirement.requirement_code}'.",
                    affected=[str(architecture.id), requirement_id], requirements=[requirement_id],
                    resolution="Add an explicit requirement-to-architecture mapping and rationale.",
                    evidence=f"Matching architecture fields: {', '.join(evidence_fields)}. Text presence is not proof of coverage.",
                ))
            else:
                findings.append(_finding(
                    f"NFR_{signal_name.upper()}_REPRESENTED", f"{signal_name.replace('_', ' ').title()} has traceable design metadata",
                    category, "info", "passed",
                    f"Requirement '{requirement.requirement_code}' has an architecture traceability link and related {signal_name.replace('_', ' ')} design text.",
                    affected=[str(architecture.id), requirement_id], requirements=[requirement_id],
                    evidence=f"Matching architecture fields: {', '.join(evidence_fields)}. This structural association does not establish security or operational adequacy.",
                ))
    return findings


VALIDATION_RULES: tuple[ValidationRule, ...] = (
    ValidationRule("REQ_ARCH_TRACEABILITY", "Requirements-to-architecture coverage", "Check approved requirement links and architecture element targets.", "requirements_to_architecture", "warning", ("requirement", "architecture"), _validate_requirement_architecture),
    ValidationRule("ARCH_COMPONENT_GRAPH", "Component identifiers and dependencies", "Check component identity, responsibilities, dependencies, cycles, and orphan records.", "component_dependencies", "error", ("architecture",), _validate_component_graph),
    ValidationRule("ARCH_INTERFACES_DATA_FLOWS", "Interface and data-flow endpoints", "Check structured endpoint and requirement references.", "interfaces_data_flows", "error", ("architecture",), _validate_interfaces_and_flows),
    ValidationRule("ARCH_DECISION_CLASSIFICATION", "Architecture decision classification", "Detect contradictory classifications of identical architecture statements.", "component_dependencies", "warning", ("architecture",), _validate_architecture_decisions),
    ValidationRule("UML_ARCHITECTURE_STRUCTURE", "Architecture-to-UML consistency", "Compare each supported UML type against its own canonical endpoints and architecture links.", "architecture_to_uml", "error", ("architecture", "diagram"), _validate_uml),
    ValidationRule("UML_REQUIREMENT_TRACEABILITY", "Requirements-to-UML traceability", "Check diagram requirement references against current project requirements.", "requirements_to_uml", "warning", ("requirement", "diagram"), _validate_requirement_uml),
    ValidationRule("SECURITY_NFR_COVERAGE", "Security and non-functional design references", "Identify keyword-indicated security and operational concerns and traceable architecture text.", "security_non_functional", "warning", ("requirement", "architecture"), _validate_security_nfr),
)


def get_validation_rules() -> tuple[ValidationRule, ...]:
    return VALIDATION_RULES


def evaluate_consistency(context: ConsistencyContext) -> tuple[list[ConsistencyCategoryResult], list[ConsistencyFinding], RequirementCoverageReport, ValidationStatus]:
    findings: list[ConsistencyFinding] = []
    by_category: dict[ValidationCategory, list[ConsistencyFinding]] = defaultdict(list)
    for rule in VALIDATION_RULES:
        rule_findings = rule.execute(context)
        findings.extend(rule_findings)
        by_category[rule.category].extend(rule_findings)
    coverage = context.coverage or _coverage_report([], 0)
    categories = [
        ConsistencyCategoryResult(category=category, status=_status(by_category.get(category, [])), findings=by_category.get(category, []))
        for category in (
            "requirements_to_architecture", "architecture_to_uml", "requirements_to_uml",
            "component_dependencies", "interfaces_data_flows", "security_non_functional",
        )
    ]
    return categories, findings, coverage, _status(findings)


def _status(findings: Iterable[ConsistencyFinding]) -> ValidationStatus:
    values = [item.status for item in findings]
    if "failed" in values:
        return "failed"
    if "needs_clarification" in values:
        return "needs_clarification"
    if "warning" in values:
        return "warning"
    return "passed"


def load_consistency_context(
    db: Session,
    project: Project,
    architecture_id: UUID | None = None,
) -> ConsistencyContext:
    requirements = list(db.scalars(
        select(Requirement).where(Requirement.project_id == project.id).order_by(Requirement.requirement_code, Requirement.id)
    ).all())
    architectures = list(db.scalars(
        select(Architecture).where(Architecture.project_id == project.id).order_by(Architecture.version, Architecture.created_at, Architecture.id)
    ).all())
    diagrams = list(db.scalars(
        select(Diagram).where(Diagram.project_id == project.id).order_by(Diagram.created_at, Diagram.id)
    ).all())
    if architecture_id is not None:
        architecture = next((item for item in architectures if item.id == architecture_id), None)
        if architecture is None:
            raise LookupError("architecture")
    else:
        architecture = max(architectures, key=lambda item: (item.version, item.created_at, str(item.id)), default=None)
    referenced_ids = {str(item.architecture_id) for item in diagrams if item.architecture_id}
    all_architectures = {str(item.id): item for item in architectures}
    missing_local_ids = referenced_ids - set(all_architectures)
    if missing_local_ids:
        foreign_architectures = db.scalars(select(Architecture).where(Architecture.id.in_(missing_local_ids))).all()
        all_architectures.update({str(item.id): item for item in foreign_architectures})
    return ConsistencyContext(project, requirements, architectures, architecture, diagrams, all_architectures)


def artifact_snapshot(context: ConsistencyContext) -> dict[str, Any]:
    return {
        "requirements": [
            {
                "id": str(item.id),
                "code": item.requirement_code,
                "status": item.status.value,
                "approved_at": item.approved_at.isoformat() if item.approved_at else None,
                "updated_at": item.updated_at.isoformat() if item.updated_at else None,
            }
            for item in context.requirements
        ],
        "architectures": [
            {
                "id": str(item.id),
                "version": item.version,
                "status": item.status.value,
                "updated_at": item.updated_at.isoformat() if item.updated_at else None,
            }
            for item in context.architectures
        ],
        "diagrams": [
            {
                "id": str(item.id),
                "version": item.version,
                "status": item.status.value,
                "architecture_id": str(item.architecture_id) if item.architecture_id else None,
                "updated_at": item.updated_at.isoformat() if item.updated_at else None,
            }
            for item in context.diagrams
        ],
    }


def artifact_versions(context: ConsistencyContext) -> list[ArtifactVersion]:
    versions = [
        ArtifactVersion(
            artifact_type="requirement",
            artifact_id=str(item.id),
            status=item.status.value,
            updated_at=item.updated_at,
        )
        for item in context.requirements
    ]
    versions.extend(
        ArtifactVersion(
            artifact_type="architecture",
            artifact_id=str(item.id),
            version=item.version,
            status=item.status.value,
            updated_at=item.updated_at,
        )
        for item in context.architectures
    )
    versions.extend(
        ArtifactVersion(
            artifact_type="diagram",
            artifact_id=str(item.id),
            version=item.version,
            status=item.status.value,
            updated_at=item.updated_at,
        )
        for item in context.diagrams
    )
    return versions


def run_project_consistency_validation(
    db: Session,
    project: Project,
    initiated_by: UUID,
    architecture_id: UUID | None = None,
) -> ConsistencyValidationReport:
    context = load_consistency_context(db, project, architecture_id)
    categories, findings, coverage, overall_status = evaluate_consistency(context)
    run_id = uuid4()
    validated_at = datetime.now(UTC)
    summary = _summary(overall_status, findings, coverage)
    report = ConsistencyValidationReport(
        id=run_id,
        project_id=project.id,
        architecture_id=context.architecture.id if context.architecture else None,
        initiated_by=initiated_by,
        status=overall_status,
        validated_at=validated_at,
        is_stale=False,
        artifact_versions=artifact_versions(context),
        categories=categories,
        findings=findings,
        coverage=coverage,
        summary=summary,
    )
    db.add(ConsistencyValidationRun(
        id=run_id,
        project_id=project.id,
        architecture_id=context.architecture.id if context.architecture else None,
        initiated_by=initiated_by,
        status=overall_status,
        result=report.model_dump(mode="json", exclude={"is_stale"}),
        artifact_snapshot=artifact_snapshot(context),
        created_at=validated_at,
    ))
    db.commit()
    return report


def list_project_consistency_reports(db: Session, project_id: UUID) -> list[ConsistencyValidationRun]:
    return list(db.scalars(
        select(ConsistencyValidationRun)
        .where(ConsistencyValidationRun.project_id == project_id)
        .order_by(ConsistencyValidationRun.created_at.desc(), ConsistencyValidationRun.id.desc())
    ).all())


def get_consistency_report(db: Session, report_id: UUID) -> ConsistencyValidationRun | None:
    return db.scalar(select(ConsistencyValidationRun).where(ConsistencyValidationRun.id == report_id))


def report_is_stale(db: Session, report: ConsistencyValidationRun) -> bool:
    project = db.scalar(select(Project).where(Project.id == report.project_id))
    if project is None:
        return True
    context = load_consistency_context(db, project, report.architecture_id)
    return artifact_snapshot(context) != report.artifact_snapshot


def report_response(db: Session, report: ConsistencyValidationRun) -> ConsistencyValidationReport:
    result = ConsistencyValidationReport.model_validate(report.result)
    result.is_stale = report_is_stale(db, report)
    return result


def analyze_change_impact(
    context: ConsistencyContext,
    *,
    requirement_id: UUID | None = None,
    component_id: str | None = None,
) -> ConsistencyImpactReport:
    architecture = context.architecture
    architecture_id = architecture.id if architecture else None
    confirmed: list[ChangeImpactItem] = []
    potential: list[ChangeImpactItem] = []
    by_id, by_name = _component_indexes(architecture)
    components = _component_rows(architecture)
    spec = _dict(architecture.specification) if architecture else {}
    interfaces = _records(spec.get("interfaces"))
    flows = _records(spec.get("data_flows"))
    diagrams = context.diagrams
    component_refs: set[str] = set()
    if requirement_id is not None:
        requirement = next((item for item in context.requirements if item.id == requirement_id), None)
        if requirement is None:
            raise LookupError("requirement")
        requirement_key = str(requirement.id)
        confirmed.append(ChangeImpactItem(
            artifact_type="requirement", artifact_id=requirement_key, name=requirement.requirement_code,
            relationship="change_target", evidence=f"Requirement is currently '{requirement.status.value}'.",
        ))
        for component in components:
            references = _component_requirement_references(component)
            if requirement_key in references or requirement.requirement_code in references:
                identifier = _component_id(component)
                component_refs.add(identifier)
                confirmed.append(ChangeImpactItem(
                    artifact_type="component", artifact_id=identifier, name=_text(component.get("name")) or identifier,
                    relationship="direct_requirement_link", evidence=f"Architecture component references requirement '{requirement.requirement_code}'.",
                ))
        for trace in _architecture_traceability(context):
            trace_requirement = _text(trace.get("requirement_id"))
            trace_code = _text(trace.get("requirement_code"))
            if trace_requirement == requirement_key or trace_code == requirement.requirement_code:
                for ref in _strings(trace.get("architectural_elements")):
                    resolved = _resolve_component(ref, by_id, by_name)
                    if resolved:
                        component_refs.add(resolved)
                        component = by_id[resolved]
                        confirmed.append(ChangeImpactItem(
                            artifact_type="component", artifact_id=resolved, name=_text(component.get("name")) or resolved,
                            relationship="architecture_traceability", evidence=f"Architecture traceability maps '{requirement.requirement_code}' to '{ref}'.",
                        ))
        for diagram in diagrams:
            refs = _strings(_dict(diagram.specification).get("source_requirement_ids"))
            if requirement_key in refs or requirement.requirement_code in refs:
                confirmed.append(ChangeImpactItem(
                    artifact_type="diagram", artifact_id=str(diagram.id), name=diagram.name,
                    relationship="direct_requirement_link", evidence=f"Diagram source_requirement_ids contains '{requirement_key}'.",
                ))
    if component_id is not None:
        resolved = component_id if component_id in by_id else _resolve_component(component_id, by_id, by_name)
        if resolved is None:
            raise LookupError("component")
        component_refs.add(resolved)
        component = by_id[resolved]
        confirmed.append(ChangeImpactItem(
            artifact_type="component", artifact_id=resolved, name=_text(component.get("name")) or resolved,
            relationship="change_target", evidence="Component is present in the selected architecture.",
        ))
        component_requirement_refs = _component_requirement_references(component)
        for requirement in context.requirements:
            if str(requirement.id) in component_requirement_refs or requirement.requirement_code in component_requirement_refs:
                confirmed.append(ChangeImpactItem(
                    artifact_type="requirement", artifact_id=str(requirement.id), name=requirement.requirement_code,
                    relationship="component_requirement_link", evidence=f"Component '{resolved}' explicitly references this requirement.",
                ))
        for trace in _architecture_traceability(context):
            if any(_resolve_component(ref, by_id, by_name) == resolved for ref in _strings(trace.get("architectural_elements"))):
                reference = _text(trace.get("requirement_id"))
                requirement = next((item for item in context.requirements if str(item.id) == reference), None)
                if requirement:
                    confirmed.append(ChangeImpactItem(
                        artifact_type="requirement", artifact_id=str(requirement.id), name=requirement.requirement_code,
                        relationship="architecture_traceability", evidence=f"Requirement traceability identifies component '{resolved}'.",
                    ))

    for diagram in diagrams:
        if _diagram_references_components(diagram, component_refs):
            confirmed.append(ChangeImpactItem(
                artifact_type="diagram", artifact_id=str(diagram.id), name=diagram.name,
                relationship="component_reference", evidence="The diagram's canonical component elements or endpoints reference an affected component identifier.",
            ))
    for collection, artifact_type, endpoint_fields in (
        (interfaces, "interface", ("source_component_id", "target_component_id")),
        (flows, "data_flow", ("source_component_id", "target_component_id")),
    ):
        for item in collection:
            endpoints = {_text(item.get(field)) for field in endpoint_fields}
            if endpoints & component_refs:
                confirmed.append(ChangeImpactItem(
                    artifact_type=artifact_type,
                    artifact_id=_text(item.get("identifier")),
                    name=_text(item.get("name")) or _text(item.get("identifier")),
                    relationship="architecture_endpoint",
                    evidence=f"Stored endpoints: {', '.join(sorted(endpoints))}.",
                ))

    if component_refs:
        direct_dependencies: set[str] = set()
        for component in components:
            source = _component_id(component)
            targets = set(_strings(component.get("dependencies")))
            if source in component_refs:
                direct_dependencies.update(targets)
            if targets & component_refs:
                direct_dependencies.add(source)
        for neighbour in sorted(direct_dependencies - component_refs):
            related = by_id.get(neighbour)
            if related:
                potential.append(ChangeImpactItem(
                    artifact_type="component", artifact_id=neighbour, name=_text(related.get("name")) or neighbour,
                    relationship="one_hop_dependency", evidence="A declared dependency connects this component to a confirmed affected component; transitive effects are not computed.",
                ))
    return ConsistencyImpactReport(
        project_id=context.project.id,
        requirement_id=requirement_id,
        architecture_id=architecture_id,
        component_id=component_id,
        confirmed_impacts=_dedupe_impacts(confirmed),
        potential_impacts=_dedupe_impacts(potential),
    )


def _diagram_references_components(diagram: Diagram, identifiers: set[str]) -> bool:
    if not identifiers:
        return False
    spec = _dict(diagram.specification)
    for field in ("components", "deployment_nodes", "classes", "nodes", "actors", "activities"):
        for item in _records(spec.get(field)):
            if _text(item.get("id")) in identifiers:
                return True
    for field in ("relationships", "messages", "connections"):
        for item in _records(spec.get(field)):
            if {_text(item.get("source_id")), _text(item.get("target_id"))} & identifiers:
                return True
    return False


def _dedupe_impacts(items: Iterable[ChangeImpactItem]) -> list[ChangeImpactItem]:
    unique: dict[tuple[str, str, str], ChangeImpactItem] = {}
    for item in items:
        unique.setdefault((item.artifact_type, item.artifact_id, item.relationship), item)
    return list(unique.values())


def _summary(status: ValidationStatus, findings: list[ConsistencyFinding], coverage: RequirementCoverageReport) -> str:
    return (
        f"Consistency status: {status}. "
        f"{len(findings)} finding(s); requirement representation coverage "
        f"{coverage.fully_covered_requirements}/{coverage.total_approved_requirements} approved requirements"
        + (f" ({coverage.coverage_percentage:.2f}%)." if coverage.coverage_percentage is not None else " (not calculated).")
        + " Coverage indicates traceable representation, not requirement satisfaction."
    )
