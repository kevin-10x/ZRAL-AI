from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.dependencies.auth import get_current_user
from app.dependencies.project import ProjectAccess, get_project_access, require_project_role
from app.models.entities import User, WorkspaceRole
from app.schemas.consistency import (
    ConsistencyImpactReport,
    ConsistencyImpactRequest,
    ConsistencyValidationReport,
    ConsistencyValidationRequest,
    ConsistencyValidationRunRecord,
    ConsistencyValidationRunResponse,
)
from app.services.consistency_validation import (
    analyze_change_impact,
    get_consistency_report,
    list_project_consistency_reports,
    load_consistency_context,
    report_is_stale,
    report_response,
    run_project_consistency_validation,
)

router = APIRouter(tags=["consistency"])
EDIT_ROLES = (WorkspaceRole.OWNER, WorkspaceRole.ADMIN, WorkspaceRole.EDITOR)


def _not_found(resource: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"{resource} not found")


@router.post(
    "/projects/{project_id}/consistency/validate",
    response_model=ConsistencyValidationRunResponse,
)
def validate_project_consistency(
    payload: ConsistencyValidationRequest,
    access: Annotated[ProjectAccess, Depends(require_project_role(*EDIT_ROLES))],
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ConsistencyValidationRunResponse:
    try:
        report = run_project_consistency_validation(
            db, access.project, current_user.id, payload.architecture_id
        )
        return ConsistencyValidationRunResponse.model_validate(report.model_dump())
    except LookupError:
        raise _not_found("Architecture") from None
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Consistency validation could not be saved",
        ) from None


@router.get(
    "/projects/{project_id}/consistency/reports",
    response_model=list[ConsistencyValidationRunRecord],
)
def get_project_consistency_reports(
    access: Annotated[ProjectAccess, Depends(get_project_access)],
    db: Annotated[Session, Depends(get_db)],
) -> list[ConsistencyValidationRunRecord]:
    records: list[ConsistencyValidationRunRecord] = []
    stale_by_architecture: dict[str | None, bool] = {}
    for run in list_project_consistency_reports(db, access.project.id):
        architecture_key = str(run.architecture_id) if run.architecture_id else None
        if architecture_key not in stale_by_architecture:
            stale_by_architecture[architecture_key] = report_is_stale(db, run)
        report = ConsistencyValidationReport.model_validate(run.result)
        report.is_stale = stale_by_architecture[architecture_key]
        records.append(ConsistencyValidationRunRecord(
            id=report.id,
            project_id=report.project_id,
            architecture_id=report.architecture_id,
            initiated_by=report.initiated_by,
            status=report.status,
            validated_at=report.validated_at,
            is_stale=report.is_stale,
            finding_count=len(report.findings),
            summary=report.summary,
        ))
    return records


@router.get(
    "/consistency/reports/{report_id}",
    response_model=ConsistencyValidationReport,
)
def get_one_consistency_report(
    report_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ConsistencyValidationReport:
    report = get_consistency_report(db, report_id)
    if report is None:
        raise _not_found("Consistency report")
    try:
        get_project_access(report.project_id, current_user, db)
    except HTTPException as error:
        if error.status_code == status.HTTP_404_NOT_FOUND:
            raise _not_found("Consistency report") from None
        raise
    return report_response(db, report)


@router.post(
    "/projects/{project_id}/consistency/impact",
    response_model=ConsistencyImpactReport,
)
def get_consistency_change_impact(
    payload: ConsistencyImpactRequest,
    access: Annotated[ProjectAccess, Depends(get_project_access)],
    db: Annotated[Session, Depends(get_db)],
) -> ConsistencyImpactReport:
    try:
        context = load_consistency_context(db, access.project, payload.architecture_id)
        return analyze_change_impact(
            context,
            requirement_id=payload.requirement_id,
            component_id=payload.component_id,
        )
    except LookupError as error:
        resource = "Architecture" if str(error) == "architecture" else "Requirement or component"
        raise _not_found(resource) from None

