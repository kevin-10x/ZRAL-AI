from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.models.entities import Project, User, Workspace, WorkspaceMember, WorkspaceRole
from app.schemas.workspace import WorkspaceCreate, WorkspaceMemberCreate, WorkspaceMemberUpdate, WorkspaceUpdate


class DuplicateMembershipError(Exception):
    """Raised when a user already belongs to a workspace."""


class WorkspaceDeleteConflictError(Exception):
    """Raised when safe restrictive deletion cannot proceed."""


def create_workspace(db: Session, user: User, payload: WorkspaceCreate) -> Workspace:
    workspace = Workspace(name=payload.name.strip(), description=payload.description, workspace_type=payload.workspace_type)
    db.add(workspace)
    db.flush()
    db.add(WorkspaceMember(workspace_id=workspace.id, user_id=user.id, role=WorkspaceRole.OWNER))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise
    db.refresh(workspace)
    return workspace


def update_workspace(db: Session, workspace: Workspace, payload: WorkspaceUpdate) -> Workspace:
    for field, value in payload.model_dump(exclude_unset=True).items():
        if field == "name" and value is not None:
            value = value.strip()
        setattr(workspace, field, value)
    db.commit()
    db.refresh(workspace)
    return workspace


def delete_workspace(db: Session, workspace: Workspace) -> None:
    member_count = db.scalar(select(func.count()).select_from(WorkspaceMember).where(WorkspaceMember.workspace_id == workspace.id)) or 0
    project_count = db.scalar(select(func.count()).select_from(Project).where(Project.workspace_id == workspace.id)) or 0
    if member_count > 1 or project_count > 0:
        raise WorkspaceDeleteConflictError
    db.execute(delete(WorkspaceMember).where(WorkspaceMember.workspace_id == workspace.id))
    db.delete(workspace)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise WorkspaceDeleteConflictError from None


def list_members(db: Session, workspace_id: UUID) -> list[WorkspaceMember]:
    return list(db.scalars(select(WorkspaceMember).options(joinedload(WorkspaceMember.user)).where(WorkspaceMember.workspace_id == workspace_id)).all())


def add_member(db: Session, workspace_id: UUID, payload: WorkspaceMemberCreate, actor: User) -> WorkspaceMember:
    target = db.scalar(select(User).where(User.id == payload.user_id))
    if target is None:
        raise LookupError("user")
    existing = db.scalar(select(WorkspaceMember).where(WorkspaceMember.workspace_id == workspace_id, WorkspaceMember.user_id == payload.user_id))
    if existing is not None:
        raise DuplicateMembershipError
    if payload.user_id == actor.id:
        raise PermissionError("self")
    member = WorkspaceMember(workspace_id=workspace_id, user_id=payload.user_id, role=payload.role)
    db.add(member)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise DuplicateMembershipError from None
    db.refresh(member)
    return member


def update_member(db: Session, member: WorkspaceMember, payload: WorkspaceMemberUpdate, actor: User) -> WorkspaceMember:
    if member.user_id == actor.id and payload.role != member.role:
        raise PermissionError("self")
    if member.role == WorkspaceRole.OWNER and payload.role != WorkspaceRole.OWNER:
        owner_count = db.scalar(select(func.count()).select_from(WorkspaceMember).where(WorkspaceMember.workspace_id == member.workspace_id, WorkspaceMember.role == WorkspaceRole.OWNER)) or 0
        if owner_count <= 1:
            raise WorkspaceDeleteConflictError
    member.role = payload.role
    db.commit()
    db.refresh(member)
    return member


def remove_member(db: Session, member: WorkspaceMember, actor: User) -> None:
    if member.role == WorkspaceRole.OWNER:
        owner_count = db.scalar(select(func.count()).select_from(WorkspaceMember).where(WorkspaceMember.workspace_id == member.workspace_id, WorkspaceMember.role == WorkspaceRole.OWNER)) or 0
        if owner_count <= 1:
            raise WorkspaceDeleteConflictError
    if member.user_id == actor.id and member.role == WorkspaceRole.OWNER:
        raise WorkspaceDeleteConflictError
    db.delete(member)
    db.commit()
