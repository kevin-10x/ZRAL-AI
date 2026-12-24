"""Add requirements AI generation and human review metadata.

Revision ID: 0003_requirements_ai_workflow
Revises: 0002_project_version_metadata
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0003_requirements_ai_workflow"
down_revision = "0002_project_version_metadata"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for value in ("ai_generated", "validated", "human_review", "needs_clarification", "needs_revision"):
        op.execute(f"ALTER TYPE requirement_status ADD VALUE IF NOT EXISTS '{value}'")
    op.execute("CREATE TYPE requirement_validation_status AS ENUM ('valid', 'warning', 'invalid', 'needs_clarification')")

    op.add_column("agent_runs", sa.Column("model", sa.String(length=100), nullable=True))
    op.add_column("agent_runs", sa.Column("output_summary", sa.Text(), nullable=True))

    op.add_column("requirements", sa.Column("acceptance_criteria", postgresql.JSONB(), nullable=True))
    op.add_column("requirements", sa.Column("rationale", sa.Text(), nullable=True))
    op.add_column("requirements", sa.Column("assumptions", postgresql.JSONB(), nullable=True))
    op.add_column("requirements", sa.Column("validation_status", postgresql.ENUM(name="requirement_validation_status", create_type=False), nullable=True))
    op.add_column("requirements", sa.Column("validation_messages", postgresql.JSONB(), nullable=True))
    op.add_column("requirements", sa.Column("agent_run_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("requirements", sa.Column("approved_by", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("requirements", sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("requirements", sa.Column("rejected_by", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("requirements", sa.Column("rejected_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("requirements", sa.Column("rejection_reason", sa.Text(), nullable=True))
    op.execute("UPDATE requirements SET validation_status = 'valid' WHERE validation_status IS NULL")
    op.alter_column("requirements", "validation_status", nullable=False, server_default="valid")
    op.create_index("ix_requirements_agent_run_id", "requirements", ["agent_run_id"])
    op.create_index("ix_requirements_approved_by", "requirements", ["approved_by"])
    op.create_index("ix_requirements_rejected_by", "requirements", ["rejected_by"])
    op.create_foreign_key("fk_requirements_agent_run_id_agent_runs", "requirements", "agent_runs", ["agent_run_id"], ["id"], ondelete="RESTRICT")
    op.create_foreign_key("fk_requirements_approved_by_users", "requirements", "users", ["approved_by"], ["id"], ondelete="RESTRICT")
    op.create_foreign_key("fk_requirements_rejected_by_users", "requirements", "users", ["rejected_by"], ["id"], ondelete="RESTRICT")


def downgrade() -> None:
    op.drop_constraint("fk_requirements_rejected_by_users", "requirements", type_="foreignkey")
    op.drop_constraint("fk_requirements_approved_by_users", "requirements", type_="foreignkey")
    op.drop_constraint("fk_requirements_agent_run_id_agent_runs", "requirements", type_="foreignkey")
    op.drop_index("ix_requirements_approved_by", table_name="requirements")
    op.drop_index("ix_requirements_rejected_by", table_name="requirements")
    op.drop_index("ix_requirements_agent_run_id", table_name="requirements")
    for column in ("rejection_reason", "rejected_at", "rejected_by", "approved_at", "approved_by", "agent_run_id", "validation_messages", "validation_status", "assumptions", "rationale", "acceptance_criteria"):
        op.drop_column("requirements", column)
    op.execute("DROP TYPE requirement_validation_status")
    op.drop_column("agent_runs", "output_summary")
    op.drop_column("agent_runs", "model")
