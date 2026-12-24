from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.dependencies.auth import get_current_user
from app.dependencies.project import ProjectAccess, get_project_access, require_project_role
from app.models.entities import DesignStatus, User, WorkspaceRole
from app.schemas.designs import ArchitectureCreate, ArchitectureResponse, ArchitectureUpdate, DiagramCreate, DiagramResponse, DiagramUpdate
from app.services.design_service import create_architecture, create_diagram, get_architecture, get_diagram, list_architectures, list_diagrams, update_architecture, update_diagram

router = APIRouter(tags=["architecture and UML"])
EDIT_ROLES = (WorkspaceRole.OWNER, WorkspaceRole.ADMIN, WorkspaceRole.EDITOR)


def _not_found(resource: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"{resource} not found")


@router.post("/projects/{project_id}/architectures", response_model=ArchitectureResponse, status_code=status.HTTP_201_CREATED)
def create_project_architecture(
    payload: ArchitectureCreate,
    access: Annotated[ProjectAccess, Depends(require_project_role(*EDIT_ROLES))],
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ArchitectureResponse:
    try:
        return create_architecture(db, access.project, current_user.id, payload)
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Architecture could not be created") from None


@router.get("/projects/{project_id}/architectures", response_model=list[ArchitectureResponse])
def get_project_architectures(
    access: Annotated[ProjectAccess, Depends(get_project_access)],
    db: Annotated[Session, Depends(get_db)],
) -> list[ArchitectureResponse]:
    return list_architectures(db, access.project.id)


@router.get("/architectures/{architecture_id}", response_model=ArchitectureResponse)
def get_one_architecture(
    architecture_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ArchitectureResponse:
    architecture = get_architecture(db, architecture_id)
    if architecture is None:
        raise _not_found("Architecture")
    get_project_access(architecture.project_id, current_user, db)
    return architecture


@router.patch("/architectures/{architecture_id}", response_model=ArchitectureResponse)
def patch_architecture(
    architecture_id: UUID,
    payload: ArchitectureUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ArchitectureResponse:
    architecture = get_architecture(db, architecture_id)
    if architecture is None:
        raise _not_found("Architecture")
    access = get_project_access(architecture.project_id, current_user, db)
    if access.member.role not in EDIT_ROLES:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot edit architectures")
    try:
        return update_architecture(db, architecture, payload, current_user.id)
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Architecture could not be updated") from None


@router.post("/projects/{project_id}/diagrams", response_model=DiagramResponse, status_code=status.HTTP_201_CREATED)
def create_project_diagram(
    payload: DiagramCreate,
    access: Annotated[ProjectAccess, Depends(require_project_role(*EDIT_ROLES))],
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> DiagramResponse:
    try:
        return create_diagram(db, access.project, current_user.id, payload)
    except LookupError:
        raise _not_found("Architecture") from None
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Diagram could not be created") from None


@router.get("/projects/{project_id}/diagrams", response_model=list[DiagramResponse])
def get_project_diagrams(
    access: Annotated[ProjectAccess, Depends(get_project_access)],
    db: Annotated[Session, Depends(get_db)],
) -> list[DiagramResponse]:
    return list_diagrams(db, access.project.id)


@router.get("/diagrams/{diagram_id}", response_model=DiagramResponse)
def get_one_diagram(
    diagram_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> DiagramResponse:
    diagram = get_diagram(db, diagram_id)
    if diagram is None:
        raise _not_found("Diagram")
    get_project_access(diagram.project_id, current_user, db)
    return diagram


@router.patch("/diagrams/{diagram_id}", response_model=DiagramResponse)
def patch_diagram(
    diagram_id: UUID,
    payload: DiagramUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> DiagramResponse:
    diagram = get_diagram(db, diagram_id)
    if diagram is None:
        raise _not_found("Diagram")
    access = get_project_access(diagram.project_id, current_user, db)
    if access.member.role not in EDIT_ROLES:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot edit diagrams")
    if diagram.status is DesignStatus.APPROVED and payload.status is not DesignStatus.REJECTED:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Approved diagrams cannot be edited")
    try:
        return update_diagram(db, diagram, payload, current_user.id)
    except LookupError:
        raise _not_found("Architecture") from None
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Diagram could not be updated") from None
