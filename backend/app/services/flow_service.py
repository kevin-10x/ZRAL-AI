from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import (
    DesignStatus,
    Project,
    Requirement,
    ScreenDesign,
    UserFlow,
    UserFlowVersion,
)
from app.schemas.flows import (
    FlowValidationResult,
    UserFlowCreate,
    UserFlowSpecification,
    UserFlowUpdate,
)
from app.schemas.uiux import DesignReviewRequest
from app.services.flow_validation import validate_user_flow
from app.services.uiux_service import ReadOnlyDesignError, _apply_review_state


def _validate_flow_references(
    db: Session,
    project_id: UUID,
    specification: UserFlowSpecification,
) -> tuple[set[UUID], set[UUID]]:
    screen_ids = {node.screen_id for node in specification.nodes if node.screen_id is not None}
    known_screen_ids: set[UUID] = set()
    if screen_ids:
        known_screen_ids = set(db.scalars(
            select(ScreenDesign.id).where(
                ScreenDesign.project_id == project_id,
                ScreenDesign.id.in_(screen_ids),
            )
        ).all())
        if known_screen_ids != screen_ids:
            raise LookupError("screen")

    req_ids = set(specification.source_requirement_ids)
    known_req_ids: set[UUID] = set()
    if req_ids:
        known_req_ids = set(db.scalars(
            select(Requirement.id).where(
                Requirement.project_id == project_id,
                Requirement.id.in_(req_ids),
            )
        ).all())
        if known_req_ids != req_ids:
            raise LookupError("requirement")

    return known_screen_ids, known_req_ids


def record_user_flow_version(flow: UserFlow, user_id: UUID) -> UserFlowVersion:
    return UserFlowVersion(
        id=uuid4(),
        user_flow_id=flow.id,
        version=flow.version,
        snapshot={
            "name": flow.name,
            "description": flow.description,
            "specification": flow.specification,
            "status": flow.status.value,
            "created_by": str(flow.created_by),
            "reviewed_by": str(flow.reviewed_by) if flow.reviewed_by else None,
            "review_comments": flow.review_comments,
            "approved_at": flow.approved_at.isoformat() if flow.approved_at else None,
            "rejected_at": flow.rejected_at.isoformat() if flow.rejected_at else None,
        },
        created_by=user_id,
    )


def create_user_flow(
    db: Session,
    project: Project,
    user_id: UUID,
    payload: UserFlowCreate,
) -> UserFlow:
    _validate_flow_references(db, project.id, payload.specification)
    flow = UserFlow(
        id=uuid4(),
        project_id=project.id,
        name=payload.name,
        description=payload.description,
        specification=payload.specification.model_dump(mode="json"),
        version=1,
        status=DesignStatus.DRAFT,
        created_by=user_id,
    )
    db.add(flow)
    db.add(record_user_flow_version(flow, user_id))
    db.commit()
    db.refresh(flow)
    return flow


def list_user_flows(db: Session, project_id: UUID) -> list[UserFlow]:
    return list(db.scalars(
        select(UserFlow)
        .where(UserFlow.project_id == project_id)
        .order_by(UserFlow.updated_at.desc(), UserFlow.id)
    ).all())


def get_user_flow(
    db: Session,
    flow_id: UUID,
    project_id: UUID | None = None,
) -> UserFlow | None:
    statement = select(UserFlow).where(UserFlow.id == flow_id)
    if project_id is not None:
        statement = statement.where(UserFlow.project_id == project_id)
    return db.scalar(statement)


def update_user_flow(
    db: Session,
    flow: UserFlow,
    payload: UserFlowUpdate,
    user_id: UUID,
) -> UserFlow:
    if flow.status is not DesignStatus.DRAFT:
        raise ReadOnlyDesignError("Only draft user flows can be edited")
    values = payload.model_dump(exclude_unset=True, mode="python")
    specification = values.pop("specification", None)
    if specification is not None:
        _validate_flow_references(db, flow.project_id, payload.specification)
        values["specification"] = payload.specification.model_dump(mode="json")
    for field, value in values.items():
        setattr(flow, field, value)
    flow.version += 1
    db.add(record_user_flow_version(flow, user_id))
    db.commit()
    db.refresh(flow)
    return flow


def delete_user_flow(db: Session, flow: UserFlow) -> None:
    if flow.status is not DesignStatus.DRAFT:
        raise ReadOnlyDesignError("Only draft user flows can be deleted")
    db.delete(flow)
    db.commit()


def review_user_flow(
    db: Session,
    flow: UserFlow,
    payload: DesignReviewRequest,
    reviewer_id: UUID,
) -> UserFlow:
    _apply_review_state(flow, payload, reviewer_id)
    flow.version += 1
    db.add(record_user_flow_version(flow, reviewer_id))
    db.commit()
    db.refresh(flow)
    return flow


def list_user_flow_versions(db: Session, flow_id: UUID) -> list[UserFlowVersion]:
    return list(db.scalars(
        select(UserFlowVersion)
        .where(UserFlowVersion.user_flow_id == flow_id)
        .order_by(UserFlowVersion.version)
    ).all())


def validate_project_user_flow(
    db: Session,
    flow: UserFlow,
    candidate: UserFlowSpecification | None = None,
) -> FlowValidationResult:
    specification = candidate if candidate is not None else UserFlowSpecification.model_validate(flow.specification)
    known_screen_ids = set(db.scalars(
        select(ScreenDesign.id).where(ScreenDesign.project_id == flow.project_id)
    ).all())
    known_req_ids = set(db.scalars(
        select(Requirement.id).where(Requirement.project_id == flow.project_id)
    ).all())
    return validate_user_flow(
        specification,
        known_screen_ids=known_screen_ids,
        known_requirement_ids=known_req_ids,
        flow_name=flow.name,
        flow_description=flow.description,
    )
