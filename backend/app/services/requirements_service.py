from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import AgentRun, Project, Requirement, RequirementStatus, RequirementValidationStatus, User, WorkspaceMember
from app.schemas.requirements import RequirementCandidate, RequirementRejectRequest, RequirementUpdate
from app.services.requirements_validation import validate_generated_requirements


class RequirementApprovalError(Exception):
    """Raised when a requirement is not eligible for the requested review action."""


def get_requirement_for_user(db: Session, requirement_id: UUID, user_id: UUID) -> tuple[Requirement, WorkspaceMember] | None:
    result = db.execute(
        select(Requirement, WorkspaceMember)
        .join(Project, Project.id == Requirement.project_id)
        .join(WorkspaceMember, WorkspaceMember.workspace_id == Project.workspace_id)
        .where(Requirement.id == requirement_id, WorkspaceMember.user_id == user_id)
    ).one_or_none()
    return result


def list_requirements(db: Session, project_id: UUID, user_id: UUID) -> list[Requirement] | None:
    has_access = db.scalar(
        select(WorkspaceMember.id)
        .join(Project, Project.workspace_id == WorkspaceMember.workspace_id)
        .where(Project.id == project_id, WorkspaceMember.user_id == user_id)
    )
    if has_access is None:
        return None
    return list(db.scalars(select(Requirement).where(Requirement.project_id == project_id).order_by(Requirement.requirement_code, Requirement.created_at)).all())


def update_requirement(db: Session, requirement: Requirement, payload: RequirementUpdate) -> Requirement:
    values = payload.model_dump(exclude_unset=True)
    for field, value in values.items():
        setattr(requirement, field, value)
    candidate = RequirementCandidate(
        requirement_code=requirement.requirement_code,
        title=requirement.title,
        description=requirement.description,
        requirement_type=requirement.requirement_type,
        priority=requirement.priority,
        acceptance_criteria=requirement.acceptance_criteria or [],
        rationale=requirement.rationale,
        assumptions=requirement.assumptions or [],
    )
    result = validate_generated_requirements(_single_candidate_response(candidate))[0]
    requirement.validation_status = result.status
    requirement.validation_messages = result.messages
    requirement.status = result.lifecycle_status
    requirement.approved_by = None
    requirement.approved_at = None
    requirement.rejected_by = None
    requirement.rejected_at = None
    requirement.rejection_reason = None
    db.commit()
    db.refresh(requirement)
    return requirement


def approve_requirement(db: Session, requirement: Requirement, reviewer: User) -> Requirement:
    if requirement.validation_status in {RequirementValidationStatus.INVALID, RequirementValidationStatus.NEEDS_CLARIFICATION}:
        raise RequirementApprovalError("Requirement must be corrected or clarified before approval")
    requirement.status = RequirementStatus.APPROVED
    requirement.approved_by = reviewer.id
    requirement.approved_at = datetime.now(UTC)
    requirement.rejected_by = None
    requirement.rejected_at = None
    requirement.rejection_reason = None
    db.commit()
    db.refresh(requirement)
    return requirement


def reject_requirement(db: Session, requirement: Requirement, payload: RequirementRejectRequest, reviewer: User) -> Requirement:
    requirement.status = RequirementStatus.REJECTED
    requirement.rejection_reason = payload.reason
    requirement.approved_by = None
    requirement.approved_at = None
    requirement.rejected_by = reviewer.id
    requirement.rejected_at = datetime.now(UTC)
    db.commit()
    db.refresh(requirement)
    return requirement


def list_agent_runs(db: Session, project_id: UUID, user_id: UUID) -> list[AgentRun] | None:
    has_access = db.scalar(
        select(WorkspaceMember.id)
        .join(Project, Project.workspace_id == WorkspaceMember.workspace_id)
        .where(Project.id == project_id, WorkspaceMember.user_id == user_id)
    )
    if has_access is None:
        return None
    return list(db.scalars(select(AgentRun).where(AgentRun.project_id == project_id).order_by(AgentRun.created_at.desc())).all())


def _single_candidate_response(candidate: RequirementCandidate):
    from app.schemas.requirements import GeneratedRequirements

    if candidate.requirement_type.value == "functional":
        return GeneratedRequirements(project_summary="Human-edited requirement", functional_requirements=[candidate])
    return GeneratedRequirements(project_summary="", non_functional_requirements=[candidate])
