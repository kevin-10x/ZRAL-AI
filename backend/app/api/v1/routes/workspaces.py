from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.dependencies.auth import get_current_user, get_workspace_member, require_workspace_role
from app.models.entities import User, Workspace, WorkspaceMember, WorkspaceRole
from app.schemas.workspace import WorkspaceCreate, WorkspaceMemberCreate, WorkspaceMemberResponse, WorkspaceMemberUpdate, WorkspaceResponse, WorkspaceUpdate
from app.services.workspace_service import DuplicateMembershipError, WorkspaceDeleteConflictError, add_member, create_workspace, delete_workspace, list_members, remove_member, update_member, update_workspace

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


def _member_response(member: WorkspaceMember) -> WorkspaceMemberResponse:
    return WorkspaceMemberResponse(id=member.id, user_id=member.user_id, full_name=member.user.full_name, email=member.user.email, role=member.role, joined_at=member.joined_at)


@router.post("", response_model=WorkspaceResponse, status_code=status.HTTP_201_CREATED)
def create(payload: WorkspaceCreate, current_user: Annotated[User, Depends(get_current_user)], db: Annotated[Session, Depends(get_db)]) -> Workspace:
    return create_workspace(db, current_user, payload)


@router.get("", response_model=list[WorkspaceResponse])
def list_user_workspaces(current_user: Annotated[User, Depends(get_current_user)], db: Annotated[Session, Depends(get_db)]) -> list[Workspace]:
    return list(db.scalars(select(Workspace).join(WorkspaceMember).where(WorkspaceMember.user_id == current_user.id)).all())


@router.get("/{workspace_id}", response_model=WorkspaceResponse)
def get_workspace(member: Annotated[WorkspaceMember, Depends(get_workspace_member)]) -> Workspace:
    return member.workspace


@router.patch("/{workspace_id}", response_model=WorkspaceResponse)
def patch_workspace(payload: WorkspaceUpdate, member: Annotated[WorkspaceMember, Depends(require_workspace_role(WorkspaceRole.OWNER, WorkspaceRole.ADMIN))], db: Annotated[Session, Depends(get_db)]) -> Workspace:
    return update_workspace(db, member.workspace, payload)


@router.delete("/{workspace_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_workspace_route(member: Annotated[WorkspaceMember, Depends(require_workspace_role(WorkspaceRole.OWNER))], db: Annotated[Session, Depends(get_db)]) -> Response:
    try:
        delete_workspace(db, member.workspace)
    except WorkspaceDeleteConflictError:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Workspace must have no projects and no other members before deletion") from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{workspace_id}/members", response_model=list[WorkspaceMemberResponse])
def get_members(member: Annotated[WorkspaceMember, Depends(get_workspace_member)], db: Annotated[Session, Depends(get_db)]) -> list[WorkspaceMemberResponse]:
    return [_member_response(item) for item in list_members(db, member.workspace_id)]


@router.post("/{workspace_id}/members", response_model=WorkspaceMemberResponse, status_code=status.HTTP_201_CREATED)
def add_workspace_member(payload: WorkspaceMemberCreate, actor_member: Annotated[WorkspaceMember, Depends(require_workspace_role(WorkspaceRole.OWNER, WorkspaceRole.ADMIN))], current_user: Annotated[User, Depends(get_current_user)], db: Annotated[Session, Depends(get_db)]) -> WorkspaceMemberResponse:
    if actor_member.role != WorkspaceRole.OWNER and payload.role in {WorkspaceRole.OWNER, WorkspaceRole.ADMIN}:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only owners can assign owner or admin roles")
    try:
        return _member_response(add_member(db, actor_member.workspace_id, payload, current_user))
    except LookupError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found") from None
    except DuplicateMembershipError:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="User is already a workspace member") from None
    except PermissionError:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You cannot change your own membership") from None


@router.patch("/{workspace_id}/members/{user_id}", response_model=WorkspaceMemberResponse)
def patch_workspace_member(user_id: UUID, payload: WorkspaceMemberUpdate, actor_member: Annotated[WorkspaceMember, Depends(require_workspace_role(WorkspaceRole.OWNER, WorkspaceRole.ADMIN))], current_user: Annotated[User, Depends(get_current_user)], db: Annotated[Session, Depends(get_db)]) -> WorkspaceMemberResponse:
    target = db.scalar(select(WorkspaceMember).where(WorkspaceMember.workspace_id == actor_member.workspace_id, WorkspaceMember.user_id == user_id))
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace member not found")
    if actor_member.role == WorkspaceRole.ADMIN and (target.role in {WorkspaceRole.OWNER, WorkspaceRole.ADMIN} or payload.role in {WorkspaceRole.OWNER, WorkspaceRole.ADMIN}):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only owners can manage owner or admin privileges")
    try:
        return _member_response(update_member(db, target, payload, current_user))
    except PermissionError:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You cannot elevate or change your own privileges") from None
    except WorkspaceDeleteConflictError:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A workspace must retain at least one owner") from None


@router.delete("/{workspace_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_workspace_member(user_id: UUID, actor_member: Annotated[WorkspaceMember, Depends(require_workspace_role(WorkspaceRole.OWNER, WorkspaceRole.ADMIN))], db: Annotated[Session, Depends(get_db)]) -> Response:
    target = db.scalar(select(WorkspaceMember).where(WorkspaceMember.workspace_id == actor_member.workspace_id, WorkspaceMember.user_id == user_id))
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace member not found")
    if actor_member.role == WorkspaceRole.ADMIN and target.role in {WorkspaceRole.OWNER, WorkspaceRole.ADMIN}:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only owners can remove owner or admin members")
    try:
        remove_member(db, target, actor_member.user)
    except WorkspaceDeleteConflictError:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A workspace must retain at least one owner") from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)
