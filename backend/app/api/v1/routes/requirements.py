from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.dependencies.auth import get_current_user
from app.models.entities import User, WorkspaceRole
from app.schemas.requirements import AgentRunResponse, RequirementRejectRequest, RequirementResponse, RequirementUpdate
from app.services.requirements_service import RequirementApprovalError, approve_requirement, get_requirement_for_user, list_agent_runs, list_requirements, reject_requirement, update_requirement

router = APIRouter(tags=["requirements"])
EDIT_ROLES = {WorkspaceRole.OWNER, WorkspaceRole.ADMIN, WorkspaceRole.EDITOR}


@router.get("/projects/{project_id}/requirements", response_model=list[RequirementResponse])
def get_project_requirements(project_id: UUID, current_user: Annotated[User, Depends(get_current_user)], db: Annotated[Session, Depends(get_db)]) -> list[RequirementResponse]:
    requirements = list_requirements(db, project_id, current_user.id)
    if requirements is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    return [RequirementResponse.model_validate(requirement) for requirement in requirements]


@router.get("/projects/{project_id}/agent-runs", response_model=list[AgentRunResponse])
def get_project_agent_runs(project_id: UUID, current_user: Annotated[User, Depends(get_current_user)], db: Annotated[Session, Depends(get_db)]) -> list[AgentRunResponse]:
    runs = list_agent_runs(db, project_id, current_user.id)
    if runs is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    return [AgentRunResponse.model_validate(run) for run in runs]


@router.get("/requirements/{requirement_id}", response_model=RequirementResponse)
def get_requirement(requirement_id: UUID, current_user: Annotated[User, Depends(get_current_user)], db: Annotated[Session, Depends(get_db)]) -> RequirementResponse:
    result = get_requirement_for_user(db, requirement_id, current_user.id)
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Requirement not found")
    return RequirementResponse.model_validate(result[0])


@router.patch("/requirements/{requirement_id}", response_model=RequirementResponse)
def patch_requirement(requirement_id: UUID, payload: RequirementUpdate, current_user: Annotated[User, Depends(get_current_user)], db: Annotated[Session, Depends(get_db)]) -> RequirementResponse:
    result = get_requirement_for_user(db, requirement_id, current_user.id)
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Requirement not found")
    requirement, member = result
    if member.role not in EDIT_ROLES:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot edit requirements")
    return RequirementResponse.model_validate(update_requirement(db, requirement, payload))


@router.post("/requirements/{requirement_id}/approve", response_model=RequirementResponse)
def approve(requirement_id: UUID, current_user: Annotated[User, Depends(get_current_user)], db: Annotated[Session, Depends(get_db)]) -> RequirementResponse:
    result = get_requirement_for_user(db, requirement_id, current_user.id)
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Requirement not found")
    requirement, member = result
    if member.role not in EDIT_ROLES:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot approve requirements")
    try:
        return RequirementResponse.model_validate(approve_requirement(db, requirement, current_user))
    except RequirementApprovalError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from None


@router.post("/requirements/{requirement_id}/reject", response_model=RequirementResponse)
def reject(requirement_id: UUID, payload: RequirementRejectRequest, current_user: Annotated[User, Depends(get_current_user)], db: Annotated[Session, Depends(get_db)]) -> RequirementResponse:
    result = get_requirement_for_user(db, requirement_id, current_user.id)
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Requirement not found")
    requirement, member = result
    if member.role not in EDIT_ROLES:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot reject requirements")
    return RequirementResponse.model_validate(reject_requirement(db, requirement, payload, current_user))
