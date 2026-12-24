from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agents.architecture_agent import ArchitectureAgent, NoApprovedRequirementsError
from app.models.entities import Architecture, DesignStatus, Project, Requirement, RequirementStatus
from app.schemas.architectures import ArchitectureOutput, ArchitectureValidationResult
from app.services.ai.base import AIProvider
from app.services.architecture_validation import validate_architecture


class ArchitectureValidationError(ValueError):
    def __init__(self, result: ArchitectureValidationResult) -> None:
        self.result = result
        super().__init__("Generated architecture failed deterministic validation")


async def generate_architecture(
    db: Session,
    project: Project,
    user_id: UUID,
    architecture_name: str,
    provider: AIProvider | None = None,
) -> tuple[Architecture, ArchitectureOutput, ArchitectureValidationResult, Any]:
    agent_run, generated = await ArchitectureAgent(provider).generate(db, project, user_id, architecture_name)
    requirements = list(
        db.scalars(
            select(Requirement).where(Requirement.project_id == project.id, Requirement.status == RequirementStatus.APPROVED)
        ).all()
    )
    validation = validate_architecture(generated, requirements)
    if validation.status == "invalid":
        _mark_run_failed(db, agent_run, "ArchitectureValidationError")
        raise ArchitectureValidationError(validation)

    latest_version = db.scalar(select(func.max(Architecture.version)).where(Architecture.project_id == project.id)) or 0
    architecture = Architecture(
        project_id=project.id,
        name=generated.architecture_name or architecture_name,
        description=generated.summary,
        architecture_type=generated.architecture_pattern,
        version=int(latest_version) + 1,
        status=DesignStatus.DRAFT,
        specification=generated.model_dump(mode="json"),
        components=[component.model_dump(mode="json") for component in generated.components],
        technology_recommendations=_technology_recommendations(generated),
        assumptions=[item.statement for item in generated.assumptions],
        technical_risks=[item.statement for item in generated.technical_risks],
        validation_results=[validation.model_dump(mode="json")],
        agent_run_id=agent_run.id,
        created_by=user_id,
    )
    db.add(architecture)
    db.flush()
    agent_run.output_data = {**(agent_run.output_data or {}), "architecture_id": str(architecture.id), "user_id": str(user_id)}
    db.commit()
    db.refresh(architecture)
    db.refresh(agent_run)
    return architecture, generated, validation, agent_run


def _technology_recommendations(generated: ArchitectureOutput) -> list[str]:
    values: list[str] = []
    for area in (generated.frontend, generated.backend, generated.database, generated.deployment_design):
        values.extend(technology.name for technology in area.technologies)
    return values


def _mark_run_failed(db: Session, run: Any, category: str) -> None:
    run.status = "failed"
    run.completed_at = datetime.now(UTC)
    run.error_message = category
    db.commit()
