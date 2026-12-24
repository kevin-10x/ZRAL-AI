"""Add user journeys and interactive flows.

Revision ID: 0008_user_flows
Revises: 0007_uiux_foundation
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0008_user_flows"
down_revision = "0007_uiux_foundation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    uuid_type = postgresql.UUID(as_uuid=True)
    jsonb = postgresql.JSONB()
    design_status = postgresql.ENUM(name="design_status", create_type=False)
    now = sa.text("now()")

    op.create_table(
        "user_flows",
        sa.Column("id", uuid_type, primary_key=True),
        sa.Column("project_id", uuid_type, sa.ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("specification", jsonb, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("status", design_status, nullable=False, server_default="draft"),
        sa.Column("created_by", uuid_type, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("reviewed_by", uuid_type, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("review_comments", sa.Text(), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
    )
    op.create_index("ix_user_flows_project_id", "user_flows", ["project_id"])
    op.create_index("ix_user_flows_project_status", "user_flows", ["project_id", "status"])
    op.create_index("ix_user_flows_created_by", "user_flows", ["created_by"])
    op.create_index("ix_user_flows_reviewed_by", "user_flows", ["reviewed_by"])

    op.create_table(
        "user_flow_versions",
        sa.Column("id", uuid_type, primary_key=True),
        sa.Column("user_flow_id", uuid_type, sa.ForeignKey("user_flows.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("snapshot", jsonb, nullable=False),
        sa.Column("created_by", uuid_type, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
        sa.UniqueConstraint("user_flow_id", "version", name="uq_user_flow_version_number"),
    )
    op.create_index("ix_user_flow_versions_user_flow_id", "user_flow_versions", ["user_flow_id"])
    op.create_index("ix_user_flow_versions_created_by", "user_flow_versions", ["created_by"])


def downgrade() -> None:
    op.drop_index("ix_user_flow_versions_created_by", table_name="user_flow_versions")
    op.drop_index("ix_user_flow_versions_user_flow_id", table_name="user_flow_versions")
    op.drop_table("user_flow_versions")

    op.drop_index("ix_user_flows_reviewed_by", table_name="user_flows")
    op.drop_index("ix_user_flows_created_by", table_name="user_flows")
    op.drop_index("ix_user_flows_project_status", table_name="user_flows")
    op.drop_index("ix_user_flows_project_id", table_name="user_flows")
    op.drop_table("user_flows")
