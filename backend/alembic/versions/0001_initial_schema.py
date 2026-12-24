"""Create the initial Zral AI data architecture.

Revision ID: 0001_initial_schema
Revises:
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def enum_type(name: str, values: list[str]) -> postgresql.ENUM:
    return postgresql.ENUM(*values, name=name, create_type=False)


def upgrade() -> None:
    for name, values in (("workspace_type", ["personal", "team"]), ("workspace_role", ["owner", "admin", "editor", "viewer"]), ("project_status", ["draft", "active", "completed", "archived"]), ("requirement_type", ["functional", "non_functional"]), ("requirement_priority", ["low", "medium", "high", "critical"]), ("requirement_status", ["draft", "approved", "rejected"]), ("approval_status", ["draft", "pending_review", "approved", "rejected"]), ("diagram_type", ["architecture", "uml", "erd", "flowchart"]), ("agent_run_status", ["pending", "running", "completed", "failed"])):
        sa.Enum(*values, name=name).create(op.get_bind(), checkfirst=True)

    uuid_type = postgresql.UUID(as_uuid=True)
    now = sa.text("now()")
    op.create_table("users", sa.Column("id", uuid_type, primary_key=True), sa.Column("full_name", sa.String(200), nullable=False), sa.Column("email", sa.String(320), nullable=False), sa.Column("password_hash", sa.String(255), nullable=False), sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=now), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=now))
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_table("workspaces", sa.Column("id", uuid_type, primary_key=True), sa.Column("name", sa.String(200), nullable=False), sa.Column("description", sa.Text()), sa.Column("workspace_type", enum_type("workspace_type", ["personal", "team"]), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=now), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=now))
    op.create_table("workspace_members", sa.Column("id", uuid_type, primary_key=True), sa.Column("workspace_id", uuid_type, sa.ForeignKey("workspaces.id", ondelete="RESTRICT"), nullable=False), sa.Column("user_id", uuid_type, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False), sa.Column("role", enum_type("workspace_role", ["owner", "admin", "editor", "viewer"]), nullable=False), sa.Column("joined_at", sa.DateTime(timezone=True), nullable=False, server_default=now), sa.UniqueConstraint("workspace_id", "user_id", name="uq_workspace_member_workspace_user"))
    op.create_index("ix_workspace_members_workspace_id", "workspace_members", ["workspace_id"])
    op.create_index("ix_workspace_members_user_id", "workspace_members", ["user_id"])
    op.create_table("projects", sa.Column("id", uuid_type, primary_key=True), sa.Column("workspace_id", uuid_type, sa.ForeignKey("workspaces.id", ondelete="RESTRICT"), nullable=False), sa.Column("created_by", uuid_type, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False), sa.Column("name", sa.String(200), nullable=False), sa.Column("description", sa.Text()), sa.Column("project_type", sa.String(100), nullable=False), sa.Column("status", enum_type("project_status", ["draft", "active", "completed", "archived"]), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=now), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=now))
    op.create_index("ix_projects_workspace_id", "projects", ["workspace_id"])
    op.create_index("ix_projects_created_by", "projects", ["created_by"])
    op.create_index("ix_projects_workspace_status", "projects", ["workspace_id", "status"])
    op.create_table("project_versions", sa.Column("id", uuid_type, primary_key=True), sa.Column("project_id", uuid_type, sa.ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False), sa.Column("version_number", sa.Integer(), nullable=False), sa.Column("snapshot", postgresql.JSONB(), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=now), sa.UniqueConstraint("project_id", "version_number", name="uq_project_version_number"))
    op.create_index("ix_project_versions_project_id", "project_versions", ["project_id"])
    op.create_table("requirements", sa.Column("id", uuid_type, primary_key=True), sa.Column("project_id", uuid_type, sa.ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False), sa.Column("requirement_code", sa.String(100), nullable=False), sa.Column("title", sa.String(255), nullable=False), sa.Column("description", sa.Text(), nullable=False), sa.Column("requirement_type", enum_type("requirement_type", ["functional", "non_functional"]), nullable=False), sa.Column("priority", enum_type("requirement_priority", ["low", "medium", "high", "critical"]), nullable=False), sa.Column("status", enum_type("requirement_status", ["draft", "approved", "rejected"]), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=now), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=now), sa.UniqueConstraint("project_id", "requirement_code", name="uq_requirement_project_code"))
    op.create_index("ix_requirements_project_id", "requirements", ["project_id"])
    op.create_table("specifications", sa.Column("id", uuid_type, primary_key=True), sa.Column("project_id", uuid_type, sa.ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False), sa.Column("specification_type", sa.String(100), nullable=False), sa.Column("content", postgresql.JSONB(), nullable=False), sa.Column("version", sa.Integer(), nullable=False), sa.Column("approval_status", enum_type("approval_status", ["draft", "pending_review", "approved", "rejected"]), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=now), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=now))
    op.create_index("ix_specifications_project_id", "specifications", ["project_id"])
    op.create_table("diagrams", sa.Column("id", uuid_type, primary_key=True), sa.Column("project_id", uuid_type, sa.ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False), sa.Column("name", sa.String(200), nullable=False), sa.Column("diagram_type", enum_type("diagram_type", ["architecture", "uml", "erd", "flowchart"]), nullable=False), sa.Column("source_code", sa.Text(), nullable=False), sa.Column("metadata", postgresql.JSONB(), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=now), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=now))
    op.create_index("ix_diagrams_project_id", "diagrams", ["project_id"])
    op.create_table("agent_runs", sa.Column("id", uuid_type, primary_key=True), sa.Column("project_id", uuid_type, sa.ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False), sa.Column("agent_type", sa.String(100), nullable=False), sa.Column("status", enum_type("agent_run_status", ["pending", "running", "completed", "failed"]), nullable=False), sa.Column("input_data", postgresql.JSONB(), nullable=False), sa.Column("output_data", postgresql.JSONB()), sa.Column("error_message", sa.Text()), sa.Column("started_at", sa.DateTime(timezone=True)), sa.Column("completed_at", sa.DateTime(timezone=True)), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=now))
    op.create_index("ix_agent_runs_project_id", "agent_runs", ["project_id"])


def downgrade() -> None:
    for table in ("agent_runs", "diagrams", "specifications", "requirements", "project_versions", "projects", "workspace_members", "workspaces", "users"):
        op.drop_table(table)
    for name in ("agent_run_status", "diagram_type", "approval_status", "requirement_status", "requirement_priority", "requirement_type", "project_status", "workspace_role", "workspace_type"):
        sa.Enum(name=name).drop(op.get_bind(), checkfirst=True)
