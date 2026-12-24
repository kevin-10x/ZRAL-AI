from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.entities import AgentRunStatus, DesignStatus


Classification = Literal["explicit_stakeholder_requirement", "ai_recommendation", "assumption", "decision_required"]


class ArchitectureStatement(BaseModel):
    model_config = ConfigDict(extra="forbid")

    statement: str = Field(min_length=1, max_length=5000)
    classification: Classification


class ArchitectureTechnology(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=200)
    rationale: str = Field(min_length=1, max_length=5000)
    classification: Literal["ai_recommendation", "assumption", "decision_required"] = "ai_recommendation"


class ArchitectureArea(BaseModel):
    model_config = ConfigDict(extra="forbid")

    approach: str = Field(min_length=1, max_length=5000)
    technologies: list[ArchitectureTechnology] = Field(default_factory=list, max_length=50)
    classification: Literal["ai_recommendation", "assumption", "decision_required"] = "ai_recommendation"


class ArchitectureComponentDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    identifier: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=200)
    type: str = Field(min_length=1, max_length=100)
    description: str = Field(min_length=1, max_length=5000)
    responsibility: str = Field(min_length=1, max_length=5000)
    inputs: list[str] = Field(default_factory=list, max_length=100)
    outputs: list[str] = Field(default_factory=list, max_length=100)
    dependencies: list[str] = Field(default_factory=list, max_length=100)
    related_requirement_ids: list[str] = Field(default_factory=list, max_length=100)


class ArchitectureInterface(BaseModel):
    model_config = ConfigDict(extra="forbid")

    identifier: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=200)
    source_component_id: str = Field(min_length=1, max_length=100)
    target_component_id: str = Field(min_length=1, max_length=100)
    protocol: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=5000)
    related_requirement_ids: list[str] = Field(default_factory=list, max_length=100)


class ArchitectureDataFlow(BaseModel):
    model_config = ConfigDict(extra="forbid")

    identifier: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=200)
    source_component_id: str = Field(min_length=1, max_length=100)
    target_component_id: str = Field(min_length=1, max_length=100)
    data_description: str = Field(min_length=1, max_length=5000)
    related_requirement_ids: list[str] = Field(default_factory=list, max_length=100)


class ArchitectureTraceability(BaseModel):
    model_config = ConfigDict(extra="forbid")

    requirement_id: str = Field(min_length=1, max_length=100)
    requirement_code: str = Field(min_length=1, max_length=100)
    architectural_elements: list[str] = Field(min_length=1, max_length=100)
    rationale: str = Field(min_length=1, max_length=5000)


class ArchitectureOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    architecture_name: str = Field(min_length=1, max_length=200)
    summary: str = Field(min_length=1, max_length=10000)
    architecture_pattern: str = Field(min_length=1, max_length=200)
    pattern_rationale: str = Field(min_length=1, max_length=10000)
    frontend: ArchitectureArea
    backend: ArchitectureArea
    database: ArchitectureArea
    system_actors: list[ArchitectureStatement] = Field(default_factory=list, max_length=100)
    functional_requirements_analysis: list[ArchitectureStatement] = Field(default_factory=list, max_length=100)
    non_functional_requirements_analysis: list[ArchitectureStatement] = Field(default_factory=list, max_length=100)
    integrations: list[ArchitectureStatement] = Field(default_factory=list, max_length=100)
    components: list[ArchitectureComponentDefinition] = Field(min_length=1, max_length=500)
    interfaces: list[ArchitectureInterface] = Field(default_factory=list, max_length=500)
    data_flows: list[ArchitectureDataFlow] = Field(default_factory=list, max_length=500)
    security_design: list[ArchitectureStatement] = Field(default_factory=list, max_length=100)
    scalability_design: list[ArchitectureStatement] = Field(default_factory=list, max_length=100)
    deployment_design: ArchitectureArea
    assumptions: list[ArchitectureStatement] = Field(default_factory=list, max_length=100)
    technical_risks: list[ArchitectureStatement] = Field(default_factory=list, max_length=100)
    unresolved_decisions: list[ArchitectureStatement] = Field(default_factory=list, max_length=100)
    requirement_traceability: list[ArchitectureTraceability] = Field(default_factory=list, max_length=500)


class ArchitectureValidationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["valid", "warning", "invalid"]
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    checks_performed: list[str] = Field(default_factory=list)
    traceability_summary: dict[str, Any] = Field(default_factory=dict)


class ArchitectureGenerationRequest(BaseModel):
    project_id: UUID
    architecture_name: str = Field(default="System Architecture", min_length=1, max_length=200)

    @field_validator("architecture_name", mode="before")
    @classmethod
    def trim_name(cls, value: str) -> str:
        return value.strip() if isinstance(value, str) else value


class ArchitectureGenerationResponse(BaseModel):
    architecture_id: UUID
    project_id: UUID
    architecture_name: str
    architecture_pattern: str
    specification: ArchitectureOutput
    components: list[ArchitectureComponentDefinition]
    validation_results: ArchitectureValidationResult
    requirement_traceability: list[ArchitectureTraceability]
    assumptions: list[ArchitectureStatement]
    technical_risks: list[ArchitectureStatement]
    unresolved_decisions: list[ArchitectureStatement]
    agent_run: "ArchitectureAgentRunResponse"
    status: DesignStatus


class ArchitectureAgentRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    agent_type: str
    status: AgentRunStatus
    model: str | None
    input_data: dict[str, Any]
    output_data: dict[str, Any] | None
    error_message: str | None
    output_summary: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime


ArchitectureGenerationResponse.model_rebuild()
