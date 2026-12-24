from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.dependencies.project import get_project_access
from app.models.entities import DesignStatus, DesignSystem, Project, ProjectStatus, ProjectVersion, ScreenDesign, User, UserFlow, WorkspaceMember, WorkspaceRole
from app.schemas.project import ProjectCreate, ProjectUpdate, ProjectVersionCreate
from app.services.project_service import InvalidStatusTransitionError, ProjectDeleteConflictError, _build_project_snapshot, create_project, create_project_version, delete_project, list_projects, validate_status_transition


class _Result:
    def __init__(self, values: list[Any] | None = None, row: Any = None) -> None:
        self.values = values or []
        self.row = row

    def scalars(self) -> "_Result":
        return self

    def all(self) -> list[Any]:
        return self.values

    def one_or_none(self) -> Any:
        return self.row


class _ProjectSession:
    def __init__(self, *, scalar_values: list[Any] | None = None, execute_values: list[_Result] | None = None) -> None:
        self.scalar_values = list(scalar_values or [])
        self.execute_values = list(execute_values or [])
        self.added: list[Any] = []
        self.deleted: list[Any] = []
        self.commit_count = 0

    def scalar(self, statement: Any) -> Any:
        del statement
        return self.scalar_values.pop(0) if self.scalar_values else None

    def scalars(self, statement: Any) -> _Result:
        del statement
        return self.execute_values.pop(0) if self.execute_values else _Result()

    def execute(self, statement: Any) -> _Result:
        del statement
        return self.execute_values.pop(0) if self.execute_values else _Result()

    def add(self, instance: Any) -> None:
        if getattr(instance, "id", None) is None:
            instance.id = uuid4()
        self.added.append(instance)

    def flush(self) -> None:
        for instance in self.added:
            if getattr(instance, "id", None) is None:
                instance.id = uuid4()

    def commit(self) -> None:
        self.commit_count += 1

    def refresh(self, instance: Any) -> None:
        del instance

    def delete(self, instance: Any) -> None:
        self.deleted.append(instance)

    def rollback(self) -> None:
        pass


def _user() -> User:
    return User(id=uuid4(), full_name="Test User", email="test@example.com", password_hash="hash")


def _project(user_id: UUID | None = None) -> Project:
    project = Project(
        id=uuid4(),
        workspace_id=uuid4(),
        created_by=user_id or uuid4(),
        name="Atlas Mobile",
        description="Logistics platform",
        project_type="web_application",
        status=ProjectStatus.DRAFT,
    )
    return project


def test_project_create_schema_trims_text_and_accepts_uuid() -> None:
    workspace_id = uuid4()
    payload = ProjectCreate(workspace_id=workspace_id, name="  Atlas Mobile  ", description="  Logistics platform  ", project_type="  web_application  ")
    assert payload.workspace_id == workspace_id
    assert payload.name == "Atlas Mobile"
    assert payload.description == "Logistics platform"
    assert payload.project_type == "web_application"


def test_project_create_schema_rejects_empty_trimmed_name() -> None:
    with pytest.raises(ValidationError):
        ProjectCreate(workspace_id=uuid4(), name="   ", project_type="web_application")


def test_project_name_has_a_150_character_limit() -> None:
    with pytest.raises(ValidationError):
        ProjectCreate(workspace_id=uuid4(), name="x" * 151, project_type="web_application")


def test_status_lifecycle_accepts_only_supported_transitions() -> None:
    validate_status_transition(ProjectStatus.DRAFT, ProjectStatus.ACTIVE)
    validate_status_transition(ProjectStatus.ARCHIVED, ProjectStatus.ACTIVE)
    with pytest.raises(InvalidStatusTransitionError):
        validate_status_transition(ProjectStatus.DRAFT, ProjectStatus.COMPLETED)


def test_project_update_schema_validates_status_enum() -> None:
    assert ProjectUpdate(status=ProjectStatus.ACTIVE).status == ProjectStatus.ACTIVE
    with pytest.raises(ValidationError):
        ProjectUpdate(status="unknown")


def test_create_project_creates_an_immutable_initial_version() -> None:
    user = _user()
    workspace_id = uuid4()
    member = WorkspaceMember(workspace_id=workspace_id, user_id=user.id, role=WorkspaceRole.OWNER)
    db = _ProjectSession(scalar_values=[member])

    project = create_project(db, user, ProjectCreate(workspace_id=workspace_id, name="Atlas", project_type="web"))  # type: ignore[arg-type]

    versions = [item for item in db.added if isinstance(item, ProjectVersion)]
    assert project.status is ProjectStatus.DRAFT
    assert len(versions) == 1
    assert versions[0].version_number == 1
    assert versions[0].version_summary == "Initial project snapshot"
    assert versions[0].snapshot["project"]["name"] == "Atlas"  # type: ignore[index]


def test_viewer_cannot_create_a_project() -> None:
    user = _user()
    workspace_id = uuid4()
    member = WorkspaceMember(workspace_id=workspace_id, user_id=user.id, role=WorkspaceRole.VIEWER)

    with pytest.raises(PermissionError):
        create_project(_ProjectSession(scalar_values=[member]), user, ProjectCreate(workspace_id=workspace_id, name="Atlas", project_type="web"))  # type: ignore[arg-type]


def test_project_listing_supports_name_search_and_offset_limit() -> None:
    user_id = uuid4()
    expected = [_project(user_id)]
    db = _ProjectSession(execute_values=[_Result(expected)])

    result = list_projects(db, user_id, workspace_id=None, project_status=None, project_type=None, search="Atlas", limit=10, offset=20)  # type: ignore[arg-type]

    assert list(result) == expected


def test_project_versions_are_sequential_and_prior_snapshots_do_not_change() -> None:
    user = _user()
    project = _project(user.id)
    db = _ProjectSession(scalar_values=[project, 0])

    first = create_project_version(db, project.id, user.id, ProjectVersionCreate(version_summary="First"))  # type: ignore[arg-type]
    project.name = "Renamed Atlas"
    db.scalar_values = [project, 1]
    second = create_project_version(db, project.id, user.id, ProjectVersionCreate(version_summary="Second"))  # type: ignore[arg-type]

    assert first.version_number == 1
    assert second.version_number == 2
    assert first.snapshot["project"]["name"] == "Atlas Mobile"  # type: ignore[index]
    assert second.snapshot["project"]["name"] == "Renamed Atlas"  # type: ignore[index]


def test_delete_is_rejected_when_project_has_version_history() -> None:
    project = _project()
    db = _ProjectSession(scalar_values=[1])

    with pytest.raises(ProjectDeleteConflictError):
        delete_project(db, project)  # type: ignore[arg-type]

    assert db.deleted == []


def test_delete_is_rejected_when_project_has_uiux_artifacts() -> None:
    project = _project()
    db = _ProjectSession(scalar_values=[0, 0, 0, 0, 0, 1])

    with pytest.raises(ProjectDeleteConflictError):
        delete_project(db, project)  # type: ignore[arg-type]

    assert db.deleted == []


def test_project_snapshot_includes_screen_designs_and_design_system() -> None:
    project = _project()
    user_id = uuid4()
    screen = ScreenDesign(
        id=uuid4(),
        project_id=project.id,
        name="Home",
        screen_type="dashboard",
        platform="web",
        specification={"metadata": {"platform": "web"}},
        version=2,
        status=DesignStatus.DRAFT,
        created_by=user_id,
    )
    user_flow = UserFlow(
        id=uuid4(),
        project_id=project.id,
        name="Onboarding",
        specification={"nodes": [], "edges": []},
        version=1,
        status=DesignStatus.DRAFT,
        created_by=user_id,
    )
    design_system = DesignSystem(
        id=uuid4(),
        project_id=project.id,
        name="Atlas UI",
        specification={"tokens": []},
        version=3,
        status=DesignStatus.DRAFT,
        created_by=user_id,
    )
    db = _ProjectSession(execute_values=[
        _Result(), _Result(), _Result(), _Result(), _Result([screen]), _Result([user_flow]), _Result([design_system]),
    ])

    snapshot = _build_project_snapshot(db, project)  # type: ignore[arg-type]

    artifacts = snapshot["engineering_artifacts"]
    assert artifacts["screen_designs"][0]["id"] == str(screen.id)  # type: ignore[index]
    assert artifacts["user_flows"][0]["id"] == str(user_flow.id)  # type: ignore[index]
    assert artifacts["design_system"]["id"] == str(design_system.id)  # type: ignore[index]


def test_project_access_hides_projects_from_non_members() -> None:
    db = _ProjectSession(execute_values=[_Result(row=None)])

    with pytest.raises(HTTPException) as error:
        get_project_access(uuid4(), _user(), db)  # type: ignore[arg-type]

    assert error.value.status_code == 404
