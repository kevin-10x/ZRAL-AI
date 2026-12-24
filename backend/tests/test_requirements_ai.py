import asyncio
from typing import Any
from uuid import uuid4

import pytest
from app.agents.requirements_agent import RequirementsAgent
from app.main import app
from app.models.entities import AgentRun, AgentRunStatus, Project, ProjectStatus, Requirement, RequirementStatus, RequirementType, RequirementValidationStatus
from app.schemas.requirements import GeneratedRequirements, RequirementCandidate, RequirementRejectRequest
from app.services.ai.exceptions import AIConfigurationError, AIInvalidResponseError
from app.services.ai.openai_provider import OpenAIProvider
from app.services.requirements_validation import validate_generated_requirements
from app.services.requirements_service import RequirementApprovalError, approve_requirement, reject_requirement


class FakeProvider:
    model_name = "test-model"

    def __init__(self, response: dict[str, Any] | None = None, error: Exception | None = None) -> None:
        self.response = response
        self.error = error
        self.prompts: list[tuple[str, str]] = []

    async def generate_structured(self, *, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        self.prompts.append((system_prompt, user_prompt))
        if self.error:
            raise self.error
        return self.response or {}


class FakeResult:
    def __init__(self, values: list[Any] | None = None) -> None:
        self.values = values or []

    def scalars(self) -> "FakeResult":
        return self

    def all(self) -> list[Any]:
        return self.values


class FakeAgentSession:
    def __init__(self) -> None:
        self.added: list[Any] = []
        self.commits = 0
        self.rollbacks = 0

    def add(self, value: Any) -> None:
        if getattr(value, "id", None) is None:
            value.id = uuid4()
        self.added.append(value)

    def add_all(self, values: list[Any]) -> None:
        for value in values:
            self.add(value)

    def commit(self) -> None:
        self.commits += 1

    def refresh(self, value: Any) -> None:
        del value

    def rollback(self) -> None:
        self.rollbacks += 1


def candidate(*, code: str = "FR-001", description: str = "The system shall register students") -> RequirementCandidate:
    return RequirementCandidate(
        requirement_code=code,
        title="Student registration",
        description=description,
        requirement_type=RequirementType.FUNCTIONAL,
        priority="high",
        acceptance_criteria=["An administrator can register a student"],
        rationale="Supplied project need",
        assumptions=[],
    )


def generated(*candidates: RequirementCandidate) -> dict[str, Any]:
    return {
        "project_summary": "A school management system.",
        "functional_requirements": [item.model_dump(mode="json") for item in candidates],
        "non_functional_requirements": [],
        "ambiguities": [],
        "clarification_questions": [],
        "technical_risks": [],
        "recommendations": [],
        "assumptions": [],
    }


def test_validator_detects_duplicates_and_vague_language() -> None:
    value = GeneratedRequirements.model_validate(generated(candidate(), candidate(code="FR-001", description="The system should be fast and easy")))

    results = validate_generated_requirements(value)

    assert results[0].status.value == "valid"
    assert results[1].status.value == "invalid"
    assert {message["code"] for message in results[1].messages} >= {"duplicate_code", "vague_language"}


def test_validator_requires_measurable_non_functional_requirements() -> None:
    non_functional = candidate(description="The system should be highly available")
    non_functional = non_functional.model_copy(update={"requirement_type": RequirementType.NON_FUNCTIONAL})
    value = GeneratedRequirements(project_summary="Summary", non_functional_requirements=[non_functional])

    result = validate_generated_requirements(value)[0]

    assert result.status.value == "needs_clarification"
    assert result.messages[0]["code"] == "unmeasurable_non_functional"


def test_provider_requires_configuration_without_exposing_credentials() -> None:
    with pytest.raises(AIConfigurationError):
        OpenAIProvider(api_key="")


def test_agent_persists_requirements_and_records_completed_run() -> None:
    project = Project(id=uuid4(), workspace_id=uuid4(), created_by=uuid4(), name="School", project_type="web", status=ProjectStatus.DRAFT)
    provider = FakeProvider(generated(candidate()))
    db = FakeAgentSession()

    run, value = asyncio.run(RequirementsAgent(provider).generate(db, project, project.created_by, "Build a school management system for secondary schools"))  # type: ignore[arg-type]

    persisted_run = next(item for item in db.added if isinstance(item, AgentRun))
    persisted_requirements = [item for item in db.added if item.__class__.__name__ == "Requirement"]
    assert run.status is AgentRunStatus.COMPLETED
    assert persisted_run.output_summary == value.project_summary
    assert len(persisted_requirements) == 1
    assert persisted_requirements[0].status is RequirementStatus.VALIDATED
    assert "BEGIN USER IDEA" in provider.prompts[0][1]


def test_agent_marks_provider_failures_without_persisting_requirements() -> None:
    project = Project(id=uuid4(), workspace_id=uuid4(), created_by=uuid4(), name="School", project_type="web", status=ProjectStatus.DRAFT)
    db = FakeAgentSession()

    with pytest.raises(AIInvalidResponseError):
        asyncio.run(RequirementsAgent(FakeProvider(error=AIInvalidResponseError("bad response"))).generate(db, project, project.created_by, "Build a school management system"))  # type: ignore[arg-type]

    assert not [item for item in db.added if item.__class__.__name__ == "Requirement"]
    assert next(item for item in db.added if isinstance(item, AgentRun)).status is AgentRunStatus.FAILED
    assert db.rollbacks == 1


def test_phase_two_routes_are_registered() -> None:
    paths = app.openapi()["paths"]

    assert "/api/v1/ai/requirements/generate" in paths
    assert "/api/v1/projects/{project_id}/requirements" in paths
    assert "/api/v1/requirements/{requirement_id}/approve" in paths
    assert "/api/v1/projects/{project_id}/agent-runs" in paths


def test_invalid_requirement_cannot_be_approved() -> None:
    requirement = Requirement(
        id=uuid4(), project_id=uuid4(), requirement_code="NFR-001", title="Availability", description="Highly available",
        requirement_type=RequirementType.NON_FUNCTIONAL, priority="high", status=RequirementStatus.NEEDS_CLARIFICATION,
        validation_status=RequirementValidationStatus.NEEDS_CLARIFICATION,
    )

    with pytest.raises(RequirementApprovalError):
        approve_requirement(FakeAgentSession(), requirement, _user())  # type: ignore[arg-type]


def test_rejection_records_reviewer_timestamp_and_reason() -> None:
    requirement = Requirement(
        id=uuid4(), project_id=uuid4(), requirement_code="FR-001", title="Registration", description="Register students",
        requirement_type=RequirementType.FUNCTIONAL, priority="high", status=RequirementStatus.HUMAN_REVIEW,
        validation_status=RequirementValidationStatus.VALID,
    )
    reviewer = _user()

    rejected = reject_requirement(FakeAgentSession(), requirement, RequirementRejectRequest(reason="Clarify the identity source"), reviewer)  # type: ignore[arg-type]

    assert rejected.status is RequirementStatus.REJECTED
    assert rejected.rejected_by == reviewer.id
    assert rejected.rejected_at is not None
    assert rejected.rejection_reason == "Clarify the identity source"


def _user():
    from app.models.entities import User

    return User(id=uuid4(), full_name="Reviewer", email="reviewer@example.com", password_hash="hash")
