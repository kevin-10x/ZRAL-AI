from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.api.v1.routes.consistency import EDIT_ROLES
from app.api.v1.routes import consistency as consistency_routes
from app.dependencies.project import ProjectAccess, require_project_role
from app.models.entities import (
    Architecture,
    ConsistencyValidationRun,
    DesignStatus,
    Diagram,
    DiagramType,
    Project,
    ProjectStatus,
    Requirement,
    RequirementPriority,
    RequirementStatus,
    RequirementType,
    WorkspaceMember,
    WorkspaceRole,
)
from app.main import app
from app.services.consistency_validation import (
    ConsistencyContext,
    _build_coverage,
    _component_indexes,
    _validate_component_graph,
    _validate_requirement_uml,
    _validate_security_nfr,
    _validate_type_specific_diagram,
    _validate_uml,
    analyze_change_impact,
    artifact_snapshot,
    get_validation_rules,
    report_is_stale,
)


def _project() -> Project:
    return Project(
        id=uuid4(), workspace_id=uuid4(), created_by=uuid4(),
        name="Atlas", project_type="web", status=ProjectStatus.DRAFT,
    )


def _requirement(project: Project, code: str, status: RequirementStatus = RequirementStatus.APPROVED) -> Requirement:
    return Requirement(
        id=uuid4(), project_id=project.id, requirement_code=code, title=f"{code} title",
        description="The system shall process requests.", requirement_type=RequirementType.FUNCTIONAL,
        priority=RequirementPriority.HIGH, status=status,
    )


def _architecture(project: Project, specification: dict | None = None) -> Architecture:
    return Architecture(
        id=uuid4(), project_id=project.id, created_by=project.created_by,
        name="Atlas architecture", architecture_type="layered",
        version=1, status=DesignStatus.DRAFT, specification=specification or {},
    )


def _diagram(project: Project, architecture: Architecture, kind: DiagramType, specification: dict) -> Diagram:
    return Diagram(
        id=uuid4(), project_id=project.id, architecture_id=architecture.id,
        created_by=project.created_by, name=f"{kind.value} diagram",
        diagram_type=kind, status=DesignStatus.DRAFT, specification=specification,
    )


def _uml_spec(kind: DiagramType, architecture: Architecture, requirement: Requirement) -> dict:
    spec: dict = {
        "source_architecture_id": str(architecture.id),
        "source_requirement_ids": [str(requirement.id)],
        "actors": [], "nodes": [], "classes": [], "relationships": [],
        "messages": [], "activities": [], "decision_branches": [],
        "components": [], "interfaces": [], "deployment_nodes": [],
        "connections": [], "assumptions": [], "unresolved_questions": [],
    }
    if kind is DiagramType.USE_CASE:
        spec["actors"] = [{"id": "actor", "name": "User"}]
        spec["nodes"] = [{"id": "case", "label": "Submit request", "node_type": "use_case"}]
        spec["relationships"] = [{
            "id": "assoc", "source_id": "actor", "target_id": "case",
            "relationship_type": "association",
        }]
    elif kind is DiagramType.CLASS:
        spec["classes"] = [{"id": "request", "name": "Request", "attributes": [], "methods": []}]
    elif kind is DiagramType.SEQUENCE:
        spec["nodes"] = [{"id": "client", "label": "Client", "node_type": "actor"}]
        spec["messages"] = [{
            "id": "call", "sequence": 1, "source_id": "client",
            "target_id": "client", "message": "submit",
        }]
    elif kind is DiagramType.ACTIVITY:
        spec["activities"] = [{"id": "start", "name": "Start", "kind": "start", "next_ids": ["end"]},
                              {"id": "end", "name": "End", "kind": "end", "next_ids": []}]
    elif kind is DiagramType.COMPONENT:
        spec["components"] = [{"id": "api", "name": "API", "responsibility": "Handles requests", "interface_ids": []}]
    elif kind is DiagramType.DEPLOYMENT:
        spec["deployment_nodes"] = [{"id": "host", "name": "Host", "node_type": "server"}]
    return spec


def _context(
    project: Project,
    requirements: list[Requirement],
    architecture: Architecture | None,
    diagrams: list[Diagram] | None = None,
) -> ConsistencyContext:
    architectures = [architecture] if architecture else []
    return ConsistencyContext(
        project=project,
        requirements=requirements,
        architectures=architectures,
        architecture=architecture,
        diagrams=diagrams or [],
        all_architectures_by_id={str(item.id): item for item in architectures},
    )


def test_coverage_counts_only_approved_requirements_and_marks_invalid_links() -> None:
    project = _project()
    covered = _requirement(project, "FR-001")
    partial = _requirement(project, "FR-002")
    uncovered = _requirement(project, "FR-003")
    draft = _requirement(project, "FR-004", RequirementStatus.DRAFT)
    architecture = _architecture(project, {
        "components": [
            {"identifier": "api", "name": "API", "responsibility": "Handles requests",
             "related_requirement_ids": [covered.requirement_code, str(draft.id)]},
        ],
        "requirement_traceability": [
            {"requirement_id": str(covered.id), "requirement_code": covered.requirement_code, "architectural_elements": ["api"]},
            {"requirement_id": str(partial.id), "requirement_code": partial.requirement_code, "architectural_elements": ["missing-component"]},
        ],
    })
    context = _context(project, [covered, partial, uncovered, draft], architecture)

    report, findings = _build_coverage(context)

    assert report.total_approved_requirements == 3
    assert report.fully_covered_requirements == 1
    assert report.partially_covered_requirements == 1
    assert report.uncovered_requirements == 1
    assert report.coverage_percentage == pytest.approx(100 / 3, abs=0.01)
    assert report.invalid_traceability_links == 1
    assert {item.requirement_id for item in report.items} == {str(covered.id), str(partial.id), str(uncovered.id)}
    assert any(item.rule_id == "REQ_ARCH_REQUIREMENT_NOT_APPROVED" for item in findings)


def test_interface_traceability_is_preserved_but_not_miscounted_as_component_coverage() -> None:
    project = _project()
    requirement = _requirement(project, "FR-101")
    architecture = _architecture(project, {
        "interfaces": [{"identifier": "public-api", "name": "Public API", "source_component_id": "a",
                       "target_component_id": "b", "protocol": "HTTP", "description": "API"}],
        "requirement_traceability": [{"requirement_id": str(requirement.id),
                                      "requirement_code": requirement.requirement_code,
                                      "architectural_elements": ["Public API"]}],
    })

    report, findings = _build_coverage(_context(project, [requirement], architecture))

    assert report.items[0].status == "partially_covered"
    assert report.invalid_traceability_links == 0
    assert not any(item.rule_id == "REQ_ARCH_TRACE_UNKNOWN_ELEMENT" for item in findings)


def test_dependency_invalid_target_and_cycle_are_reported_without_declaring_cycle_invalid() -> None:
    project = _project()
    architecture = _architecture(project, {
        "components": [
            {"identifier": "a", "name": "A", "responsibility": "A", "dependencies": ["b"]},
            {"identifier": "b", "name": "B", "responsibility": "B", "dependencies": ["a", "missing"]},
        ],
    })

    findings = _validate_component_graph(_context(project, [], architecture))

    assert any(item.rule_id == "ARCH_DEPENDENCY_INVALID_TARGET" and item.status == "failed" for item in findings)
    cycle = next(item for item in findings if item.rule_id == "ARCH_DEPENDENCY_CYCLE_REVIEW")
    assert cycle.severity == "info"
    assert cycle.status == "warning"


@pytest.mark.parametrize("diagram_type", list(DiagramType)[:6])
def test_each_supported_uml_type_uses_its_own_structural_rules(diagram_type: DiagramType) -> None:
    project = _project()
    requirement = _requirement(project, "FR-201")
    architecture = _architecture(project, {
        "components": [{"identifier": "api", "name": "API", "responsibility": "Handles requests"}],
        "deployment_design": {"approach": "Single application host", "technologies": []},
    })
    diagram = _diagram(project, architecture, diagram_type, _uml_spec(diagram_type, architecture, requirement))
    components, component_names = _component_indexes(architecture)

    findings = _validate_type_specific_diagram(
        diagram, diagram.specification, architecture, components, component_names,
    )

    assert not any(item.status == "failed" for item in findings)


def test_type_specific_relationship_and_activity_endpoints_are_checked() -> None:
    project = _project()
    requirement = _requirement(project, "FR-301")
    architecture = _architecture(project)
    class_diagram = _diagram(project, architecture, DiagramType.CLASS, {
        **_uml_spec(DiagramType.CLASS, architecture, requirement),
        "relationships": [{"id": "inherits", "source_id": "missing", "target_id": "also-missing",
                           "relationship_type": "inheritance"}],
    })
    activity_diagram = _diagram(project, architecture, DiagramType.ACTIVITY, {
        **_uml_spec(DiagramType.ACTIVITY, architecture, requirement),
        "activities": [{"id": "start", "name": "Start", "kind": "start", "next_ids": ["lost"]}],
    })

    class_findings = _validate_type_specific_diagram(class_diagram, class_diagram.specification, architecture, {}, {})
    activity_findings = _validate_type_specific_diagram(activity_diagram, activity_diagram.specification, architecture, {}, {})

    assert any(item.rule_id == "UML_CLASS_RELATIONSHIP_ENDPOINT" for item in class_findings)
    assert any(item.rule_id == "UML_ACTIVITY_FLOW_ENDPOINT" for item in activity_findings)


def test_sequence_unknown_participant_and_use_case_invalid_association_are_reported() -> None:
    project = _project()
    requirement = _requirement(project, "FR-303")
    architecture = _architecture(project)
    sequence = _diagram(project, architecture, DiagramType.SEQUENCE, {
        **_uml_spec(DiagramType.SEQUENCE, architecture, requirement),
        "messages": [{"id": "request", "sequence": 1, "source_id": "client",
                      "target_id": "unknown", "message": "send"}],
    })
    use_case = _diagram(project, architecture, DiagramType.USE_CASE, {
        **_uml_spec(DiagramType.USE_CASE, architecture, requirement),
        "relationships": [{"id": "bad-association", "source_id": "actor",
                           "target_id": "also-actor", "relationship_type": "association"}],
    })

    sequence_findings = _validate_type_specific_diagram(sequence, sequence.specification, architecture, {}, {})
    use_case_findings = _validate_type_specific_diagram(use_case, use_case.specification, architecture, {}, {})

    assert any(item.rule_id == "UML_SEQUENCE_PARTICIPANT_UNDEFINED" for item in sequence_findings)
    assert any(item.rule_id == "UML_USE_CASE_ASSOCIATION_ENDPOINT" for item in use_case_findings)


def test_diagram_duplicate_identifiers_are_reported_across_collections() -> None:
    project = _project()
    requirement = _requirement(project, "FR-302")
    architecture = _architecture(project)
    diagram = _diagram(project, architecture, DiagramType.USE_CASE, {
        **_uml_spec(DiagramType.USE_CASE, architecture, requirement),
        "relationships": [{"id": "actor", "source_id": "actor", "target_id": "case",
                           "relationship_type": "association"}],
    })

    findings = _validate_type_specific_diagram(diagram, diagram.specification, architecture, {}, {})

    assert any(item.rule_id == "UML_DUPLICATE_IDENTIFIER" for item in findings)


def test_cross_project_diagram_architecture_reference_is_a_critical_finding() -> None:
    project = _project()
    foreign_project = _project()
    local_architecture = _architecture(project)
    foreign_architecture = _architecture(foreign_project)
    requirement = _requirement(project, "FR-304")
    diagram = _diagram(project, foreign_architecture, DiagramType.CLASS, {
        **_uml_spec(DiagramType.CLASS, foreign_architecture, requirement),
        "classes": [{"id": "entity", "name": "Entity", "attributes": [], "methods": []}],
    })
    context = _context(project, [requirement], local_architecture, [diagram])
    context.all_architectures_by_id[str(foreign_architecture.id)] = foreign_architecture

    findings = _validate_uml(context)

    reference_finding = next(item for item in findings if item.rule_id == "UML_CROSS_PROJECT_ARCHITECTURE")
    assert reference_finding.severity == "critical"
    assert reference_finding.status == "failed"


def test_requirement_to_uml_flags_unapproved_and_unknown_traceability() -> None:
    project = _project()
    approved = _requirement(project, "FR-305")
    draft = _requirement(project, "FR-306", RequirementStatus.DRAFT)
    architecture = _architecture(project)
    diagram = _diagram(project, architecture, DiagramType.CLASS, {
        "source_requirement_ids": [str(draft.id), str(uuid4())],
    })

    findings = _validate_requirement_uml(_context(project, [approved, draft], architecture, [diagram]))

    assert any(item.rule_id == "UML_REQUIREMENT_NOT_APPROVED" for item in findings)
    assert any(item.rule_id == "UML_REQUIREMENT_TRACE_UNKNOWN" for item in findings)
    assert any(item.rule_id == "REQ_UML_NOT_REFERENCED" and str(approved.id) in item.affected_artifact_ids for item in findings)


def test_security_keyword_without_design_metadata_needs_clarification() -> None:
    project = _project()
    requirement = _requirement(project, "NFR-001")
    requirement.title = "Authentication required"
    requirement.description = "Users must authenticate with credentials."
    requirement.requirement_type = RequirementType.NON_FUNCTIONAL
    architecture = _architecture(project, {"components": []})

    findings = _validate_security_nfr(_context(project, [requirement], architecture))

    finding = next(item for item in findings if item.rule_id == "NFR_AUTHENTICATION_NO_DESIGN_EVIDENCE")
    assert finding.status == "needs_clarification"
    assert "does not assess adequacy" in (finding.evidence or "")


def test_impact_follows_explicit_requirement_component_and_diagram_links() -> None:
    project = _project()
    requirement = _requirement(project, "FR-401")
    architecture = _architecture(project, {
        "components": [{"identifier": "api", "name": "API", "responsibility": "Handles requests",
                        "related_requirement_ids": [str(requirement.id)]}],
        "requirement_traceability": [],
    })
    diagram = _diagram(project, architecture, DiagramType.COMPONENT, {
        "components": [{"id": "api", "name": "API"}], "connections": [],
    })
    context = _context(project, [requirement], architecture, [diagram])

    result = analyze_change_impact(context, requirement_id=requirement.id)

    assert {item.artifact_type for item in result.confirmed_impacts} == {"requirement", "component", "diagram"}
    assert result.potential_impacts == []
    assert "indirect effects may not be detected" in result.limitation


def test_rule_registry_has_unique_ids_and_all_six_validation_categories() -> None:
    rules = get_validation_rules()
    assert len({rule.rule_id for rule in rules}) == len(rules)
    assert {rule.category for rule in rules} == {
        "requirements_to_architecture", "architecture_to_uml", "requirements_to_uml",
        "component_dependencies", "interfaces_data_flows", "security_non_functional",
    }


def test_consistency_endpoints_are_registered_and_viewers_cannot_validate() -> None:
    paths = app.openapi()["paths"]
    assert "/api/v1/projects/{project_id}/consistency/validate" in paths
    assert "/api/v1/projects/{project_id}/consistency/reports" in paths
    assert "/api/v1/consistency/reports/{report_id}" in paths
    assert "/api/v1/projects/{project_id}/consistency/impact" in paths

    project = _project()
    viewer = WorkspaceMember(workspace_id=project.workspace_id, user_id=uuid4(), role=WorkspaceRole.VIEWER)
    with pytest.raises(HTTPException) as error:
        require_project_role(*EDIT_ROLES)(ProjectAccess(project, viewer))
    assert error.value.status_code == 403


def test_full_report_retrieval_checks_project_membership(monkeypatch: pytest.MonkeyPatch) -> None:
    project = _project()
    run = ConsistencyValidationRun(
        id=uuid4(), project_id=project.id, architecture_id=None,
        initiated_by=project.created_by, status="passed", result={}, artifact_snapshot={},
    )
    monkeypatch.setattr(consistency_routes, "get_consistency_report", lambda db, report_id: run)

    def deny_access(project_id, current_user, db):
        del project_id, current_user, db
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Project not found")

    monkeypatch.setattr(consistency_routes, "get_project_access", deny_access)
    with pytest.raises(HTTPException) as error:
        consistency_routes.get_one_consistency_report(run.id, object(), object())  # type: ignore[arg-type]
    assert error.value.status_code == 404
    assert error.value.detail == "Consistency report not found"


class _ScalarsResult:
    def __init__(self, values: list) -> None:
        self.values = values

    def all(self) -> list:
        return self.values


class _SnapshotSession:
    def __init__(self, project: Project, collections: list[list]) -> None:
        self.project = project
        self.collections = list(collections)

    def scalar(self, statement: object) -> Project:
        del statement
        return self.project

    def scalars(self, statement: object) -> _ScalarsResult:
        del statement
        return _ScalarsResult(self.collections.pop(0))


def test_validation_report_becomes_stale_when_a_source_version_changes() -> None:
    project = _project()
    architecture = _architecture(project)
    diagram = _diagram(project, architecture, DiagramType.CLASS, {"classes": []})
    context = _context(project, [], architecture, [diagram])
    run = ConsistencyValidationRun(
        id=uuid4(), project_id=project.id, architecture_id=architecture.id,
        initiated_by=project.created_by, status="passed", result={},
        artifact_snapshot=artifact_snapshot(context),
    )
    db = _SnapshotSession(project, [[], [architecture], [diagram]])

    assert report_is_stale(db, run) is False  # type: ignore[arg-type]

    diagram.version = 2
    changed_db = _SnapshotSession(project, [[], [architecture], [diagram]])
    assert report_is_stale(changed_db, run) is True  # type: ignore[arg-type]
