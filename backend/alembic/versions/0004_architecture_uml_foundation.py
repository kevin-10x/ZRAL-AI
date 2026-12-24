"""Add architecture and editable UML design foundations.

Revision ID: 0004_architecture_uml_foundation
Revises: 0003_requirements_ai_workflow
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0004_architecture_uml_foundation"
down_revision = "0003_requirements_ai_workflow"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    op.execute("CREATE TYPE design_status AS ENUM ('draft', 'under_review', 'approved', 'rejected')")
    for value in ("use_case", "class", "sequence", "activity", "component", "deployment"):
        op.execute(f"ALTER TYPE diagram_type ADD VALUE IF NOT EXISTS '{value}'")

    uuid_type = postgresql.UUID(as_uuid=True)
    jsonb = postgresql.JSONB()
    now = sa.text("now()")

    op.create_table(
        "architectures",
        sa.Column("id", uuid_type, primary_key=True),
        sa.Column("project_id", uuid_type, sa.ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("architecture_type", sa.String(100), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("status", postgresql.ENUM(name="design_status", create_type=False), nullable=False, server_default="draft"),
        sa.Column("specification", jsonb, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("components", jsonb, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("technology_recommendations", jsonb, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("assumptions", jsonb, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("technical_risks", jsonb, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("validation_results", jsonb, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("agent_run_id", uuid_type, nullable=True),
        sa.Column("created_by", uuid_type, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("reviewed_by", uuid_type, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("review_comments", sa.Text(), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=now),
    )
    op.create_index("ix_architectures_project_id", "architectures", ["project_id"])
    op.create_index("ix_architectures_project_status", "architectures", ["project_id", "status"])
    op.create_index("ix_architectures_created_by", "architectures", ["created_by"])
    op.create_index("ix_architectures_reviewed_by", "architectures", ["reviewed_by"])
    op.create_index("ix_architectures_agent_run_id", "architectures", ["agent_run_id"])
    op.create_foreign_key("fk_architectures_agent_run_id_agent_runs", "architectures", "agent_runs", ["agent_run_id"], ["id"], ondelete="RESTRICT")

    # Existing diagrams predate provenance and structured specifications. Backfill
    # creator data before making it mandatory, while retaining legacy source data.
    op.add_column("diagrams", sa.Column("architecture_id", uuid_type, nullable=True))
    op.add_column("diagrams", sa.Column("description", sa.Text(), nullable=True))
    op.add_column("diagrams", sa.Column("version", sa.Integer(), nullable=True))
    op.add_column("diagrams", sa.Column("status", postgresql.ENUM(name="design_status", create_type=False), nullable=True))
    op.add_column("diagrams", sa.Column("specification", jsonb, nullable=True))
    op.add_column("diagrams", sa.Column("mermaid_source", sa.Text(), nullable=True))
    op.add_column("diagrams", sa.Column("validation_results", jsonb, nullable=True))
    op.add_column("diagrams", sa.Column("agent_run_id", uuid_type, nullable=True))
    op.add_column("diagrams", sa.Column("created_by", uuid_type, nullable=True))
    op.add_column("diagrams", sa.Column("reviewed_by", uuid_type, nullable=True))
    op.add_column("diagrams", sa.Column("review_comments", sa.Text(), nullable=True))
    op.add_column("diagrams", sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("diagrams", sa.Column("rejected_at", sa.DateTime(timezone=True), nullable=True))
    op.execute("UPDATE diagrams SET version = 1 WHERE version IS NULL")
    op.execute("UPDATE diagrams SET status = 'draft' WHERE status IS NULL")
    op.execute("UPDATE diagrams SET specification = COALESCE(metadata, '{}'::jsonb) WHERE specification IS NULL")
    op.execute("UPDATE diagrams SET validation_results = '[]'::jsonb WHERE validation_results IS NULL")
    op.execute("UPDATE diagrams SET created_by = projects.created_by FROM projects WHERE diagrams.project_id = projects.id AND diagrams.created_by IS NULL")
    op.alter_column("diagrams", "version", nullable=False, server_default="1")
    op.alter_column("diagrams", "status", nullable=False, server_default="draft")
    op.alter_column("diagrams", "specification", nullable=False, server_default=sa.text("'{}'::jsonb"))
    op.alter_column("diagrams", "validation_results", nullable=False, server_default=sa.text("'[]'::jsonb"))
    op.alter_column("diagrams", "created_by", nullable=False)
    op.create_foreign_key("fk_diagrams_architecture_id_architectures", "diagrams", "architectures", ["architecture_id"], ["id"], ondelete="RESTRICT")
    op.create_foreign_key("fk_diagrams_agent_run_id_agent_runs", "diagrams", "agent_runs", ["agent_run_id"], ["id"], ondelete="RESTRICT")
    op.create_foreign_key("fk_diagrams_created_by_users", "diagrams", "users", ["created_by"], ["id"], ondelete="RESTRICT")
    op.create_foreign_key("fk_diagrams_reviewed_by_users", "diagrams", "users", ["reviewed_by"], ["id"], ondelete="RESTRICT")
    op.create_index("ix_diagrams_architecture_id", "diagrams", ["architecture_id"])
    op.create_index("ix_diagrams_agent_run_id", "diagrams", ["agent_run_id"])
    op.create_index("ix_diagrams_created_by", "diagrams", ["created_by"])
    op.create_index("ix_diagrams_reviewed_by", "diagrams", ["reviewed_by"])


def downgrade() -> None:
    op.drop_index("ix_diagrams_reviewed_by", table_name="diagrams")
    op.drop_index("ix_diagrams_created_by", table_name="diagrams")
    op.drop_index("ix_diagrams_architecture_id", table_name="diagrams")
    op.drop_index("ix_diagrams_agent_run_id", table_name="diagrams")
    op.drop_constraint("fk_diagrams_reviewed_by_users", "diagrams", type_="foreignkey")
    op.drop_constraint("fk_diagrams_created_by_users", "diagrams", type_="foreignkey")
    op.drop_constraint("fk_diagrams_architecture_id_architectures", "diagrams", type_="foreignkey")
    op.drop_constraint("fk_diagrams_agent_run_id_agent_runs", "diagrams", type_="foreignkey")
    for column in ("rejected_at", "approved_at", "review_comments", "reviewed_by", "created_by", "agent_run_id", "validation_results", "mermaid_source", "specification", "status", "version", "description", "architecture_id"):
        op.drop_column("diagrams", column)
    op.drop_index("ix_architectures_reviewed_by", table_name="architectures")
    op.drop_index("ix_architectures_created_by", table_name="architectures")
    op.drop_index("ix_architectures_project_status", table_name="architectures")
    op.drop_index("ix_architectures_project_id", table_name="architectures")
    op.drop_constraint("fk_architectures_agent_run_id_agent_runs", "architectures", type_="foreignkey")
    op.drop_index("ix_architectures_agent_run_id", table_name="architectures")
    op.drop_table("architectures")
    op.execute("DROP TYPE design_status")
