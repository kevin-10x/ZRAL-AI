"""Add UI/UX screen designs and project design systems.

Revision ID: 0007_uiux_foundation
Revises: 0006_consistency_validation_runs
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0007_uiux_foundation"
down_revision = "0006_consistency_validation_runs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    uuid_type = postgresql.UUID(as_uuid=True)
    jsonb = postgresql.JSONB()
    design_status = postgresql.ENUM(name="design_status", create_type=False)
    now = sa.text("now()")

    op.create_table(
        "screen_designs",
        sa.Column("id", uuid_type, primary_key=True),
        sa.Column("project_id", uuid_type, sa.ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("architecture_id", uuid_type, sa.ForeignKey("architectures.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("screen_type", sa.String(100), nullable=False),
        sa.Column("platform", sa.String(32), nullable=False),
        sa.Column("specification", jsonb, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("status", design_status, nullable=False, server_default="draft"),
        sa.Column("created_by", uuid_type, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("agent_run_id", uuid_type, sa.ForeignKey("agent_runs.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("reviewed_by", uuid_type, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("review_comments", sa.Text(), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
    )
    op.create_index("ix_screen_designs_project_id", "screen_designs", ["project_id"])
    op.create_index("ix_screen_designs_architecture_id", "screen_designs", ["architecture_id"])
    op.create_index("ix_screen_designs_project_status", "screen_designs", ["project_id", "status"])
    op.create_index("ix_screen_designs_created_by", "screen_designs", ["created_by"])
    op.create_index("ix_screen_designs_agent_run_id", "screen_designs", ["agent_run_id"])
    op.create_index("ix_screen_designs_reviewed_by", "screen_designs", ["reviewed_by"])

    op.create_table(
        "screen_design_versions",
        sa.Column("id", uuid_type, primary_key=True),
        sa.Column("screen_design_id", uuid_type, sa.ForeignKey("screen_designs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("snapshot", jsonb, nullable=False),
        sa.Column("created_by", uuid_type, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
        sa.UniqueConstraint("screen_design_id", "version", name="uq_screen_design_version_number"),
    )
    op.create_index("ix_screen_design_versions_screen_design_id", "screen_design_versions", ["screen_design_id"])
    op.create_index("ix_screen_design_versions_created_by", "screen_design_versions", ["created_by"])

    op.create_table(
        "design_systems",
        sa.Column("id", uuid_type, primary_key=True),
        sa.Column("project_id", uuid_type, sa.ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("specification", jsonb, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("status", design_status, nullable=False, server_default="draft"),
        sa.Column("created_by", uuid_type, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("agent_run_id", uuid_type, sa.ForeignKey("agent_runs.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("reviewed_by", uuid_type, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("review_comments", sa.Text(), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
        sa.UniqueConstraint("project_id", name="uq_design_system_project"),
    )
    op.create_index("ix_design_systems_created_by", "design_systems", ["created_by"])
    op.create_index("ix_design_systems_agent_run_id", "design_systems", ["agent_run_id"])
    op.create_index("ix_design_systems_reviewed_by", "design_systems", ["reviewed_by"])

    op.create_table(
        "design_system_versions",
        sa.Column("id", uuid_type, primary_key=True),
        sa.Column("design_system_id", uuid_type, sa.ForeignKey("design_systems.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("snapshot", jsonb, nullable=False),
        sa.Column("created_by", uuid_type, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
        sa.UniqueConstraint("design_system_id", "version", name="uq_design_system_version_number"),
    )
    op.create_index("ix_design_system_versions_design_system_id", "design_system_versions", ["design_system_id"])
    op.create_index("ix_design_system_versions_created_by", "design_system_versions", ["created_by"])


def downgrade() -> None:
    op.drop_index("ix_design_system_versions_created_by", table_name="design_system_versions")
    op.drop_index("ix_design_system_versions_design_system_id", table_name="design_system_versions")
    op.drop_table("design_system_versions")

    op.drop_index("ix_design_systems_reviewed_by", table_name="design_systems")
    op.drop_index("ix_design_systems_agent_run_id", table_name="design_systems")
    op.drop_index("ix_design_systems_created_by", table_name="design_systems")
    op.drop_table("design_systems")

    op.drop_index("ix_screen_design_versions_created_by", table_name="screen_design_versions")
    op.drop_index("ix_screen_design_versions_screen_design_id", table_name="screen_design_versions")
    op.drop_table("screen_design_versions")

    op.drop_index("ix_screen_designs_reviewed_by", table_name="screen_designs")
    op.drop_index("ix_screen_designs_agent_run_id", table_name="screen_designs")
    op.drop_index("ix_screen_designs_created_by", table_name="screen_designs")
    op.drop_index("ix_screen_designs_project_status", table_name="screen_designs")
    op.drop_index("ix_screen_designs_architecture_id", table_name="screen_designs")
    op.drop_index("ix_screen_designs_project_id", table_name="screen_designs")
    op.drop_table("screen_designs")
