import asyncio
from typing import Any
from uuid import UUID, uuid4

from app.models.entities import Architecture, Project, ProjectStatus, Requirement, RequirementPriority, RequirementStatus, RequirementType
from app.services.architecture_service import generate_architecture


class Provider:
    model_name = "test-model"

    def __init__(self, requirement_id: UUID) -> None:
        self.requirement_id = requirement_id

    async def generate_structured(self, *, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        del system_prompt, user_prompt
        return {
            "architecture_name": "Generated System", "summary": "Generated summary", "architecture_pattern": "layered", "pattern_rationale": "Clear boundaries.",
            "frontend": {"approach": "Web", "technologies": []}, "backend": {"approach": "API", "technologies": []},
            "database": {"approach": "SQL", "technologies": []}, "deployment_design": {"approach": "Managed", "technologies": []},
            "components": [{"identifier": "api", "name": "API", "type": "service", "description": "API", "responsibility": "Handles requests", "inputs": [], "outputs": [], "dependencies": [], "related_requirement_ids": [str(self.requirement_id)]}],
            "interfaces": [], "data_flows": [], "integrations": [], "security_design": [], "scalability_design": [],
            "system_actors": [], "functional_requirements_analysis": [], "non_functional_requirements_analysis": [], "assumptions": [], "technical_risks": [], "unresolved_decisions": [],
            "requirement_traceability": [{"requirement_id": str(self.requirement_id), "requirement_code": "FR-001", "architectural_elements": ["api"], "rationale": "Implements the requirement."}],
        }


class Session:
    def __init__(self, requirements: list[Requirement]) -> None:
        self.requirements = requirements
        self.added: list[Any] = []

    def scalars(self, statement: Any) -> Any:
        del statement
        class Result:
            def all(inner_self) -> list[Requirement]:
                return self.requirements

        return Result()

    def scalar(self, statement: Any) -> Any:
        del statement
        return 0

    def add(self, value: Any) -> None:
        if getattr(value, "id", None) is None:
            value.id = uuid4()
        self.added.append(value)

    def flush(self) -> None:
        pass

    def commit(self) -> None:
        pass

    def refresh(self, value: Any) -> None:
        del value

    def rollback(self) -> None:
        pass


def test_generation_persists_a_draft_and_increments_from_existing_versions() -> None:
    project = Project(id=uuid4(), workspace_id=uuid4(), created_by=uuid4(), name="Atlas", project_type="web", status=ProjectStatus.DRAFT)
    requirement = Requirement(id=uuid4(), project_id=project.id, requirement_code="FR-001", title="Register", description="Register users", requirement_type=RequirementType.FUNCTIONAL, priority=RequirementPriority.HIGH, status=RequirementStatus.APPROVED)
    db = Session([requirement])

    architecture, output, validation, run = asyncio.run(generate_architecture(db, project, project.created_by, "System", Provider(requirement.id)))

    assert isinstance(architecture, Architecture)
    assert architecture.status.value == "draft"
    assert architecture.version == 1
    assert output.architecture_name == "Generated System"
    assert validation.status in {"valid", "warning"}
    assert run.output_data["architecture_id"] == str(architecture.id)
