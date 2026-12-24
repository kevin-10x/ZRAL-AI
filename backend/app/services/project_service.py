from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.entities import AgentRun, Architecture, DesignSystem, Diagram, Project, ProjectStatus, ProjectVersion, Requirement, ScreenDesign, Specification, User, UserFlow, WorkspaceMember, WorkspaceRole
from app.schemas.project import ProjectCreate, ProjectUpdate, ProjectVersionCreate


STATUS_TRANSITIONS: dict[ProjectStatus, set[ProjectStatus]] = {
    ProjectStatus.DRAFT: {ProjectStatus.ACTIVE},
    ProjectStatus.ACTIVE: {ProjectStatus.COMPLETED, ProjectStatus.ARCHIVED},
    ProjectStatus.COMPLETED: {ProjectStatus.ARCHIVED},
    ProjectStatus.ARCHIVED: {ProjectStatus.ACTIVE},
}


class InvalidStatusTransitionError(Exception):
    """Raised when a project status change is not part of the lifecycle."""


class ProjectDeleteConflictError(Exception):
    """Raised when a project has dependent engineering data."""


class VersionConflictError(Exception):
    """Raised when a version cannot be created without violating uniqueness."""


class ProjectPersistenceError(Exception):
    """Raised when a project operation cannot be committed safely."""


def validate_status_transition(current: ProjectStatus, target: ProjectStatus) -> None:
    if current != target and target not in STATUS_TRANSITIONS[current]:
        raise InvalidStatusTransitionError(f"Cannot transition project from {current.value} to {target.value}")


def workspace_member_for_user(db: Session, workspace_id: UUID, user_id: UUID) -> WorkspaceMember | None:
    return db.scalar(select(WorkspaceMember).where(WorkspaceMember.workspace_id == workspace_id, WorkspaceMember.user_id == user_id))


def create_project(db: Session, user: User, payload: ProjectCreate) -> Project:
    member = workspace_member_for_user(db, payload.workspace_id, user.id)
    if member is None:
        raise LookupError("workspace")
    if member.role == WorkspaceRole.VIEWER:
        raise PermissionError("viewer")
    project = Project(
        workspace_id=payload.workspace_id,
        created_by=user.id,
        name=payload.name,
        description=payload.description,
        project_type=payload.project_type,
        status=ProjectStatus.DRAFT,
    )
    try:
        db.add(project)
        db.flush()
        db.add(
            ProjectVersion(
                project_id=project.id,
                created_by=user.id,
                version_number=1,
                snapshot=_build_project_snapshot(db, project),
                version_summary="Initial project snapshot",
            )
        )
        db.commit()
        db.refresh(project)
    except SQLAlchemyError:
        db.rollback()
        raise ProjectPersistenceError from None
    return project


def list_projects(
    db: Session,
    user_id: UUID,
    *,
    workspace_id: UUID | None,
    project_status: ProjectStatus | None,
    project_type: str | None,
    search: str | None,
    limit: int,
    offset: int,
) -> Sequence[Project]:
    query = (
        select(Project)
        .join(WorkspaceMember, WorkspaceMember.workspace_id == Project.workspace_id)
        .where(WorkspaceMember.user_id == user_id)
        .order_by(Project.updated_at.desc(), Project.id)
    )
    if workspace_id is not None:
        query = query.where(Project.workspace_id == workspace_id)
    if project_status is not None:
        query = query.where(Project.status == project_status)
    if project_type is not None:
        query = query.where(Project.project_type == project_type.strip())
    if search:
        term = f"%{search.strip()}%"
        query = query.where(Project.name.ilike(term))
    return db.scalars(query.offset(offset).limit(limit)).all()


def update_project(db: Session, project: Project, payload: ProjectUpdate) -> Project:
    values = payload.model_dump(exclude_unset=True)
    if "status" in values and values["status"] is not None:
        validate_status_transition(project.status, values["status"])
    for field, value in values.items():
        setattr(project, field, value)
    try:
        db.commit()
        db.refresh(project)
    except SQLAlchemyError:
        db.rollback()
        raise ProjectPersistenceError from None
    return project


def delete_project(db: Session, project: Project) -> None:
    dependent_models = (ProjectVersion, Requirement, Specification, Architecture, Diagram, ScreenDesign, UserFlow, DesignSystem, AgentRun)
    for model in dependent_models:
        has_dependency = db.scalar(select(func.count()).select_from(model).where(model.project_id == project.id)) or 0
        if has_dependency:
            raise ProjectDeleteConflictError
    db.delete(project)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ProjectDeleteConflictError from None
    except SQLAlchemyError:
        db.rollback()
        raise ProjectDeleteConflictError from None


def create_project_version(db: Session, project_id: UUID, user_id: UUID, payload: ProjectVersionCreate) -> ProjectVersion:
    locked_project = db.scalar(select(Project).where(Project.id == project_id).with_for_update())
    if locked_project is None:
        raise LookupError("project")
    latest_number = db.scalar(select(func.max(ProjectVersion.version_number)).where(ProjectVersion.project_id == project_id)) or 0
    snapshot = _build_project_snapshot(db, locked_project)
    version = ProjectVersion(
        project_id=project_id,
        created_by=user_id,
        version_number=latest_number + 1,
        snapshot=snapshot,
        version_summary=payload.version_summary,
    )
    db.add(version)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise VersionConflictError from None
    except SQLAlchemyError:
        db.rollback()
        raise ProjectPersistenceError from None
    db.refresh(version)
    return version


def _build_project_snapshot(db: Session, project: Project) -> dict[str, object]:
    requirements = db.execute(select(Requirement).where(Requirement.project_id == project.id).order_by(Requirement.requirement_code)).scalars().all()
    architectures = db.execute(select(Architecture).where(Architecture.project_id == project.id).order_by(Architecture.version.desc(), Architecture.created_at.desc())).scalars().all()
    diagrams = db.execute(select(Diagram).where(Diagram.project_id == project.id).order_by(Diagram.name)).scalars().all()
    specifications = db.execute(select(Specification).where(Specification.project_id == project.id).order_by(Specification.version)).scalars().all()
    screens = db.execute(select(ScreenDesign).where(ScreenDesign.project_id == project.id).order_by(ScreenDesign.name, ScreenDesign.id)).scalars().all()
    user_flows = db.execute(select(UserFlow).where(UserFlow.project_id == project.id).order_by(UserFlow.name, UserFlow.id)).scalars().all()
    design_systems = db.execute(select(DesignSystem).where(DesignSystem.project_id == project.id)).scalars().all()
    design_system = design_systems[0] if design_systems else None
    architecture = architectures[0] if architectures else None
    return {
        "project": {
            "name": project.name,
            "description": project.description,
            "project_type": project.project_type,
            "status": project.status.value,
        },
        "engineering_artifacts": {
            "requirements": [
                {
                    "id": str(requirement.id),
                    "requirement_code": requirement.requirement_code,
                    "title": requirement.title,
                    "description": requirement.description,
                    "requirement_type": requirement.requirement_type.value,
                    "priority": requirement.priority.value,
                    "status": requirement.status.value,
                }
                for requirement in requirements
            ],
            "architecture": (
                {
                    "id": str(architecture.id),
                    "name": architecture.name,
                    "description": architecture.description,
                    "architecture_type": architecture.architecture_type,
                    "version": architecture.version,
                    "status": architecture.status.value,
                    "specification": architecture.specification,
                    "components": architecture.components,
                    "technology_recommendations": architecture.technology_recommendations,
                    "assumptions": architecture.assumptions,
                    "technical_risks": architecture.technical_risks,
                }
                if architecture is not None else None
            ),
            "diagrams": [
                {
                    "id": str(diagram.id),
                    "name": diagram.name,
                    "diagram_type": diagram.diagram_type.value,
                    "source_code": diagram.source_code,
                    "metadata": diagram.metadata_json,
                    "specification": diagram.specification,
                    "mermaid_source": diagram.mermaid_source,
                }
                for diagram in diagrams
            ],
            "database_design": None,
            "api_design": None,
            "test_cases": [],
            "specifications": [
                {
                    "id": str(specification.id),
                    "specification_type": specification.specification_type,
                    "content": specification.content,
                    "version": specification.version,
                    "approval_status": specification.approval_status.value,
                }
                for specification in specifications
            ],
            "screen_designs": [
                {
                    "id": str(screen.id),
                    "name": screen.name,
                    "description": screen.description,
                    "screen_type": screen.screen_type,
                    "platform": screen.platform,
                    "architecture_id": str(screen.architecture_id) if screen.architecture_id else None,
                    "version": screen.version,
                    "status": screen.status.value,
                    "specification": screen.specification,
                    "created_by": str(screen.created_by),
                    "agent_run_id": str(screen.agent_run_id) if screen.agent_run_id else None,
                    "reviewed_by": str(screen.reviewed_by) if screen.reviewed_by else None,
                    "review_comments": screen.review_comments,
                    "approved_at": screen.approved_at.isoformat() if screen.approved_at else None,
                    "rejected_at": screen.rejected_at.isoformat() if screen.rejected_at else None,
                }
                for screen in screens
            ],
            "user_flows": [
                {
                    "id": str(flow.id),
                    "name": flow.name,
                    "description": flow.description,
                    "version": flow.version,
                    "status": flow.status.value,
                    "specification": flow.specification,
                    "created_by": str(flow.created_by),
                    "reviewed_by": str(flow.reviewed_by) if flow.reviewed_by else None,
                    "review_comments": flow.review_comments,
                    "approved_at": flow.approved_at.isoformat() if flow.approved_at else None,
                    "rejected_at": flow.rejected_at.isoformat() if flow.rejected_at else None,
                }
                for flow in user_flows
            ],
            "design_system": (
                {
                    "id": str(design_system.id),
                    "name": design_system.name,
                    "description": design_system.description,
                    "version": design_system.version,
                    "status": design_system.status.value,
                    "specification": design_system.specification,
                    "created_by": str(design_system.created_by),
                    "agent_run_id": str(design_system.agent_run_id) if design_system.agent_run_id else None,
                    "reviewed_by": str(design_system.reviewed_by) if design_system.reviewed_by else None,
                    "review_comments": design_system.review_comments,
                    "approved_at": design_system.approved_at.isoformat() if design_system.approved_at else None,
                    "rejected_at": design_system.rejected_at.isoformat() if design_system.rejected_at else None,
                }
                if design_system is not None else None
            ),
        },
    }


def list_project_versions(db: Session, project_id: UUID) -> Sequence[ProjectVersion]:
    return db.scalars(select(ProjectVersion).where(ProjectVersion.project_id == project_id).order_by(ProjectVersion.version_number.desc())).all()


def get_project_version(db: Session, project_id: UUID, version_id: UUID) -> ProjectVersion | None:
    return db.scalar(select(ProjectVersion).where(ProjectVersion.id == version_id, ProjectVersion.project_id == project_id))
