import asyncio
from typing import Any
from uuid import uuid4

import pytest

from app.agents.uml_agent import UMLAgent
from app.models.entities import Architecture, Project, ProjectStatus, Requirement, RequirementPriority, RequirementStatus, RequirementType, AgentRun, AgentRunStatus, DiagramType
from app.services.ai.exceptions import AIInvalidResponseError, AITimeoutError


class Provider:
    model_name = "test-uml-model"

    def __init__(self, response: dict[str, Any] | None = None, error: Exception | None = None) -> None:
        self.response = response or {}
        self.error = error
        self.prompt = ""

    async def generate_structured(self, *, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        del system_prompt
        self.prompt = user_prompt
        if self.error:
            raise self.error
        return self.response


class Result:
    def __init__(self, values: list[Any]) -> None:
        self.values = values

    def all(self) -> list[Any]:
        return self.values


class Session:
    def __init__(self, requirements: list[Requirement]) -> None:
        self.requirements = requirements
        self.added: list[Any] = []
        self.rollbacks = 0

    def scalars(self, statement: Any) -> Result:
        del statement
        return Result(self.requirements)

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


def valid_response(architecture: Architecture, requirement: Requirement) -> dict[str, Any]:
    return {"diagram_type": "class", "title": "Users", "description": "User classes", "actors": [], "nodes": [], "classes": [{"id": "User", "name": "User", "attributes": [], "methods": []}], "relationships": [], "messages": [], "activities": [], "decision_branches": [], "components": [], "interfaces": [], "deployment_nodes": [], "connections": [], "source_requirement_ids": [str(requirement.id)], "source_architecture_id": str(architecture.id), "assumptions": [], "unresolved_questions": []}


def setup() -> tuple[Project, Architecture, Requirement]:
    project = Project(id=uuid4(), workspace_id=uuid4(), created_by=uuid4(), name="Atlas", project_type="web", status=ProjectStatus.DRAFT)
    architecture = Architecture(id=uuid4(), project_id=project.id, created_by=project.created_by, name="Atlas", architecture_type="layered")
    requirement = Requirement(id=uuid4(), project_id=project.id, requirement_code="FR-001", title="Users", description="Manage users", requirement_type=RequirementType.FUNCTIONAL, priority=RequirementPriority.HIGH, status=RequirementStatus.APPROVED)
    return project, architecture, requirement


def test_agent_uses_approved_context_and_records_completed_run() -> None:
    project, architecture, requirement = setup()
    provider = Provider(valid_response(architecture, requirement))
    run, output, requirements = asyncio.run(UMLAgent(provider).generate(Session([requirement]), project, architecture, project.created_by, DiagramType.CLASS, "Users"))
    assert run.status is AgentRunStatus.COMPLETED
    assert output.diagram_type is DiagramType.CLASS
    assert requirements == [requirement]
    assert str(architecture.id) in provider.prompt
    assert next(item for item in provider.prompt.split("approved") if item)


def test_agent_rejects_missing_approved_requirements() -> None:
    project, architecture, _ = setup()
    with pytest.raises(ValueError, match="approved"):
        asyncio.run(UMLAgent(Provider()).generate(Session([]), project, architecture, project.created_by, DiagramType.CLASS, "Users"))


@pytest.mark.parametrize("error", [AIInvalidResponseError("bad"), AITimeoutError()])
def test_agent_records_provider_failures(error: Exception) -> None:
    project, architecture, requirement = setup()
    db = Session([requirement])
    with pytest.raises(type(error)):
        asyncio.run(UMLAgent(Provider(error=error)).generate(db, project, architecture, project.created_by, DiagramType.CLASS, "Users"))
    assert next(item for item in db.added if isinstance(item, AgentRun)).status is AgentRunStatus.FAILED
