from sqlalchemy import inspect

from app.models.entities import Architecture, DesignSystem, DesignSystemVersion, Diagram, Project, ProjectVersion, Requirement, ScreenDesign, ScreenDesignVersion, User, Workspace, WorkspaceMember


def test_expected_tables_and_relationships_are_registered() -> None:
    table_names = set(Workspace.metadata.tables)
    assert {"users", "workspaces", "workspace_members", "projects", "project_versions", "requirements", "specifications", "architectures", "diagrams", "agent_runs"} <= table_names
    assert {"workspace_memberships", "created_projects"} <= {relationship.key for relationship in inspect(User).relationships}
    assert {"versions", "requirements", "specifications", "diagrams", "agent_runs"} <= {relationship.key for relationship in inspect(Project).relationships}


def test_required_unique_constraints_exist() -> None:
    assert {constraint.name for constraint in WorkspaceMember.__table__.constraints} >= {"uq_workspace_member_workspace_user"}
    assert {constraint.name for constraint in ProjectVersion.__table__.constraints} >= {"uq_project_version_number"}
    assert {constraint.name for constraint in Requirement.__table__.constraints} >= {"uq_requirement_project_code"}


def test_foreign_keys_restrict_deletion() -> None:
    for model in (WorkspaceMember, Project, ProjectVersion, Requirement, Diagram):
        for foreign_key in model.__table__.foreign_keys:
            assert foreign_key.ondelete == "RESTRICT"


def test_design_models_have_structured_sources_and_restrictive_links() -> None:
    assert {"specification", "components", "validation_results"} <= set(Architecture.__table__.c.keys())
    assert {"architecture_id", "specification", "mermaid_source", "validation_results", "created_by"} <= set(Diagram.__table__.c.keys())
    for model in (Architecture, Diagram):
        for foreign_key in model.__table__.foreign_keys:
            assert foreign_key.ondelete == "RESTRICT"


def test_uiux_models_register_project_relations_and_immutable_version_tables() -> None:
    table_names = set(Workspace.metadata.tables)
    assert {"screen_designs", "screen_design_versions", "design_systems", "design_system_versions"} <= table_names
    assert {"screen_designs", "design_system"} <= {relationship.key for relationship in inspect(Project).relationships}
    assert {"versions", "architecture", "project"} <= {relationship.key for relationship in inspect(ScreenDesign).relationships}
    assert {"versions", "project"} <= {relationship.key for relationship in inspect(DesignSystem).relationships}
    assert {"screen_design_id", "version", "snapshot", "created_by"} <= set(ScreenDesignVersion.__table__.c.keys())
    assert {"design_system_id", "version", "snapshot", "created_by"} <= set(DesignSystemVersion.__table__.c.keys())
    assert "uq_design_system_project" in {constraint.name for constraint in DesignSystem.__table__.constraints}


def test_project_management_fields_are_present() -> None:
    assert Project.__table__.c.name.type.length == 150
    assert "created_by" in ProjectVersion.__table__.c
    assert "version_summary" in ProjectVersion.__table__.c
    assert next(iter(ProjectVersion.__table__.c.created_by.foreign_keys)).target_fullname == "users.id"
