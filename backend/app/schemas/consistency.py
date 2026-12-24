from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


ValidationCategory = Literal[
    "requirements_to_architecture",
    "architecture_to_uml",
    "requirements_to_uml",
    "component_dependencies",
    "interfaces_data_flows",
    "security_non_functional",
]
ValidationSeverity = Literal["critical", "error", "warning", "info"]
ValidationStatus = Literal["passed", "failed", "warning", "needs_clarification"]


class ConsistencyFinding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rule_id: str = Field(min_length=1, max_length=100)
    rule_name: str = Field(min_length=1, max_length=200)
    category: ValidationCategory
    severity: ValidationSeverity
    status: ValidationStatus
    message: str = Field(min_length=1, max_length=5000)
    affected_artifact_ids: list[str] = Field(default_factory=list, max_length=100)
    source_requirement_ids: list[str] = Field(default_factory=list, max_length=100)
    suggested_resolution: str | None = Field(default=None, max_length=5000)
    evidence: str | None = Field(default=None, max_length=10000)


class ConsistencyCategoryResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: ValidationCategory
    status: ValidationStatus
    findings: list[ConsistencyFinding] = Field(default_factory=list)


class RequirementCoverageItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    requirement_id: str
    requirement_code: str
    status: Literal["fully_covered", "partially_covered", "uncovered"]
    linked_component_ids: list[str] = Field(default_factory=list)
    explanation: str


class RequirementCoverageReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total_approved_requirements: int = Field(ge=0)
    fully_covered_requirements: int = Field(ge=0)
    partially_covered_requirements: int = Field(ge=0)
    uncovered_requirements: int = Field(ge=0)
    invalid_traceability_links: int = Field(ge=0)
    coverage_percentage: float | None = Field(default=None, ge=0, le=100)
    items: list[RequirementCoverageItem] = Field(default_factory=list)


class ArtifactVersion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    artifact_type: Literal["requirement", "architecture", "diagram"]
    artifact_id: str
    version: int | None = None
    status: str
    updated_at: datetime


class ConsistencyValidationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    architecture_id: UUID | None = None


class ConsistencyValidationReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    project_id: UUID
    architecture_id: UUID | None
    initiated_by: UUID
    status: ValidationStatus
    validated_at: datetime
    is_stale: bool
    artifact_versions: list[ArtifactVersion] = Field(default_factory=list)
    categories: list[ConsistencyCategoryResult] = Field(default_factory=list)
    findings: list[ConsistencyFinding] = Field(default_factory=list)
    coverage: RequirementCoverageReport
    summary: str


class ConsistencyValidationRunRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    project_id: UUID
    architecture_id: UUID | None
    initiated_by: UUID
    status: ValidationStatus
    validated_at: datetime
    is_stale: bool
    finding_count: int = Field(ge=0)
    summary: str


class ConsistencyImpactRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    requirement_id: UUID | None = None
    architecture_id: UUID | None = None
    component_id: str | None = Field(default=None, min_length=1, max_length=100)

    @model_validator(mode="after")
    def require_change_target(self) -> "ConsistencyImpactRequest":
        if self.requirement_id is None and self.component_id is None:
            raise ValueError("Provide a requirement_id or component_id")
        return self


class ChangeImpactItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    artifact_type: Literal["requirement", "component", "interface", "data_flow", "diagram"]
    artifact_id: str
    name: str
    relationship: str
    evidence: str


class ConsistencyImpactReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: UUID
    requirement_id: UUID | None = None
    architecture_id: UUID | None = None
    component_id: str | None = None
    confirmed_impacts: list[ChangeImpactItem] = Field(default_factory=list)
    potential_impacts: list[ChangeImpactItem] = Field(default_factory=list)
    limitation: str = "Only explicit traceability and stored one-hop relationships are analyzed; indirect effects may not be detected."


class ConsistencyValidationRunResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    project_id: UUID
    architecture_id: UUID | None
    initiated_by: UUID
    status: ValidationStatus
    validated_at: datetime
    artifact_versions: list[ArtifactVersion] = Field(default_factory=list)
    categories: list[ConsistencyCategoryResult] = Field(default_factory=list)
    findings: list[ConsistencyFinding] = Field(default_factory=list)
    coverage: RequirementCoverageReport
    summary: str
    is_stale: bool = False
