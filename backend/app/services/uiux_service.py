from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.agents.uiux_agent import UIUXAgent
from app.models.entities import (
    AgentRun,
    AgentRunStatus,
    Architecture,
    DesignStatus,
    DesignSystem,
    DesignSystemVersion,
    Project,
    Requirement,
    RequirementStatus,
    ScreenDesign,
    ScreenDesignVersion,
)
from app.schemas.uiux import (
    DesignSystemCreate,
    DesignSystemSpecification,
    DesignSystemUpdate,
    DesignReviewRequest,
    DesignToken,
    GeneratedNavigationReference,
    ScreenDesignCreate,
    ScreenDesignSpecification,
    ScreenDesignUpdate,
    UIUXGenerationRequest,
    UIUXGenerationResponse,
    UIUXValidationFinding,
    UIUXValidationResult,
)
from app.services.ai.base import AIProvider
from app.services.ai.exceptions import AIInvalidResponseError
from app.services.uiux_validation import validate_uiux_screens
from pydantic import ValidationError


class DuplicateDesignSystemError(Exception):
    pass


class ReadOnlyDesignError(Exception):
    pass


class NoApprovedUIUXRequirementsError(ValueError):
    pass


class UIUXValidationError(ValueError):
    def __init__(self, result: UIUXValidationResult) -> None:
        self.result = result
        super().__init__("Generated UI/UX screens failed deterministic validation")


def _validate_screen_references(
    db: Session,
    project_id: UUID,
    specification: ScreenDesignSpecification,
) -> None:
    if specification.source_architecture_id is not None:
        architecture_id = db.scalar(
            select(Architecture.id).where(
                Architecture.id == specification.source_architecture_id,
                Architecture.project_id == project_id,
            )
        )
        if architecture_id is None:
            raise LookupError("architecture")

    requirement_ids = set(specification.source_requirement_ids)
    if requirement_ids:
        known_requirement_ids = set(db.scalars(
            select(Requirement.id).where(
                Requirement.project_id == project_id,
                Requirement.id.in_(requirement_ids),
            )
        ).all())
        if known_requirement_ids != requirement_ids:
            raise LookupError("requirement")

    screen_ids = {
        reference.target_screen_id
        for reference in specification.navigation_references
    }
    if screen_ids:
        known_screen_ids = set(db.scalars(
            select(ScreenDesign.id).where(
                ScreenDesign.project_id == project_id,
                ScreenDesign.id.in_(screen_ids),
            )
        ).all())
        if known_screen_ids != screen_ids:
            raise LookupError("screen")


def create_screen_design(
    db: Session,
    project: Project,
    user_id: UUID,
    payload: ScreenDesignCreate,
) -> ScreenDesign:
    _validate_screen_references(db, project.id, payload.specification)
    screen = ScreenDesign(
        id=uuid4(),
        project_id=project.id,
        architecture_id=payload.specification.source_architecture_id,
        name=payload.name,
        description=payload.description,
        screen_type=payload.specification.metadata.screen_type,
        platform=payload.specification.metadata.platform,
        specification=payload.specification.model_dump(mode="json"),
        version=1,
        status=DesignStatus.DRAFT,
        created_by=user_id,
    )
    db.add(screen)
    db.add(record_screen_design_version(screen, user_id))
    db.commit()
    db.refresh(screen)
    return screen


async def generate_uiux_designs(
    db: Session,
    project: Project,
    user_id: UUID,
    request: UIUXGenerationRequest,
    provider: AIProvider | None = None,
) -> UIUXGenerationResponse:
    if request.project_id != project.id:
        raise LookupError("project")
    requirements = list(db.scalars(
        select(Requirement)
        .where(
            Requirement.project_id == project.id,
            Requirement.status == RequirementStatus.APPROVED,
        )
        .order_by(Requirement.requirement_code)
    ).all())
    if not requirements:
        raise NoApprovedUIUXRequirementsError(
            "At least one approved requirement is needed before UI/UX generation"
        )

    architecture: Architecture | None = None
    if request.architecture_id is not None:
        architecture = db.scalar(
            select(Architecture).where(
                Architecture.id == request.architecture_id,
                Architecture.project_id == project.id,
            )
        )
        if architecture is None:
            raise LookupError("architecture")

    design_system: DesignSystem | None
    if request.design_system_id is not None:
        design_system = get_design_system(db, request.design_system_id, project.id)
        if design_system is None:
            raise LookupError("design_system")
    else:
        design_system = get_project_design_system(db, project.id)

    run, output = await UIUXAgent(provider).generate(
        db,
        project,
        user_id,
        request,
        requirements,
        architecture,
        design_system,
    )
    if output.status == "needs_clarification":
        validation = UIUXValidationResult(
            status="needs_clarification",
            warnings=output.clarification_questions,
            checks_performed=["requirements_sufficiency"],
            findings=[
                UIUXValidationFinding(
                    rule_id="requirements_need_clarification",
                    severity="warning",
                    status="needs_clarification",
                    message=question,
                )
                for question in output.clarification_questions
            ],
        )
        run.output_data = {
            **(run.output_data or {}),
            "validation": validation.model_dump(mode="json"),
        }
        db.commit()
        db.refresh(run)
        return UIUXGenerationResponse(
            project_id=project.id,
            architecture_id=architecture.id if architecture is not None else None,
            design_system_id=design_system.id if design_system is not None else None,
            status="needs_clarification",
            validation=validation,
            clarification_questions=output.clarification_questions,
            assumptions=output.assumptions,
            agent_run=run,
        )

    screen_ids = {generated.screen_key: uuid4() for generated in output.screens}
    screen_records: list[ScreenDesign] = []
    assumptions = list(output.assumptions)
    if design_system is None:
        assumptions.append(
            "No project design system was supplied; visual values are recommendations to confirm."
        )
    try:
        for generated in output.screens:
            specification = generated.specification.model_dump(mode="json")
            specification["screen_key"] = generated.screen_key
            specification["source_architecture_id"] = (
                str(architecture.id) if architecture is not None else None
            )
            specification["assumptions"] = [
                *specification["assumptions"],
                *assumptions,
            ]
            specification["navigation_references"] = [
                _canonical_navigation_reference(reference, screen_ids)
                for reference in generated.navigation
            ]
            canonical_specification = ScreenDesignSpecification.model_validate(specification)
            screen_records.append(ScreenDesign(
                id=screen_ids[generated.screen_key],
                project_id=project.id,
                architecture_id=architecture.id if architecture is not None else None,
                name=generated.name,
                description=generated.description,
                screen_type=canonical_specification.metadata.screen_type,
                platform=canonical_specification.metadata.platform,
                specification=canonical_specification.model_dump(mode="json"),
                version=1,
                status=DesignStatus.DRAFT,
                created_by=user_id,
                agent_run_id=run.id,
            ))
    except (ValidationError, ValueError) as exc:
        _mark_uiux_run_failed(db, run, "AIInvalidResponseError")
        raise AIInvalidResponseError("AI output could not be normalized into screen specifications") from exc

    validation = validate_uiux_screens(
        screen_records,
        requirements,
        architecture,
        design_system,
        request.target_platform,
    )
    if validation.status == "invalid":
        _mark_uiux_run_failed(db, run, "UIUXValidationError")
        raise UIUXValidationError(validation)

    snapshots = [
        record_screen_design_version(screen, user_id)
        for screen in screen_records
    ]
    run.output_data = {
        **(run.output_data or {}),
        "screen_ids": [str(screen.id) for screen in screen_records],
        "validation": validation.model_dump(mode="json"),
        "assumptions": assumptions,
    }
    run.output_summary = (
        f"Generated {len(screen_records)} screen draft(s); validation status: {validation.status}."
    )
    try:
        db.add_all([*screen_records, *snapshots])
        db.commit()
    except SQLAlchemyError:
        _mark_uiux_run_failed(db, run, "ScreenPersistenceError")
        raise
    for screen in screen_records:
        db.refresh(screen)
    db.refresh(run)

    return UIUXGenerationResponse(
        project_id=project.id,
        architecture_id=architecture.id if architecture is not None else None,
        design_system_id=design_system.id if design_system is not None else None,
        status=validation.status,
        screens=screen_records,
        validation=validation,
        clarification_questions=[],
        assumptions=assumptions,
        agent_run=run,
    )


def _canonical_navigation_reference(
    reference: GeneratedNavigationReference,
    screen_ids: dict[str, UUID],
) -> dict[str, object]:
    target_screen_id = screen_ids.get(reference.target_screen_key)
    if target_screen_id is None:
        raise ValueError(f"Unknown generated screen key: {reference.target_screen_key}")
    return {
        "id": reference.id,
        "target_screen_id": str(target_screen_id),
        "label": reference.label,
        "trigger": reference.trigger,
        "condition": reference.condition,
        "allowed_user_roles": reference.allowed_user_roles,
    }


def _mark_uiux_run_failed(db: Session, run: AgentRun, error_name: str) -> None:
    db.rollback()
    run.status = AgentRunStatus.FAILED
    run.completed_at = datetime.now(UTC)
    run.error_message = error_name
    try:
        db.add(run)
        db.commit()
    except Exception:
        db.rollback()


def list_screen_designs(db: Session, project_id: UUID) -> list[ScreenDesign]:
    return list(db.scalars(
        select(ScreenDesign)
        .where(ScreenDesign.project_id == project_id)
        .order_by(ScreenDesign.created_at, ScreenDesign.id)
    ).all())


def get_screen_design(
    db: Session,
    screen_id: UUID,
    project_id: UUID | None = None,
) -> ScreenDesign | None:
    statement = select(ScreenDesign).where(ScreenDesign.id == screen_id)
    if project_id is not None:
        statement = statement.where(ScreenDesign.project_id == project_id)
    return db.scalar(statement)


def update_screen_design(
    db: Session,
    screen: ScreenDesign,
    payload: ScreenDesignUpdate,
    user_id: UUID,
) -> ScreenDesign:
    if screen.status is not DesignStatus.DRAFT:
        raise ReadOnlyDesignError("Only draft screen designs can be edited")
    values = payload.model_dump(exclude_unset=True, mode="python")
    specification = values.pop("specification", None)
    if specification is not None:
        _validate_screen_references(db, screen.project_id, payload.specification)
        values["specification"] = payload.specification.model_dump(mode="json")
        values["architecture_id"] = payload.specification.source_architecture_id
        values["screen_type"] = payload.specification.metadata.screen_type
        values["platform"] = payload.specification.metadata.platform
    for field, value in values.items():
        setattr(screen, field, value)
    screen.version += 1
    db.add(record_screen_design_version(screen, user_id))
    db.commit()
    db.refresh(screen)
    return screen


def review_screen_design(
    db: Session,
    screen: ScreenDesign,
    payload: DesignReviewRequest,
    reviewer_id: UUID,
) -> ScreenDesign:
    _apply_review_state(screen, payload, reviewer_id)
    screen.version += 1
    db.add(record_screen_design_version(screen, reviewer_id))
    db.commit()
    db.refresh(screen)
    return screen


def record_screen_design_version(
    db_screen: ScreenDesign,
    user_id: UUID,
) -> ScreenDesignVersion:
    return ScreenDesignVersion(
        id=uuid4(),
        screen_design_id=db_screen.id,
        version=db_screen.version,
        snapshot={
            "name": db_screen.name,
            "description": db_screen.description,
            "screen_type": db_screen.screen_type,
            "platform": db_screen.platform,
            "architecture_id": str(db_screen.architecture_id) if db_screen.architecture_id else None,
            "specification": db_screen.specification,
            "status": db_screen.status.value,
            "created_by": str(db_screen.created_by),
            "agent_run_id": str(db_screen.agent_run_id) if db_screen.agent_run_id else None,
            "reviewed_by": str(db_screen.reviewed_by) if db_screen.reviewed_by else None,
            "review_comments": db_screen.review_comments,
            "approved_at": db_screen.approved_at.isoformat() if db_screen.approved_at else None,
            "rejected_at": db_screen.rejected_at.isoformat() if db_screen.rejected_at else None,
        },
        created_by=user_id,
    )


def list_screen_design_versions(db: Session, screen_id: UUID) -> list[ScreenDesignVersion]:
    return list(db.scalars(
        select(ScreenDesignVersion)
        .where(ScreenDesignVersion.screen_design_id == screen_id)
        .order_by(ScreenDesignVersion.version)
    ).all())


def get_project_design_system(db: Session, project_id: UUID) -> DesignSystem | None:
    return db.scalar(select(DesignSystem).where(DesignSystem.project_id == project_id))


def get_design_system(
    db: Session,
    design_system_id: UUID,
    project_id: UUID | None = None,
) -> DesignSystem | None:
    statement = select(DesignSystem).where(DesignSystem.id == design_system_id)
    if project_id is not None:
        statement = statement.where(DesignSystem.project_id == project_id)
    return db.scalar(statement)


def create_design_system(
    db: Session,
    project: Project,
    user_id: UUID,
    payload: DesignSystemCreate,
) -> DesignSystem:
    if get_project_design_system(db, project.id) is not None:
        raise DuplicateDesignSystemError("A design system already exists for this project")
    design_system = DesignSystem(
        id=uuid4(),
        project_id=project.id,
        name=payload.name,
        description=payload.description,
        specification=payload.specification.model_dump(mode="json"),
        version=1,
        status=DesignStatus.DRAFT,
        created_by=user_id,
    )
    db.add(design_system)
    db.add(record_design_system_version(design_system, user_id))
    db.commit()
    db.refresh(design_system)
    return design_system


def update_design_system(
    db: Session,
    design_system: DesignSystem,
    payload: DesignSystemUpdate,
    user_id: UUID,
) -> DesignSystem:
    if design_system.status is not DesignStatus.DRAFT:
        raise ReadOnlyDesignError("Only draft design systems can be edited")
    values = payload.model_dump(exclude_unset=True, mode="python")
    specification = values.pop("specification", None)
    if specification is not None:
        values["specification"] = payload.specification.model_dump(mode="json")
    for field, value in values.items():
        setattr(design_system, field, value)
    design_system.version += 1
    db.add(record_design_system_version(design_system, user_id))
    db.commit()
    db.refresh(design_system)
    return design_system


def review_design_system(
    db: Session,
    design_system: DesignSystem,
    payload: DesignReviewRequest,
    reviewer_id: UUID,
) -> DesignSystem:
    _apply_review_state(design_system, payload, reviewer_id)
    design_system.version += 1
    db.add(record_design_system_version(design_system, reviewer_id))
    db.commit()
    db.refresh(design_system)
    return design_system


def record_design_system_version(
    design_system: DesignSystem,
    user_id: UUID,
) -> DesignSystemVersion:
    return DesignSystemVersion(
        id=uuid4(),
        design_system_id=design_system.id,
        version=design_system.version,
        snapshot={
            "name": design_system.name,
            "description": design_system.description,
            "specification": design_system.specification,
            "status": design_system.status.value,
            "created_by": str(design_system.created_by),
            "agent_run_id": str(design_system.agent_run_id) if design_system.agent_run_id else None,
            "reviewed_by": str(design_system.reviewed_by) if design_system.reviewed_by else None,
            "review_comments": design_system.review_comments,
            "approved_at": design_system.approved_at.isoformat() if design_system.approved_at else None,
            "rejected_at": design_system.rejected_at.isoformat() if design_system.rejected_at else None,
        },
        created_by=user_id,
    )


def _apply_review_state(
    artifact: ScreenDesign | DesignSystem,
    payload: DesignReviewRequest,
    reviewer_id: UUID,
) -> None:
    if artifact.status not in (DesignStatus.DRAFT, DesignStatus.UNDER_REVIEW, DesignStatus.REJECTED):
        raise ReadOnlyDesignError("Approved designs cannot be reviewed")
    target_status = DesignStatus(payload.status)
    if target_status is DesignStatus.DRAFT:
        if artifact.status is not DesignStatus.REJECTED:
            raise ReadOnlyDesignError("Only rejected designs can be returned to draft")
        artifact.status = DesignStatus.DRAFT
        return
    now = datetime.now(UTC)
    artifact.status = target_status
    artifact.reviewed_by = reviewer_id
    artifact.review_comments = payload.review_comments
    artifact.approved_at = now if artifact.status is DesignStatus.APPROVED else None
    artifact.rejected_at = now if artifact.status is DesignStatus.REJECTED else None


def list_design_system_versions(db: Session, design_system_id: UUID) -> list[DesignSystemVersion]:
    return list(db.scalars(
        select(DesignSystemVersion)
        .where(DesignSystemVersion.design_system_id == design_system_id)
        .order_by(DesignSystemVersion.version)
    ).all())


def set_design_token(
    db: Session,
    design_system: DesignSystem,
    token_id: str,
    token: DesignToken,
    user_id: UUID,
) -> DesignSystem:
    if token.id != token_id:
        raise ValueError("Token ID in the path must match the request body")
    current = DesignSystemSpecification.model_validate(design_system.specification)
    tokens = list(current.tokens)
    index = next((i for i, existing in enumerate(tokens) if existing.id == token_id), None)
    if index is None:
        tokens.append(token)
    else:
        tokens[index] = token
    specification = DesignSystemSpecification(
        tokens=tokens,
        component_conventions=current.component_conventions,
        accessibility=current.accessibility,
    )
    return update_design_system(
        db,
        design_system,
        DesignSystemUpdate(specification=specification),
        user_id,
    )


def remove_design_token(
    db: Session,
    design_system: DesignSystem,
    token_id: str,
    user_id: UUID,
) -> DesignSystem:
    if design_system.status is not DesignStatus.DRAFT:
        raise ReadOnlyDesignError("Only draft design systems can be edited")
    current = DesignSystemSpecification.model_validate(design_system.specification)
    tokens = [token for token in current.tokens if token.id != token_id]
    if len(tokens) == len(current.tokens):
        raise LookupError("token")
    specification = DesignSystemSpecification(
        tokens=tokens,
        component_conventions=current.component_conventions,
        accessibility=current.accessibility,
    )
    return update_design_system(
        db,
        design_system,
        DesignSystemUpdate(specification=specification),
        user_id,
    )
