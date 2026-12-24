from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import Architecture, DesignStatus, Diagram, DiagramVersion, Project
from app.schemas.designs import ArchitectureCreate, ArchitectureUpdate, DiagramCreate, DiagramUpdate


def create_architecture(db: Session, project: Project, user_id: UUID, payload: ArchitectureCreate) -> Architecture:
    architecture = Architecture(
        project_id=project.id,
        name=payload.name,
        description=payload.description,
        architecture_type=payload.architecture_type,
        status=DesignStatus.DRAFT,
        specification=payload.specification,
        components=[component.model_dump(mode="json") for component in payload.components],
        technology_recommendations=payload.technology_recommendations,
        assumptions=payload.assumptions,
        technical_risks=payload.technical_risks,
        created_by=user_id,
    )
    db.add(architecture)
    db.commit()
    db.refresh(architecture)
    return architecture


def list_architectures(db: Session, project_id: UUID) -> list[Architecture]:
    return list(db.scalars(select(Architecture).where(Architecture.project_id == project_id).order_by(Architecture.created_at, Architecture.id)).all())


def get_architecture(db: Session, architecture_id: UUID, project_id: UUID | None = None) -> Architecture | None:
    statement = select(Architecture).where(Architecture.id == architecture_id)
    if project_id is not None:
        statement = statement.where(Architecture.project_id == project_id)
    return db.scalar(statement)


def update_architecture(db: Session, architecture: Architecture, payload: ArchitectureUpdate, reviewer_id: UUID | None = None) -> Architecture:
    values = payload.model_dump(exclude_unset=True)
    if "components" in values and values["components"] is not None:
        values["components"] = [component.model_dump(mode="json") for component in payload.components or []]
    if "validation_results" in values and values["validation_results"] is not None:
        values["validation_results"] = [result.model_dump(mode="json") for result in payload.validation_results or []]
    for field, value in values.items():
        setattr(architecture, field, value)
    _record_review_status(architecture, payload.status, reviewer_id)
    db.commit()
    db.refresh(architecture)
    return architecture


def _architecture_for_project(db: Session, architecture_id: UUID, project_id: UUID) -> Architecture | None:
    return db.scalar(select(Architecture).where(Architecture.id == architecture_id, Architecture.project_id == project_id))


def create_diagram(
    db: Session,
    project: Project,
    user_id: UUID,
    payload: DiagramCreate,
    *,
    agent_run_id: UUID | None = None,
    validation_results: list[dict] | None = None,
) -> Diagram:
    if payload.architecture_id is not None and _architecture_for_project(db, payload.architecture_id, project.id) is None:
        raise LookupError("architecture")
    diagram = Diagram(
        project_id=project.id,
        architecture_id=payload.architecture_id,
        name=payload.name,
        diagram_type=payload.diagram_type,
        version=1,
        status=DesignStatus.DRAFT,
        description=payload.description,
        specification=payload.specification,
        mermaid_source=payload.mermaid_source,
        validation_results=validation_results or [],
        agent_run_id=agent_run_id,
        created_by=user_id,
    )
    db.add(diagram)
    db.commit()
    db.refresh(diagram)
    record_diagram_version(db, diagram, user_id)
    db.commit()
    return diagram


def list_diagrams(db: Session, project_id: UUID) -> list[Diagram]:
    return list(db.scalars(select(Diagram).where(Diagram.project_id == project_id).order_by(Diagram.created_at, Diagram.id)).all())


def get_diagram(db: Session, diagram_id: UUID, project_id: UUID | None = None) -> Diagram | None:
    statement = select(Diagram).where(Diagram.id == diagram_id)
    if project_id is not None:
        statement = statement.where(Diagram.project_id == project_id)
    return db.scalar(statement)


def update_diagram(db: Session, diagram: Diagram, payload: DiagramUpdate, reviewer_id: UUID | None = None) -> Diagram:
    values = payload.model_dump(exclude_unset=True)
    if "validation_results" in values and values["validation_results"] is not None:
        values["validation_results"] = [result.model_dump(mode="json") for result in payload.validation_results or []]
    if "architecture_id" in values:
        if values["architecture_id"] is not None and _architecture_for_project(db, values["architecture_id"], diagram.project_id) is None:
            raise LookupError("architecture")
    for field, value in values.items():
        setattr(diagram, field, value)
    _record_review_status(diagram, payload.status, reviewer_id)
    diagram.version = (diagram.version or 1) + 1
    record_diagram_version(db, diagram, reviewer_id or diagram.created_by)
    db.commit()
    db.refresh(diagram)
    return diagram


def _record_review_status(item: Architecture | Diagram, status: object, reviewer_id: UUID | None) -> None:
    if status is DesignStatus.APPROVED:
        item.reviewed_by = reviewer_id
        item.approved_at = datetime.now(UTC)
        item.rejected_at = None
    elif status is DesignStatus.REJECTED:
        item.reviewed_by = reviewer_id
        item.rejected_at = datetime.now(UTC)
        item.approved_at = None


def record_diagram_version(db: Session, diagram: Diagram, user_id: UUID) -> DiagramVersion:
    version = DiagramVersion(
        diagram_id=diagram.id,
        version=diagram.version,
        snapshot={
            "name": diagram.name,
            "diagram_type": diagram.diagram_type.value,
            "description": diagram.description,
            "status": diagram.status.value,
            "specification": diagram.specification,
            "mermaid_source": diagram.mermaid_source,
            "metadata_json": diagram.metadata_json,
            "validation_results": diagram.validation_results,
            "architecture_id": str(diagram.architecture_id) if diagram.architecture_id else None,
            "agent_run_id": str(diagram.agent_run_id) if diagram.agent_run_id else None,
        },
        created_by=user_id,
    )
    db.add(version)
    return version
