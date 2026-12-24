from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.entities import AgentRunStatus, DesignStatus, DiagramType


SUPPORTED_UML_TYPES = frozenset(
    {
        DiagramType.USE_CASE,
        DiagramType.CLASS,
        DiagramType.SEQUENCE,
        DiagramType.ACTIVITY,
        DiagramType.COMPONENT,
        DiagramType.DEPLOYMENT,
    }
)


class UMLActor(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=200)


class UMLNode(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=1, max_length=100)
    label: str = Field(min_length=1, max_length=300)
    node_type: str = Field(min_length=1, max_length=100)


class UMLAttribute(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=200)
    type: str = Field(min_length=1, max_length=200)
    visibility: str | None = Field(default=None, max_length=20)


class UMLMethod(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=200)
    parameters: list[str] = Field(default_factory=list, max_length=30)
    return_type: str | None = Field(default=None, max_length=200)
    visibility: str | None = Field(default=None, max_length=20)


class UMLClass(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=200)
    attributes: list[UMLAttribute] = Field(default_factory=list, max_length=100)
    methods: list[UMLMethod] = Field(default_factory=list, max_length=100)


class UMLRelationship(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=1, max_length=100)
    source_id: str = Field(min_length=1, max_length=100)
    target_id: str = Field(min_length=1, max_length=100)
    relationship_type: str = Field(min_length=1, max_length=100)
    label: str | None = Field(default=None, max_length=300)


class UMLMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=1, max_length=100)
    sequence: int = Field(ge=1)
    source_id: str = Field(min_length=1, max_length=100)
    target_id: str = Field(min_length=1, max_length=100)
    message: str = Field(min_length=1, max_length=1000)


class UMLActivity(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=300)
    kind: Literal["start", "action", "decision", "end"] = "action"
    next_ids: list[str] = Field(default_factory=list, max_length=20)


class UMLDecisionBranch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=1, max_length=100)
    decision_activity_id: str = Field(min_length=1, max_length=100)
    condition: str = Field(min_length=1, max_length=500)
    target_activity_id: str = Field(min_length=1, max_length=100)


class UMLComponent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=200)
    responsibility: str = Field(min_length=1, max_length=2000)
    interface_ids: list[str] = Field(default_factory=list, max_length=50)


class UMLInterface(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=200)
    operations: list[str] = Field(default_factory=list, max_length=100)


class UMLDeploymentNode(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=200)
    node_type: str = Field(min_length=1, max_length=100)


class UMLConnection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=1, max_length=100)
    source_id: str = Field(min_length=1, max_length=100)
    target_id: str = Field(min_length=1, max_length=100)
    protocol: str | None = Field(default=None, max_length=200)
    label: str | None = Field(default=None, max_length=300)


class UMLStatement(BaseModel):
    model_config = ConfigDict(extra="forbid")
    statement: str = Field(min_length=1, max_length=5000)


class UMLDiagramOutput(BaseModel):
    """Renderer-independent diagram data returned by the UML agent."""

    model_config = ConfigDict(extra="forbid")
    diagram_type: DiagramType
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=10000)
    actors: list[UMLActor] = Field(default_factory=list, max_length=100)
    nodes: list[UMLNode] = Field(default_factory=list, max_length=500)
    classes: list[UMLClass] = Field(default_factory=list, max_length=200)
    relationships: list[UMLRelationship] = Field(default_factory=list, max_length=500)
    messages: list[UMLMessage] = Field(default_factory=list, max_length=500)
    activities: list[UMLActivity] = Field(default_factory=list, max_length=500)
    decision_branches: list[UMLDecisionBranch] = Field(default_factory=list, max_length=200)
    components: list[UMLComponent] = Field(default_factory=list, max_length=200)
    interfaces: list[UMLInterface] = Field(default_factory=list, max_length=200)
    deployment_nodes: list[UMLDeploymentNode] = Field(default_factory=list, max_length=200)
    connections: list[UMLConnection] = Field(default_factory=list, max_length=500)
    source_requirement_ids: list[str] = Field(default_factory=list, max_length=500)
    source_architecture_id: str = Field(min_length=1, max_length=100)
    assumptions: list[UMLStatement] = Field(default_factory=list, max_length=100)
    unresolved_questions: list[UMLStatement] = Field(default_factory=list, max_length=100)

    @field_validator("title", "description", "source_architecture_id", mode="before")
    @classmethod
    def trim_text(cls, value: str) -> str:
        return value.strip() if isinstance(value, str) else value

    @field_validator("diagram_type")
    @classmethod
    def require_supported_type(cls, value: DiagramType) -> DiagramType:
        if value not in SUPPORTED_UML_TYPES:
            raise ValueError("diagram_type is not supported by the UML generation engine")
        return value


class UMLValidationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["valid", "warning", "invalid", "needs_clarification"]
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    checks_performed: list[str] = Field(default_factory=list)
    traceability_summary: dict[str, Any] = Field(default_factory=dict)


class UMLDiagramGenerationRequest(BaseModel):
    project_id: UUID
    architecture_id: UUID
    diagram_type: DiagramType
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=10000)

    @field_validator("title", "description", mode="before")
    @classmethod
    def trim_request_text(cls, value: str | None) -> str | None:
        return value.strip() if isinstance(value, str) else value

    @field_validator("diagram_type")
    @classmethod
    def require_supported_type(cls, value: DiagramType) -> DiagramType:
        if value not in SUPPORTED_UML_TYPES:
            raise ValueError("diagram_type is not supported by the UML generation engine")
        return value


class UMLAgentRunResponse(BaseModel):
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


class UMLDiagramGenerationResponse(BaseModel):
    diagram_id: UUID
    project_id: UUID
    architecture_id: UUID
    diagram_type: DiagramType
    title: str
    specification: UMLDiagramOutput
    mermaid_source: str
    validation_results: UMLValidationResult
    version: int
    status: DesignStatus
    agent_run: UMLAgentRunResponse


class UMLDiagramValidationResponse(BaseModel):
    diagram_id: UUID
    validation_results: UMLValidationResult


class UMLDiagramValidationRequest(BaseModel):
    specification: dict[str, Any]


class DiagramVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    diagram_id: UUID
    version: int
    snapshot: dict[str, Any]
    created_by: UUID
    created_at: datetime
