from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.dependencies.auth import get_current_user
from app.dependencies.project import ProjectAccess, get_project_access, require_project_role
from app.models.entities import ProjectStatus, User, WorkspaceRole
from app.schemas.project import ProjectCreate, ProjectResponse, ProjectUpdate, ProjectVersionCreate, ProjectVersionResponse
from app.services.project_service import InvalidStatusTransitionError, ProjectDeleteConflictError, ProjectPersistenceError, VersionConflictError, create_project, create_project_version, delete_project, get_project_version, list_project_versions, list_projects, update_project

router = APIRouter(prefix="/projects", tags=["projects"])


def _project_response(access: ProjectAccess) -> ProjectResponse:
    response = ProjectResponse.model_validate(access.project)
    return response.model_copy(update={"workspace_role": access.member.role})


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
def create(
    payload: ProjectCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ProjectResponse:
    try:
        return create_project(db, current_user, payload)
    except LookupError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found") from None
    except PermissionError:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot create projects") from None
    except ProjectPersistenceError:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Project could not be created") from None


@router.get("", response_model=list[ProjectResponse])
def list_user_projects(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    workspace_id: UUID | None = None,
    project_status: Annotated[ProjectStatus | None, Query(alias="status")] = None,
    project_type: str | None = Query(default=None, min_length=1, max_length=100),
    search: str | None = Query(default=None, min_length=1, max_length=150),
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    limit: Annotated[int | None, Query(ge=1, le=100)] = None,
    offset: Annotated[int | None, Query(ge=0)] = None,
) -> list[ProjectResponse]:
    resolved_limit = limit if limit is not None else page_size
    resolved_offset = offset if offset is not None else (page - 1) * page_size
    return list(list_projects(db, current_user.id, workspace_id=workspace_id, project_status=project_status, project_type=project_type, search=search, limit=resolved_limit, offset=resolved_offset))


@router.get("/{project_id}", response_model=ProjectResponse)
def get_project(access: Annotated[ProjectAccess, Depends(get_project_access)]) -> ProjectResponse:
    return _project_response(access)


@router.patch("/{project_id}", response_model=ProjectResponse)
def patch_project(
    payload: ProjectUpdate,
    access: Annotated[ProjectAccess, Depends(require_project_role(WorkspaceRole.OWNER, WorkspaceRole.ADMIN, WorkspaceRole.EDITOR))],
    db: Annotated[Session, Depends(get_db)],
) -> ProjectResponse:
    try:
        updated = update_project(db, access.project, payload)
        return _project_response(ProjectAccess(project=updated, member=access.member))
    except InvalidStatusTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from None
    except ProjectPersistenceError:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Project could not be updated") from None


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_project(
    access: Annotated[ProjectAccess, Depends(require_project_role(WorkspaceRole.OWNER, WorkspaceRole.ADMIN))],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    try:
        delete_project(db, access.project)
    except ProjectDeleteConflictError:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Project has dependent engineering artifacts; archive it instead") from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{project_id}/versions", response_model=ProjectVersionResponse, status_code=status.HTTP_201_CREATED)
def create_version(
    payload: ProjectVersionCreate,
    access: Annotated[ProjectAccess, Depends(require_project_role(WorkspaceRole.OWNER, WorkspaceRole.ADMIN, WorkspaceRole.EDITOR))],
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ProjectVersionResponse:
    try:
        return create_project_version(db, access.project.id, current_user.id, payload)
    except VersionConflictError:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A project version could not be created; please retry") from None
    except ProjectPersistenceError:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Project version could not be created") from None


@router.get("/{project_id}/versions", response_model=list[ProjectVersionResponse])
def list_versions(
    access: Annotated[ProjectAccess, Depends(get_project_access)],
    db: Annotated[Session, Depends(get_db)],
) -> list[ProjectVersionResponse]:
    return list(list_project_versions(db, access.project.id))


@router.get("/{project_id}/versions/{version_id}", response_model=ProjectVersionResponse)
def get_version(
    version_id: UUID,
    access: Annotated[ProjectAccess, Depends(get_project_access)],
    db: Annotated[Session, Depends(get_db)],
) -> ProjectVersionResponse:
    version = get_project_version(db, access.project.id, version_id)
    if version is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project version not found")
    return version
