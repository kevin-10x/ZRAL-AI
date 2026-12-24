from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.uml_agent import UMLAgent
from app.models.entities import AgentRun, Architecture, Diagram, DiagramType, Project, Requirement, RequirementStatus
from app.schemas.designs import DiagramCreate
from app.schemas.uml import UMLDiagramOutput, UMLValidationResult
from app.services.ai.base import AIProvider
from app.services.design_service import create_diagram, get_diagram
from app.services.uml_renderer import render_mermaid
from app.services.uml_validation import validate_uml_diagram


class UMLValidationError(ValueError):
    def __init__(self, result: UMLValidationResult) -> None:
        self.result = result
        super().__init__("Generated UML diagram failed deterministic validation")


async def generate_uml_diagram(
    db: Session,
    project: Project,
    architecture_id: UUID,
    user_id: UUID,
    diagram_type: DiagramType,
    title: str,
    description: str | None = None,
    provider: AIProvider | None = None,
) -> tuple[Diagram, UMLDiagramOutput, UMLValidationResult, AgentRun]:
    architecture = db.scalar(select(Architecture).where(Architecture.id == architecture_id, Architecture.project_id == project.id))
    if architecture is None:
        raise LookupError("architecture")
    run, generated, requirements = await UMLAgent(provider).generate(
        db, project, architecture, user_id, diagram_type, title, description
    )
    validation = validate_uml_diagram(generated, requirements, architecture, expected_type=diagram_type)
    if validation.status == "invalid":
        _mark_run_failed(db, run, "UMLValidationError")
        raise UMLValidationError(validation)
    mermaid = render_mermaid(generated)
    diagram = create_diagram(
        db,
        project,
        user_id,
        DiagramCreate(
            name=generated.title,
            diagram_type=generated.diagram_type,
            architecture_id=architecture.id,
            description=generated.description,
            specification=generated.model_dump(mode="json"),
            mermaid_source=mermaid,
        ),
        agent_run_id=run.id,
        validation_results=[validation.model_dump(mode="json")],
    )
    run.output_data = {**(run.output_data or {}), "diagram_id": str(diagram.id), "architecture_id": str(architecture.id), "user_id": str(user_id)}
    db.commit()
    db.refresh(diagram)
    db.refresh(run)
    return diagram, generated, validation, run


def validate_saved_diagram(
    db: Session,
    diagram: Diagram,
    specification: dict | None = None,
) -> UMLValidationResult:
    architecture = db.scalar(select(Architecture).where(Architecture.id == diagram.architecture_id, Architecture.project_id == diagram.project_id)) if diagram.architecture_id else None
    if architecture is None:
        return UMLValidationResult(status="invalid", errors=["diagram has no architecture belonging to its project"], checks_performed=["architecture_consistency"])
    requirements = list(
        db.scalars(
            select(Requirement).where(Requirement.project_id == diagram.project_id, Requirement.status == RequirementStatus.APPROVED)
        ).all()
    )
    return validate_uml_diagram(
        diagram.specification if specification is None else specification,
        requirements,
        architecture,
        expected_type=diagram.diagram_type,
    )


def list_diagram_versions(db: Session, diagram_id: UUID):
    from app.models.entities import DiagramVersion

    return list(db.scalars(select(DiagramVersion).where(DiagramVersion.diagram_id == diagram_id).order_by(DiagramVersion.version.desc())).all())


def _mark_run_failed(db: Session, run: object, category: str) -> None:
    run.status = "failed"
    run.completed_at = datetime.now(UTC)
    run.error_message = category
    db.commit()
