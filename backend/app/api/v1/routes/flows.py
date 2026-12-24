from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.dependencies.auth import get_current_user
from app.dependencies.project import ProjectAccess, get_project_access, require_project_role
from app.models.entities import User, WorkspaceRole
from app.schemas.flows import (
    FlowValidationResult,
    UserFlowCreate,
    UserFlowResponse,
    UserFlowUpdate,
    UserFlowValidateRequest,
    UserFlowVersionResponse,
)
from app.schemas.uiux import DesignReviewRequest
from app.services.flow_service import (
    create_user_flow,
    delete_user_flow,
    get_user_flow,
    list_user_flow_versions,
    list_user_flows,
    review_user_flow,
    update_user_flow,
    validate_project_user_flow,
)
from app.services.uiux_service import ReadOnlyDesignError


router = APIRouter(tags=["User flows"])
EDIT_ROLES = (WorkspaceRole.OWNER, WorkspaceRole.ADMIN, WorkspaceRole.EDITOR)


def _not_found(resource: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"{resource} not found")


def _require_editor(access: ProjectAccess) -> None:
    if access.member.role not in EDIT_ROLES:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot edit user flows")


def _reference_not_found(error: LookupError) -> HTTPException:
    resource = {
        "screen": "Screen reference",
        "requirement": "Requirement",
    }.get(str(error), "Referenced artifact")
    return _not_found(resource)


@router.post(
    "/projects/{project_id}/flows",
    response_model=UserFlowResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_project_flow(
    payload: UserFlowCreate,
    access: Annotated[ProjectAccess, Depends(require_project_role(*EDIT_ROLES))],
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> UserFlowResponse:
    try:
        return create_user_flow(db, access.project, current_user.id, payload)
    except LookupError as error:
        raise _reference_not_found(error) from None
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="User flow could not be created",
        ) from None


@router.get(
    "/projects/{project_id}/flows",
    response_model=list[UserFlowResponse],
)
def get_project_flows(
    access: Annotated[ProjectAccess, Depends(get_project_access)],
    db: Annotated[Session, Depends(get_db)],
) -> list[UserFlowResponse]:
    return list_user_flows(db, access.project.id)


@router.get("/flows/{flow_id}", response_model=UserFlowResponse)
def get_one_flow(
    flow_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> UserFlowResponse:
    flow = get_user_flow(db, flow_id)
    if flow is None:
        raise _not_found("User flow")
    get_project_access(flow.project_id, current_user, db)
    return flow


@router.patch("/flows/{flow_id}", response_model=UserFlowResponse)
def patch_flow(
    flow_id: UUID,
    payload: UserFlowUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> UserFlowResponse:
    flow = get_user_flow(db, flow_id)
    if flow is None:
        raise _not_found("User flow")
    access = get_project_access(flow.project_id, current_user, db)
    _require_editor(access)
    try:
        return update_user_flow(db, flow, payload, current_user.id)
    except ReadOnlyDesignError as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from None
    except LookupError as error:
        raise _reference_not_found(error) from None
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="User flow could not be updated",
        ) from None


@router.delete("/flows/{flow_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_flow(
    flow_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    flow = get_user_flow(db, flow_id)
    if flow is None:
        raise _not_found("User flow")
    access = get_project_access(flow.project_id, current_user, db)
    _require_editor(access)
    try:
        delete_user_flow(db, flow)
    except ReadOnlyDesignError as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from None
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="User flow could not be deleted",
        ) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/flows/{flow_id}/review", response_model=UserFlowResponse)
def review_flow(
    flow_id: UUID,
    payload: DesignReviewRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> UserFlowResponse:
    flow = get_user_flow(db, flow_id)
    if flow is None:
        raise _not_found("User flow")
    access = get_project_access(flow.project_id, current_user, db)
    _require_editor(access)
    try:
        return review_user_flow(db, flow, payload, current_user.id)
    except ReadOnlyDesignError as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from None
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="User flow review could not be saved",
        ) from None


@router.get("/flows/{flow_id}/versions", response_model=list[UserFlowVersionResponse])
def get_flow_versions(
    flow_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[UserFlowVersionResponse]:
    flow = get_user_flow(db, flow_id)
    if flow is None:
        raise _not_found("User flow")
    get_project_access(flow.project_id, current_user, db)
    return list_user_flow_versions(db, flow.id)


@router.post("/flows/{flow_id}/validate", response_model=FlowValidationResult)
def validate_flow_route(
    flow_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    payload: UserFlowValidateRequest | None = None,
) -> FlowValidationResult:
    flow = get_user_flow(db, flow_id)
    if flow is None:
        raise _not_found("User flow")
    get_project_access(flow.project_id, current_user, db)
    candidate = payload.specification if payload is not None else None
    return validate_project_user_flow(db, flow, candidate)
