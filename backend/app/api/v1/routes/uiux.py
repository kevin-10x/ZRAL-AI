from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.dependencies.auth import get_current_user
from app.dependencies.project import ProjectAccess, get_project_access, require_project_role
from app.models.entities import User, WorkspaceRole
from app.schemas.uiux import (
    DesignSystemCreate,
    DesignReviewRequest,
    DesignSystemResponse,
    DesignSystemUpdate,
    DesignSystemVersionResponse,
    DesignToken,
    ScreenDesignCreate,
    ScreenDesignResponse,
    ScreenDesignUpdate,
    ScreenDesignVersionResponse,
)
from app.services.uiux_service import (
    DuplicateDesignSystemError,
    ReadOnlyDesignError,
    create_design_system,
    create_screen_design,
    get_design_system,
    get_project_design_system,
    get_screen_design,
    list_design_system_versions,
    list_screen_design_versions,
    list_screen_designs,
    remove_design_token,
    review_design_system,
    review_screen_design,
    set_design_token,
    update_design_system,
    update_screen_design,
)


router = APIRouter(tags=["UI/UX designs"])
EDIT_ROLES = (WorkspaceRole.OWNER, WorkspaceRole.ADMIN, WorkspaceRole.EDITOR)


def _not_found(resource: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"{resource} not found")


def _require_editor(access: ProjectAccess) -> None:
    if access.member.role not in EDIT_ROLES:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot edit UI/UX designs")


def _reference_not_found(error: LookupError) -> HTTPException:
    resource = {
        "architecture": "Architecture",
        "requirement": "Requirement",
        "screen": "Screen reference",
        "token": "Design token",
    }.get(str(error), "Referenced artifact")
    return _not_found(resource)


@router.post(
    "/projects/{project_id}/screens",
    response_model=ScreenDesignResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_project_screen(
    payload: ScreenDesignCreate,
    access: Annotated[ProjectAccess, Depends(require_project_role(*EDIT_ROLES))],
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ScreenDesignResponse:
    try:
        return create_screen_design(db, access.project, current_user.id, payload)
    except LookupError as error:
        raise _reference_not_found(error) from None
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Screen design could not be created",
        ) from None


@router.get(
    "/projects/{project_id}/screens",
    response_model=list[ScreenDesignResponse],
)
def get_project_screens(
    access: Annotated[ProjectAccess, Depends(get_project_access)],
    db: Annotated[Session, Depends(get_db)],
) -> list[ScreenDesignResponse]:
    return list_screen_designs(db, access.project.id)


@router.get("/screens/{screen_id}", response_model=ScreenDesignResponse)
def get_one_screen(
    screen_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ScreenDesignResponse:
    screen = get_screen_design(db, screen_id)
    if screen is None:
        raise _not_found("Screen design")
    get_project_access(screen.project_id, current_user, db)
    return screen


@router.patch("/screens/{screen_id}", response_model=ScreenDesignResponse)
def patch_screen(
    screen_id: UUID,
    payload: ScreenDesignUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ScreenDesignResponse:
    screen = get_screen_design(db, screen_id)
    if screen is None:
        raise _not_found("Screen design")
    access = get_project_access(screen.project_id, current_user, db)
    _require_editor(access)
    try:
        return update_screen_design(db, screen, payload, current_user.id)
    except ReadOnlyDesignError as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from None
    except LookupError as error:
        raise _reference_not_found(error) from None
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Screen design could not be updated",
        ) from None


@router.post("/screens/{screen_id}/review", response_model=ScreenDesignResponse)
def review_screen(
    screen_id: UUID,
    payload: DesignReviewRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ScreenDesignResponse:
    screen = get_screen_design(db, screen_id)
    if screen is None:
        raise _not_found("Screen design")
    access = get_project_access(screen.project_id, current_user, db)
    _require_editor(access)
    try:
        return review_screen_design(db, screen, payload, current_user.id)
    except ReadOnlyDesignError as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from None
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Screen design review could not be saved",
        ) from None


@router.get(
    "/screens/{screen_id}/versions",
    response_model=list[ScreenDesignVersionResponse],
)
def get_screen_versions(
    screen_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[ScreenDesignVersionResponse]:
    screen = get_screen_design(db, screen_id)
    if screen is None:
        raise _not_found("Screen design")
    get_project_access(screen.project_id, current_user, db)
    return list_screen_design_versions(db, screen.id)


@router.post(
    "/projects/{project_id}/design-system",
    response_model=DesignSystemResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_project_design_system(
    payload: DesignSystemCreate,
    access: Annotated[ProjectAccess, Depends(require_project_role(*EDIT_ROLES))],
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> DesignSystemResponse:
    try:
        return create_design_system(db, access.project, current_user.id, payload)
    except DuplicateDesignSystemError as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from None
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Design system could not be created",
        ) from None


@router.get(
    "/projects/{project_id}/design-system",
    response_model=DesignSystemResponse,
)
def get_project_design_system_route(
    access: Annotated[ProjectAccess, Depends(get_project_access)],
    db: Annotated[Session, Depends(get_db)],
) -> DesignSystemResponse:
    design_system = get_project_design_system(db, access.project.id)
    if design_system is None:
        raise _not_found("Design system")
    return design_system


@router.patch("/design-systems/{design_system_id}", response_model=DesignSystemResponse)
def patch_design_system(
    design_system_id: UUID,
    payload: DesignSystemUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> DesignSystemResponse:
    design_system = get_design_system(db, design_system_id)
    if design_system is None:
        raise _not_found("Design system")
    access = get_project_access(design_system.project_id, current_user, db)
    _require_editor(access)
    try:
        return update_design_system(db, design_system, payload, current_user.id)
    except ReadOnlyDesignError as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from None
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Design system could not be updated",
        ) from None


@router.post(
    "/design-systems/{design_system_id}/review",
    response_model=DesignSystemResponse,
)
def review_design_system_route(
    design_system_id: UUID,
    payload: DesignReviewRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> DesignSystemResponse:
    design_system = get_design_system(db, design_system_id)
    if design_system is None:
        raise _not_found("Design system")
    access = get_project_access(design_system.project_id, current_user, db)
    _require_editor(access)
    try:
        return review_design_system(db, design_system, payload, current_user.id)
    except ReadOnlyDesignError as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from None
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Design system review could not be saved",
        ) from None


@router.get(
    "/design-systems/{design_system_id}/versions",
    response_model=list[DesignSystemVersionResponse],
)
def get_design_system_versions(
    design_system_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[DesignSystemVersionResponse]:
    design_system = get_design_system(db, design_system_id)
    if design_system is None:
        raise _not_found("Design system")
    get_project_access(design_system.project_id, current_user, db)
    return list_design_system_versions(db, design_system.id)


@router.put(
    "/design-systems/{design_system_id}/tokens/{token_id}",
    response_model=DesignSystemResponse,
)
def put_design_token(
    design_system_id: UUID,
    token_id: str,
    token: DesignToken,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> DesignSystemResponse:
    design_system = get_design_system(db, design_system_id)
    if design_system is None:
        raise _not_found("Design system")
    access = get_project_access(design_system.project_id, current_user, db)
    _require_editor(access)
    try:
        return set_design_token(db, design_system, token_id, token, current_user.id)
    except ReadOnlyDesignError as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from None
    except ValueError as error:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(error)) from None
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Design token could not be saved",
        ) from None


@router.delete(
    "/design-systems/{design_system_id}/tokens/{token_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_design_token(
    design_system_id: UUID,
    token_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    design_system = get_design_system(db, design_system_id)
    if design_system is None:
        raise _not_found("Design system")
    access = get_project_access(design_system.project_id, current_user, db)
    _require_editor(access)
    try:
        remove_design_token(db, design_system, token_id, current_user.id)
    except ReadOnlyDesignError as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from None
    except LookupError as error:
        raise _reference_not_found(error) from None
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Design token could not be deleted",
        ) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)
