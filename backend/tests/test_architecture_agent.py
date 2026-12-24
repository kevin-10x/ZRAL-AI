import asyncio
from typing import Any
from uuid import uuid4

import pytest

from app.agents.architecture_agent import ArchitectureAgent, NoApprovedRequirementsError
from app.models.entities import AgentRun, AgentRunStatus, Project, ProjectStatus, Requirement, RequirementPriority, RequirementStatus, RequirementType
from app.services.ai.exceptions import AIInvalidResponseError, AITimeoutError


class FakeProvider:
    model_name = "test-architecture-model"

    def __init__(self, response: dict[str, Any] | None = None, error: Exception | None = None) -> None:
        self.response = response
        self.error = error
        self.prompts: list[str] = []

    async def generate_structured(self, *, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        del system_prompt
        self.prompts.append(user_prompt)
        if self.error:
            raise self.error
        return self.response or {}


class FakeResult:
    def __init__(self, values: list[Any]) -> None:
        self.values = values

    def all(self) -> list[Any]:
        return self.values


class FakeSession:
    def __init__(self, requirements: list[Requirement]) -> None:
        self.requirements = requirements
        self.added: list[Any] = []
        self.rollbacks = 0

    def scalars(self, statement: Any) -> FakeResult:
        del statement
        return FakeResult(self.requirements)

    def add(self, value: Any) -> None:
        if getattr(value, "id", None) is None:
            value.id = uuid4()
        self.added.append(value)

    def commit(self) -> None:
        pass

    def refresh(self, value: Any) -> None:
        del value

    def rollback(self) -> None:
        self.rollbacks += 1


def requirement(project_id: Any, status: RequirementStatus = RequirementStatus.APPROVED) -> Requirement:
    return Requirement(
        id=uuid4(), project_id=project_id, requirement_code="FR-001", title="Register users",
        description="The system registers users.", requirement_type=RequirementType.FUNCTIONAL,
        priority=RequirementPriority.HIGH, status=status,
    )


def project() -> Project:
    return Project(id=uuid4(), workspace_id=uuid4(), created_by=uuid4(), name="Atlas", project_type="web", status=ProjectStatus.DRAFT)


def valid_output(requirement_item: Requirement) -> dict[str, Any]:
    return {
        "architecture_name": "Atlas Architecture", "summary": "A traceable architecture.",
        "architecture_pattern": "modular_monolith", "pattern_rationale": "Keeps boundaries clear.",
        "frontend": {"approach": "Web client", "technologies": []},
        "backend": {"approach": "HTTP service", "technologies": []},
        "database": {"approach": "Relational persistence", "technologies": []},
        "deployment_design": {"approach": "Managed application deployment", "technologies": []},
        "components": [{"identifier": "api", "name": "API", "type": "service", "description": "HTTP boundary", "responsibility": "Handles requests", "inputs": [], "outputs": [], "dependencies": [], "related_requirement_ids": [str(requirement_item.id)]}],
        "interfaces": [], "data_flows": [], "integrations": [], "security_design": [], "scalability_design": [],
        "system_actors": [], "functional_requirements_analysis": [], "non_functional_requirements_analysis": [],
        "assumptions": [], "technical_risks": [], "unresolved_decisions": [],
        "requirement_traceability": [{"requirement_id": str(requirement_item.id), "requirement_code": "FR-001", "architectural_elements": ["api"], "rationale": "API implements the requirement."}],
    }


def test_agent_uses_approved_requirements_and_records_completed_run() -> None:
    item_project = project()
    item = requirement(item_project.id)
    db = FakeSession([item])
    provider = FakeProvider(valid_output(item))

    run, output = asyncio.run(ArchitectureAgent(provider).generate(db, item_project, item_project.created_by, "Atlas Architecture"))

    assert run.status is AgentRunStatus.COMPLETED
    assert output.components[0].related_requirement_ids == [str(item.id)]
    assert str(item.id) in provider.prompts[0]
    assert isinstance(next(value for value in db.added if isinstance(value, AgentRun)), AgentRun)


def test_agent_rejects_projects_without_approved_requirements() -> None:
    item_project = project()
    with pytest.raises(NoApprovedRequirementsError, match="approved"):
        asyncio.run(ArchitectureAgent(FakeProvider()).generate(FakeSession([]), item_project, item_project.created_by, "Atlas"))


@pytest.mark.parametrize("error", [AIInvalidResponseError("bad JSON"), AITimeoutError()])
def test_agent_records_provider_failures_without_saving_architecture(error: Exception) -> None:
    item_project = project()
    item = requirement(item_project.id)
    db = FakeSession([item])
    with pytest.raises(type(error)):
        asyncio.run(ArchitectureAgent(FakeProvider(error=error)).generate(db, item_project, item_project.created_by, "Atlas"))
    assert next(value for value in db.added if isinstance(value, AgentRun)).status is AgentRunStatus.FAILED
