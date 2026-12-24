"""Add immutable snapshots for diagram versions."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0005_diagram_versions"
down_revision = "0004_architecture_uml_foundation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    uuid_type = postgresql.UUID(as_uuid=True)
    op.create_table(
        "diagram_versions",
        sa.Column("id", uuid_type, primary_key=True),
        sa.Column("diagram_id", uuid_type, sa.ForeignKey("diagrams.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("snapshot", postgresql.JSONB(), nullable=False),
        sa.Column("created_by", uuid_type, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.UniqueConstraint("diagram_id", "version", name="uq_diagram_version_number"),
    )
    op.create_index("ix_diagram_versions_diagram_id", "diagram_versions", ["diagram_id"])
    op.create_index("ix_diagram_versions_created_by", "diagram_versions", ["created_by"])


def downgrade() -> None:
    op.drop_index("ix_diagram_versions_created_by", table_name="diagram_versions")
    op.drop_index("ix_diagram_versions_diagram_id", table_name="diagram_versions")
    op.drop_table("diagram_versions")
