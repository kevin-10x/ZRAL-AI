from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.entities import DesignStatus, DiagramType


class ArchitectureComponent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    identifier: str | None = Field(default=None, max_length=100)
    name: str = Field(min_length=1, max_length=200)
    component_type: str | None = Field(default=None, max_length=100)
    type: str | None = Field(default=None, max_length=100)
    description: str | None = Field(default=None, max_length=5000)
    responsibility: str = Field(min_length=1, max_length=5000)
    inputs: list[str] = Field(default_factory=list, max_length=100)
    outputs: list[str] = Field(default_factory=list, max_length=100)
    dependencies: list[str] = Field(default_factory=list, max_length=100)
    interfaces: list[str] = Field(default_factory=list, max_length=100)
    associated_requirement_codes: list[str] = Field(default_factory=list, max_length=100)
    related_requirement_ids: list[str] = Field(default_factory=list, max_length=100)

    @field_validator("name", "component_type", "responsibility", mode="before")
    @classmethod
    def trim_required_text(cls, value: str) -> str:
        return value.strip() if isinstance(value, str) else value


class DesignValidationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: str = Field(min_length=1, max_length=50)
    message: str = Field(min_length=1, max_length=5000)
    suggestion: str | None = Field(default=None, max_length=5000)


class ArchitectureCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=10000)
    architecture_type: str = Field(min_length=1, max_length=100)
    specification: dict[str, Any] = Field(default_factory=dict)
    components: list[ArchitectureComponent] = Field(default_factory=list, max_length=500)
    technology_recommendations: list[str] = Field(default_factory=list, max_length=200)
    assumptions: list[str] = Field(default_factory=list, max_length=200)
    technical_risks: list[str] = Field(default_factory=list, max_length=200)

    @field_validator("name", "architecture_type", mode="before")
    @classmethod
    def trim_required_text(cls, value: str) -> str:
        return value.strip() if isinstance(value, str) else value

    @field_validator("description", mode="before")
    @classmethod
    def trim_description(cls, value: str | None) -> str | None:
        return value.strip() if isinstance(value, str) else value


class ArchitectureUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=10000)
    architecture_type: str | None = Field(default=None, min_length=1, max_length=100)
    status: DesignStatus | None = None
    specification: dict[str, Any] | None = None
    components: list[ArchitectureComponent] | None = Field(default=None, max_length=500)
    technology_recommendations: list[str] | None = Field(default=None, max_length=200)
    assumptions: list[str] | None = Field(default=None, max_length=200)
    technical_risks: list[str] | None = Field(default=None, max_length=200)
    validation_results: list[DesignValidationResult] | None = Field(default=None, max_length=200)
    review_comments: str | None = Field(default=None, max_length=10000)

    @field_validator("name", "architecture_type", mode="before")
    @classmethod
    def trim_optional_text(cls, value: str | None) -> str | None:
        return value.strip() if isinstance(value, str) else value


class ArchitectureResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    name: str
    description: str | None
    architecture_type: str
    version: int
    status: DesignStatus
    specification: dict[str, Any]
    components: list[ArchitectureComponent]
    technology_recommendations: list[str]
    assumptions: list[str]
    technical_risks: list[str]
    validation_results: list[DesignValidationResult]
    agent_run_id: UUID | None
    created_by: UUID
    reviewed_by: UUID | None
    review_comments: str | None
    approved_at: datetime | None
    rejected_at: datetime | None
    created_at: datetime
    updated_at: datetime


class DiagramCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    diagram_type: DiagramType
    architecture_id: UUID | None = None
    description: str | None = Field(default=None, max_length=10000)
    specification: dict[str, Any] = Field(default_factory=dict)
    mermaid_source: str | None = Field(default=None, max_length=100000)

    @field_validator("name", mode="before")
    @classmethod
    def trim_name(cls, value: str) -> str:
        return value.strip() if isinstance(value, str) else value


class DiagramUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    diagram_type: DiagramType | None = None
    architecture_id: UUID | None = None
    description: str | None = Field(default=None, max_length=10000)
    status: DesignStatus | None = None
    specification: dict[str, Any] | None = None
    mermaid_source: str | None = Field(default=None, max_length=100000)
    metadata_json: dict[str, Any] | None = None
    validation_results: list[DesignValidationResult] | None = Field(default=None, max_length=200)
    review_comments: str | None = Field(default=None, max_length=10000)

    @field_validator("name", mode="before")
    @classmethod
    def trim_name(cls, value: str | None) -> str | None:
        return value.strip() if isinstance(value, str) else value


class DiagramResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    architecture_id: UUID | None
    name: str
    diagram_type: DiagramType
    description: str | None
    version: int
    status: DesignStatus
    specification: dict[str, Any]
    mermaid_source: str | None
    validation_results: list[dict[str, Any]]
    metadata_json: dict[str, Any] | None
    agent_run_id: UUID | None
    created_by: UUID
    reviewed_by: UUID | None
    review_comments: str | None
    approved_at: datetime | None
    rejected_at: datetime | None
    created_at: datetime
    updated_at: datetime
