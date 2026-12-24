from dataclasses import dataclass
from typing import Annotated, Callable
from uuid import UUID

from fastapi import Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.dependencies.auth import get_current_user
from app.models.entities import Project, User, WorkspaceMember, WorkspaceRole


@dataclass(frozen=True)
class ProjectAccess:
    project: Project
    member: WorkspaceMember


def get_project_access(
    project_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ProjectAccess:
    result = db.execute(
        select(Project, WorkspaceMember)
        .join(WorkspaceMember, WorkspaceMember.workspace_id == Project.workspace_id)
        .where(Project.id == project_id, WorkspaceMember.user_id == current_user.id)
    ).one_or_none()
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    project, member = result
    return ProjectAccess(project=project, member=member)


def require_project_role(*allowed_roles: WorkspaceRole) -> Callable:
    def dependency(access: Annotated[ProjectAccess, Depends(get_project_access)]) -> ProjectAccess:
        if access.member.role not in allowed_roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient project permissions")
        return access

    return dependency
