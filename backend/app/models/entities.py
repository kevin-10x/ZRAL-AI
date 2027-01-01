import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, CheckConstraint, DateTime, Enum, ForeignKey, Index, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class WorkspaceType(str, enum.Enum):
    PERSONAL = "personal"
    TEAM = "team"


class WorkspaceRole(str, enum.Enum):
    OWNER = "owner"
    ADMIN = "admin"
    EDITOR = "editor"
    VIEWER = "viewer"


class ProjectStatus(str, enum.Enum):
    DRAFT = "draft"
    ACTIVE = "active"
    COMPLETED = "completed"
    ARCHIVED = "archived"


class RequirementType(str, enum.Enum):
    FUNCTIONAL = "functional"
    NON_FUNCTIONAL = "non_functional"


class RequirementPriority(str, enum.Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class RequirementStatus(str, enum.Enum):
    DRAFT = "draft"
    AI_GENERATED = "ai_generated"
    VALIDATED = "validated"
    HUMAN_REVIEW = "human_review"
    NEEDS_CLARIFICATION = "needs_clarification"
    NEEDS_REVISION = "needs_revision"
    APPROVED = "approved"
    REJECTED = "rejected"


class RequirementValidationStatus(str, enum.Enum):
    VALID = "valid"
    WARNING = "warning"
    INVALID = "invalid"
    NEEDS_CLARIFICATION = "needs_clarification"


class ApprovalStatus(str, enum.Enum):
    DRAFT = "draft"
    PENDING_REVIEW = "pending_review"
    APPROVED = "approved"
    REJECTED = "rejected"


class DiagramType(str, enum.Enum):
    USE_CASE = "use_case"
    CLASS = "class"
    SEQUENCE = "sequence"
    ACTIVITY = "activity"
    COMPONENT = "component"
    DEPLOYMENT = "deployment"
    # Legacy values retained so existing rows remain representable.
    ARCHITECTURE = "architecture"
    UML = "uml"
    ERD = "erd"
    FLOWCHART = "flowchart"


class DesignStatus(str, enum.Enum):
    DRAFT = "draft"
    UNDER_REVIEW = "under_review"
    APPROVED = "approved"
    REJECTED = "rejected"


class AgentRunStatus(str, enum.Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


def _enum_values(enum_class: type[enum.Enum]) -> list[str]:
    """Persist enum values, which match the lowercase PostgreSQL labels."""
    return [member.value for member in enum_class]


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class User(TimestampMixin, Base):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    email: Mapped[str] = mapped_column(String(320), nullable=False, unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")

    workspace_memberships: Mapped[list["WorkspaceMember"]] = relationship(back_populates="user")
    created_projects: Mapped[list["Project"]] = relationship(back_populates="creator", foreign_keys="Project.created_by")


class Workspace(TimestampMixin, Base):
    __tablename__ = "workspaces"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    workspace_type: Mapped[WorkspaceType] = mapped_column(Enum(WorkspaceType, name="workspace_type", values_callable=_enum_values), nullable=False)

    members: Mapped[list["WorkspaceMember"]] = relationship(back_populates="workspace")
    projects: Mapped[list["Project"]] = relationship(back_populates="workspace")


class WorkspaceMember(Base):
    __tablename__ = "workspace_members"
    __table_args__ = (UniqueConstraint("workspace_id", "user_id", name="uq_workspace_member_workspace_user"),)
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id", ondelete="RESTRICT"), nullable=False, index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    role: Mapped[WorkspaceRole] = mapped_column(Enum(WorkspaceRole, name="workspace_role", values_callable=_enum_values), nullable=False)
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    workspace: Mapped[Workspace] = relationship(back_populates="members")
    user: Mapped[User] = relationship(back_populates="workspace_memberships")


class Project(TimestampMixin, Base):
    __tablename__ = "projects"
    __table_args__ = (Index("ix_projects_workspace_status", "workspace_id", "status"),)
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id", ondelete="RESTRICT"), nullable=False, index=True)
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    project_type: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[ProjectStatus] = mapped_column(Enum(ProjectStatus, name="project_status", values_callable=_enum_values), nullable=False)

    workspace: Mapped[Workspace] = relationship(back_populates="projects")
    creator: Mapped[User] = relationship(back_populates="created_projects", foreign_keys=[created_by])
    versions: Mapped[list["ProjectVersion"]] = relationship(back_populates="project")
    requirements: Mapped[list["Requirement"]] = relationship(back_populates="project")
    specifications: Mapped[list["Specification"]] = relationship(back_populates="project")
    architectures: Mapped[list["Architecture"]] = relationship(back_populates="project")
    diagrams: Mapped[list["Diagram"]] = relationship(back_populates="project")
    screen_designs: Mapped[list["ScreenDesign"]] = relationship(back_populates="project")
    user_flows: Mapped[list["UserFlow"]] = relationship(back_populates="project")
    design_system: Mapped["DesignSystem | None"] = relationship(back_populates="project", uselist=False)
    agent_runs: Mapped[list["AgentRun"]] = relationship(back_populates="project")


class ProjectVersion(Base):
    __tablename__ = "project_versions"
    __table_args__ = (UniqueConstraint("project_id", "version_number", name="uq_project_version_number"),)
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False, index=True)
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    version_summary: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    project: Mapped[Project] = relationship(back_populates="versions")
    creator: Mapped[User] = relationship(foreign_keys=[created_by])


class Requirement(TimestampMixin, Base):
    __tablename__ = "requirements"
    __table_args__ = (UniqueConstraint("project_id", "requirement_code", name="uq_requirement_project_code"),)
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False, index=True)
    requirement_code: Mapped[str] = mapped_column(String(100), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    requirement_type: Mapped[RequirementType] = mapped_column(Enum(RequirementType, name="requirement_type", values_callable=_enum_values), nullable=False)
    priority: Mapped[RequirementPriority] = mapped_column(Enum(RequirementPriority, name="requirement_priority", values_callable=_enum_values), nullable=False)
    status: Mapped[RequirementStatus] = mapped_column(Enum(RequirementStatus, name="requirement_status", values_callable=_enum_values), nullable=False)
    acceptance_criteria: Mapped[list[str] | None] = mapped_column(JSONB)
    rationale: Mapped[str | None] = mapped_column(Text)
    assumptions: Mapped[list[str] | None] = mapped_column(JSONB)
    validation_status: Mapped[RequirementValidationStatus] = mapped_column(
        Enum(RequirementValidationStatus, name="requirement_validation_status", values_callable=_enum_values),
        nullable=False,
        default=RequirementValidationStatus.VALID,
        server_default=RequirementValidationStatus.VALID.value,
    )
    validation_messages: Mapped[list[dict[str, str]] | None] = mapped_column(JSONB)
    agent_run_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("agent_runs.id", ondelete="RESTRICT"), index=True)
    approved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rejected_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    rejected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rejection_reason: Mapped[str | None] = mapped_column(Text)
    project: Mapped[Project] = relationship(back_populates="requirements")
    agent_run: Mapped["AgentRun | None"] = relationship(foreign_keys=[agent_run_id])


class Specification(TimestampMixin, Base):
    __tablename__ = "specifications"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False, index=True)
    specification_type: Mapped[str] = mapped_column(String(100), nullable=False)
    content: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    approval_status: Mapped[ApprovalStatus] = mapped_column(Enum(ApprovalStatus, name="approval_status", values_callable=_enum_values), nullable=False)
    project: Mapped[Project] = relationship(back_populates="specifications")


class Architecture(TimestampMixin, Base):
    __tablename__ = "architectures"
    __table_args__ = (Index("ix_architectures_project_status", "project_id", "status"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    architecture_type: Mapped[str] = mapped_column(String(100), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    status: Mapped[DesignStatus] = mapped_column(
        Enum(DesignStatus, name="design_status", values_callable=_enum_values),
        nullable=False,
        default=DesignStatus.DRAFT,
        server_default=DesignStatus.DRAFT.value,
    )
    specification: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict, server_default="{}")
    components: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False, default=list, server_default="[]")
    technology_recommendations: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list, server_default="[]")
    assumptions: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list, server_default="[]")
    technical_risks: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list, server_default="[]")
    validation_results: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False, default=list, server_default="[]")
    agent_run_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("agent_runs.id", ondelete="RESTRICT"), index=True)
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    review_comments: Mapped[str | None] = mapped_column(Text)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rejected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    project: Mapped[Project] = relationship(back_populates="architectures")
    diagrams: Mapped[list["Diagram"]] = relationship(back_populates="architecture")
    screen_designs: Mapped[list["ScreenDesign"]] = relationship(back_populates="architecture")
    agent_run: Mapped["AgentRun | None"] = relationship(foreign_keys=[agent_run_id])


class Diagram(TimestampMixin, Base):
    __tablename__ = "diagrams"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False, index=True)
    architecture_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("architectures.id", ondelete="RESTRICT"), index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    diagram_type: Mapped[DiagramType] = mapped_column(Enum(DiagramType, name="diagram_type", values_callable=_enum_values), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    status: Mapped[DesignStatus] = mapped_column(
        Enum(DesignStatus, name="design_status", values_callable=_enum_values),
        nullable=False,
        default=DesignStatus.DRAFT,
        server_default=DesignStatus.DRAFT.value,
    )
    specification: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict, server_default="{}")
    mermaid_source: Mapped[str | None] = mapped_column(Text)
    validation_results: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False, default=list, server_default="[]")
    agent_run_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("agent_runs.id", ondelete="RESTRICT"), index=True)
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    review_comments: Mapped[str | None] = mapped_column(Text)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rejected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Kept for compatibility with Phase 1/2 snapshots and existing clients.
    source_code: Mapped[str | None] = mapped_column(Text)
    metadata_json: Mapped[dict[str, Any] | None] = mapped_column("metadata", JSONB)
    project: Mapped[Project] = relationship(back_populates="diagrams")
    architecture: Mapped[Architecture | None] = relationship(back_populates="diagrams")
    agent_run: Mapped["AgentRun | None"] = relationship(foreign_keys=[agent_run_id])
    versions: Mapped[list["DiagramVersion"]] = relationship(back_populates="diagram", order_by="DiagramVersion.version")


class DiagramVersion(Base):
    __tablename__ = "diagram_versions"
    __table_args__ = (UniqueConstraint("diagram_id", "version", name="uq_diagram_version_number"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    diagram_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("diagrams.id", ondelete="CASCADE"), nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    diagram: Mapped[Diagram] = relationship(back_populates="versions")
    creator: Mapped["User"] = relationship(foreign_keys=[created_by])


class ScreenDesign(TimestampMixin, Base):
    __tablename__ = "screen_designs"
    __table_args__ = (Index("ix_screen_designs_project_status", "project_id", "status"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False, index=True)
    architecture_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("architectures.id", ondelete="RESTRICT"), index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    screen_type: Mapped[str] = mapped_column(String(100), nullable=False)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)
    specification: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict, server_default="{}")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    status: Mapped[DesignStatus] = mapped_column(
        Enum(DesignStatus, name="design_status", values_callable=_enum_values),
        nullable=False,
        default=DesignStatus.DRAFT,
        server_default=DesignStatus.DRAFT.value,
    )
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    agent_run_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("agent_runs.id", ondelete="RESTRICT"), index=True)
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    review_comments: Mapped[str | None] = mapped_column(Text)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rejected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    project: Mapped[Project] = relationship(back_populates="screen_designs")
    architecture: Mapped[Architecture | None] = relationship(back_populates="screen_designs")
    creator: Mapped[User] = relationship(foreign_keys=[created_by])
    agent_run: Mapped["AgentRun | None"] = relationship(foreign_keys=[agent_run_id])
    reviewer: Mapped[User | None] = relationship(foreign_keys=[reviewed_by])
    versions: Mapped[list["ScreenDesignVersion"]] = relationship(
        back_populates="screen_design", order_by="ScreenDesignVersion.version"
    )


class ScreenDesignVersion(Base):
    __tablename__ = "screen_design_versions"
    __table_args__ = (UniqueConstraint("screen_design_id", "version", name="uq_screen_design_version_number"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    screen_design_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("screen_designs.id", ondelete="CASCADE"), nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    screen_design: Mapped[ScreenDesign] = relationship(back_populates="versions")
    creator: Mapped[User] = relationship(foreign_keys=[created_by])


class DesignSystem(TimestampMixin, Base):
    __tablename__ = "design_systems"
    __table_args__ = (UniqueConstraint("project_id", name="uq_design_system_project"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    specification: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict, server_default="{}")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    status: Mapped[DesignStatus] = mapped_column(
        Enum(DesignStatus, name="design_status", values_callable=_enum_values),
        nullable=False,
        default=DesignStatus.DRAFT,
        server_default=DesignStatus.DRAFT.value,
    )
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    agent_run_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("agent_runs.id", ondelete="RESTRICT"), index=True)
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    review_comments: Mapped[str | None] = mapped_column(Text)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rejected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    project: Mapped[Project] = relationship(back_populates="design_system")
    creator: Mapped[User] = relationship(foreign_keys=[created_by])
    agent_run: Mapped["AgentRun | None"] = relationship(foreign_keys=[agent_run_id])
    reviewer: Mapped[User | None] = relationship(foreign_keys=[reviewed_by])
    versions: Mapped[list["DesignSystemVersion"]] = relationship(
        back_populates="design_system", order_by="DesignSystemVersion.version"
    )


class DesignSystemVersion(Base):
    __tablename__ = "design_system_versions"
    __table_args__ = (UniqueConstraint("design_system_id", "version", name="uq_design_system_version_number"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    design_system_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("design_systems.id", ondelete="CASCADE"), nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    design_system: Mapped[DesignSystem] = relationship(back_populates="versions")
    creator: Mapped[User] = relationship(foreign_keys=[created_by])


class UserFlow(TimestampMixin, Base):
    __tablename__ = "user_flows"
    __table_args__ = (Index("ix_user_flows_project_status", "project_id", "status"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    specification: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict, server_default="{}")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    status: Mapped[DesignStatus] = mapped_column(
        Enum(DesignStatus, name="design_status", values_callable=_enum_values),
        nullable=False,
        default=DesignStatus.DRAFT,
        server_default=DesignStatus.DRAFT.value,
    )
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    review_comments: Mapped[str | None] = mapped_column(Text)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rejected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    project: Mapped[Project] = relationship(back_populates="user_flows")
    creator: Mapped[User] = relationship(foreign_keys=[created_by])
    reviewer: Mapped[User | None] = relationship(foreign_keys=[reviewed_by])
    versions: Mapped[list["UserFlowVersion"]] = relationship(
        back_populates="user_flow", order_by="UserFlowVersion.version"
    )


class UserFlowVersion(Base):
    __tablename__ = "user_flow_versions"
    __table_args__ = (UniqueConstraint("user_flow_id", "version", name="uq_user_flow_version_number"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_flow_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("user_flows.id", ondelete="CASCADE"), nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    user_flow: Mapped[UserFlow] = relationship(back_populates="versions")
    creator: Mapped[User] = relationship(foreign_keys=[created_by])


class ConsistencyValidationRun(Base):
    __tablename__ = "consistency_validation_runs"
    __table_args__ = (Index("ix_consistency_runs_project_created", "project_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False, index=True)
    architecture_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("architectures.id", ondelete="RESTRICT"), index=True)
    initiated_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    result: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    artifact_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class AgentRun(Base):
    __tablename__ = "agent_runs"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False, index=True)
    agent_type: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[AgentRunStatus] = mapped_column(Enum(AgentRunStatus, name="agent_run_status", values_callable=_enum_values), nullable=False)
    input_data: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    output_data: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    model: Mapped[str | None] = mapped_column(String(100))
    error_message: Mapped[str | None] = mapped_column(Text)
    output_summary: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    project: Mapped[Project] = relationship(back_populates="agent_runs")


class BillingPayment(Base):
    """Sandbox-only payment intent and immutable verification ledger for workspace access."""
    __tablename__ = "billing_payments"
    __table_args__ = (
        UniqueConstraint("workspace_id", "request_id", name="uq_billing_workspace_request"),
        CheckConstraint("amount_minor > 0", name="ck_billing_positive_amount"),
        CheckConstraint("currency = 'KES'", name="ck_billing_currency"),
    )
    reference: Mapped[str] = mapped_column(String(64), primary_key=True)
    request_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id", ondelete="RESTRICT"), nullable=False, index=True)
    payer_email: Mapped[str] = mapped_column(String(320), nullable=False)
    amount_minor: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="KES")
    checkout_url: Mapped[str | None] = mapped_column(String(2048))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    access_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
