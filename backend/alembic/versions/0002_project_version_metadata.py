"""Add project version provenance and summaries.

Revision ID: 0002_project_version_metadata
Revises: 0001_initial_schema
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0002_project_version_metadata"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("projects", "name", existing_type=sa.String(length=200), type_=sa.String(length=150), existing_nullable=False)
    op.add_column("project_versions", sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("project_versions", sa.Column("version_summary", sa.Text(), nullable=True))
    op.create_index("ix_project_versions_created_by", "project_versions", ["created_by"])
    op.create_foreign_key(
        "fk_project_versions_created_by_users",
        "project_versions",
        "users",
        ["created_by"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.execute("UPDATE project_versions SET created_by = projects.created_by FROM projects WHERE project_versions.project_id = projects.id")
    op.alter_column("project_versions", "created_by", nullable=False)


def downgrade() -> None:
    op.drop_constraint("fk_project_versions_created_by_users", "project_versions", type_="foreignkey")
    op.drop_index("ix_project_versions_created_by", table_name="project_versions")
    op.drop_column("project_versions", "version_summary")
    op.drop_column("project_versions", "created_by")
    op.alter_column("projects", "name", existing_type=sa.String(length=150), type_=sa.String(length=200), existing_nullable=False)
