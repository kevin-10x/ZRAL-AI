from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.entities import DesignStatus


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


SafeIdentifier = Annotated[str, Field(min_length=1, max_length=100, pattern=r"^[A-Za-z][A-Za-z0-9_.-]*$")]
FlowNodeType = Literal["start", "screen", "decision", "action", "external", "end"]


class FlowPosition(StrictModel):
    x: float = Field(ge=-10000, le=20000)
    y: float = Field(ge=-10000, le=20000)


class FlowNode(StrictModel):
    id: SafeIdentifier
    type: FlowNodeType
    label: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    screen_id: UUID | None = None
    position: FlowPosition = Field(default_factory=lambda: FlowPosition(x=80, y=120))
    allowed_roles: list[str] = Field(default_factory=list, max_length=50)
    entry_condition: str | None = Field(default=None, max_length=500)
    outcome: str | None = Field(default=None, max_length=500)
    external_system: str | None = Field(default=None, max_length=200)


class FlowEdge(StrictModel):
    id: SafeIdentifier
    source_node_id: SafeIdentifier
    target_node_id: SafeIdentifier
    label: str = Field(default="", max_length=200)
    trigger: str | None = Field(default=None, max_length=300)
    condition: str | None = Field(default=None, max_length=500)
    is_default: bool = False
    allowed_roles: list[str] = Field(default_factory=list, max_length=50)


class UserFlowSpecification(StrictModel):
    persona: str | None = Field(default=None, max_length=150)
    goal: str | None = Field(default=None, max_length=1000)
    entry_notes: str | None = Field(default=None, max_length=1000)
    nodes: list[FlowNode] = Field(default_factory=list, max_length=200)
    edges: list[FlowEdge] = Field(default_factory=list, max_length=500)
    source_requirement_ids: list[UUID] = Field(default_factory=list, max_length=500)
    assumptions: list[str] = Field(default_factory=list, max_length=200)

    @model_validator(mode="after")
    def validate_graph_integrity(self) -> "UserFlowSpecification":
        if len(self.source_requirement_ids) != len(set(self.source_requirement_ids)):
            raise ValueError("source_requirement_ids must be unique")
        node_ids = [node.id for node in self.nodes]
        if len(node_ids) != len(set(node_ids)):
            raise ValueError("flow node IDs must be unique")
        edge_ids = [edge.id for edge in self.edges]
        if len(edge_ids) != len(set(edge_ids)):
            raise ValueError("flow edge IDs must be unique")
        known_nodes = set(node_ids)
        for edge in self.edges:
            if edge.source_node_id not in known_nodes:
                raise ValueError(f"edge '{edge.id}' references unknown source node '{edge.source_node_id}'")
            if edge.target_node_id not in known_nodes:
                raise ValueError(f"edge '{edge.id}' references unknown target node '{edge.target_node_id}'")
        return self


class UserFlowCreate(StrictModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    specification: UserFlowSpecification = Field(default_factory=UserFlowSpecification)

    @field_validator("name", "description")
    @classmethod
    def trim_text(cls, value: str | None) -> str | None:
        return value.strip() if isinstance(value, str) else value

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        if not value:
            raise ValueError("name cannot be blank")
        return value


class UserFlowUpdate(StrictModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    specification: UserFlowSpecification | None = None

    @field_validator("name", "description")
    @classmethod
    def trim_text(cls, value: str | None) -> str | None:
        return value.strip() if isinstance(value, str) else value

    @model_validator(mode="after")
    def require_changes(self) -> "UserFlowUpdate":
        if not self.model_fields_set:
            raise ValueError("at least one field must be provided")
        if "name" in self.model_fields_set and not self.name:
            raise ValueError("name cannot be null or blank")
        if "specification" in self.model_fields_set and self.specification is None:
            raise ValueError("specification cannot be null")
        return self


class UserFlowValidateRequest(StrictModel):
    specification: UserFlowSpecification | None = None


class FlowValidationFinding(StrictModel):
    rule_id: SafeIdentifier
    severity: Literal["error", "warning", "info"]
    message: str = Field(min_length=1, max_length=2000)
    node_id: SafeIdentifier | None = None
    edge_id: SafeIdentifier | None = None


class FlowValidationSummary(StrictModel):
    node_count: int
    edge_count: int
    start_count: int
    end_count: int
    unreachable_node_ids: list[str] = Field(default_factory=list)
    dead_end_node_ids: list[str] = Field(default_factory=list)
    cycle_detected: bool = False


class FlowValidationResult(StrictModel):
    status: Literal["valid", "warning", "invalid"]
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    checks_performed: list[str] = Field(default_factory=list)
    findings: list[FlowValidationFinding] = Field(default_factory=list)
    summary: FlowValidationSummary


class UserFlowResponse(StrictModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: UUID
    project_id: UUID
    name: str
    description: str | None
    specification: UserFlowSpecification
    version: int
    status: DesignStatus
    created_by: UUID
    reviewed_by: UUID | None
    review_comments: str | None
    approved_at: datetime | None
    rejected_at: datetime | None
    created_at: datetime
    updated_at: datetime


class UserFlowVersionResponse(StrictModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: UUID
    user_flow_id: UUID
    version: int
    snapshot: dict[str, Any]
    created_by: UUID
    created_at: datetime
