"""Persist provenance for architecture and UML consistency reports.

Revision ID: 0006_consistency_validation_runs
Revises: 0005_diagram_versions
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0006_consistency_validation_runs"
down_revision = "0005_diagram_versions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    uuid_type = postgresql.UUID(as_uuid=True)
    op.create_table(
        "consistency_validation_runs",
        sa.Column("id", uuid_type, primary_key=True),
        sa.Column("project_id", uuid_type, sa.ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("architecture_id", uuid_type, sa.ForeignKey("architectures.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("initiated_by", uuid_type, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("result", postgresql.JSONB(), nullable=False),
        sa.Column("artifact_snapshot", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_consistency_validation_runs_project_id", "consistency_validation_runs", ["project_id"])
    op.create_index("ix_consistency_validation_runs_architecture_id", "consistency_validation_runs", ["architecture_id"])
    op.create_index("ix_consistency_validation_runs_initiated_by", "consistency_validation_runs", ["initiated_by"])
    op.create_index("ix_consistency_runs_project_created", "consistency_validation_runs", ["project_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_consistency_runs_project_created", table_name="consistency_validation_runs")
    op.drop_index("ix_consistency_validation_runs_initiated_by", table_name="consistency_validation_runs")
    op.drop_index("ix_consistency_validation_runs_architecture_id", table_name="consistency_validation_runs")
    op.drop_index("ix_consistency_validation_runs_project_id", table_name="consistency_validation_runs")
    op.drop_table("consistency_validation_runs")
