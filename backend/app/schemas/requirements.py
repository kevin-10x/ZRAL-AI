from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.entities import RequirementPriority, RequirementStatus, RequirementType, RequirementValidationStatus, AgentRunStatus


class RequirementCandidate(BaseModel):
    requirement_code: str = Field(default="", max_length=100)
    title: str = Field(default="", max_length=255)
    description: str = Field(default="", max_length=10000)
    requirement_type: RequirementType
    priority: RequirementPriority
    acceptance_criteria: list[str] = Field(default_factory=list, max_length=20)
    rationale: str | None = Field(default=None, max_length=5000)
    assumptions: list[str] = Field(default_factory=list, max_length=20)

    @field_validator("requirement_code", "title", "description", mode="before")
    @classmethod
    def trim_required_text(cls, value: str) -> str:
        return value.strip() if isinstance(value, str) else value

    @field_validator("acceptance_criteria", "assumptions", mode="before")
    @classmethod
    def trim_list_values(cls, value: list[str]) -> list[str]:
        return [item.strip() for item in value if isinstance(item, str) and item.strip()] if isinstance(value, list) else value


class GeneratedRequirements(BaseModel):
    project_summary: str = Field(min_length=1, max_length=10000)
    functional_requirements: list[RequirementCandidate] = Field(default_factory=list, max_length=100)
    non_functional_requirements: list[RequirementCandidate] = Field(default_factory=list, max_length=100)
    ambiguities: list[str] = Field(default_factory=list, max_length=50)
    clarification_questions: list[str] = Field(default_factory=list, max_length=50)
    technical_risks: list[str] = Field(default_factory=list, max_length=50)
    recommendations: list[str] = Field(default_factory=list, max_length=50)
    assumptions: list[str] = Field(default_factory=list, max_length=50)


class RequirementsGenerateRequest(BaseModel):
    project_id: UUID
    idea: str = Field(min_length=10, max_length=20000)

    @field_validator("idea", mode="before")
    @classmethod
    def trim_idea(cls, value: str) -> str:
        return value.strip() if isinstance(value, str) else value


class ValidationMessage(BaseModel):
    code: str
    message: str
    suggestion: str | None = None


class RequirementResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    agent_run_id: UUID | None
    requirement_code: str
    title: str
    description: str
    requirement_type: RequirementType
    priority: RequirementPriority
    acceptance_criteria: list[str] | None
    rationale: str | None
    assumptions: list[str] | None
    status: RequirementStatus
    validation_status: RequirementValidationStatus
    validation_messages: list[ValidationMessage] | None
    approved_by: UUID | None
    approved_at: datetime | None
    rejected_by: UUID | None
    rejected_at: datetime | None
    rejection_reason: str | None
    created_at: datetime
    updated_at: datetime


class RequirementUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, min_length=1, max_length=10000)
    priority: RequirementPriority | None = None
    acceptance_criteria: list[str] | None = Field(default=None, min_length=1, max_length=20)
    rationale: str | None = Field(default=None, max_length=5000)
    assumptions: list[str] | None = Field(default=None, max_length=20)

    @field_validator("title", "description", "rationale", mode="before")
    @classmethod
    def trim_text(cls, value: str | None) -> str | None:
        return value.strip() if isinstance(value, str) else value

    @field_validator("acceptance_criteria", "assumptions", mode="before")
    @classmethod
    def trim_update_lists(cls, value: list[str] | None) -> list[str] | None:
        return [item.strip() for item in value if isinstance(item, str) and item.strip()] if isinstance(value, list) else value


class RequirementRejectRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=5000)

    @field_validator("reason", mode="before")
    @classmethod
    def trim_reason(cls, value: str) -> str:
        return value.strip() if isinstance(value, str) else value


class AgentRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    agent_type: str
    status: AgentRunStatus
    model: str | None
    input_data: dict
    output_data: dict | None
    error_message: str | None
    output_summary: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime


class RequirementsGenerationResponse(BaseModel):
    agent_run: AgentRunResponse
    project_summary: str
    requirements: list[RequirementResponse]
    ambiguities: list[str]
    clarification_questions: list[str]
    technical_risks: list[str]
    recommendations: list[str]
    assumptions: list[str]
