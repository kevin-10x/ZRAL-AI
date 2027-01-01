"""Add sandbox-only Zral AI billing ledger (no entitlement gating).

Revision ID: 0009_paystack_test_billing
Revises: 0008_user_flows
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0009_paystack_test_billing"
down_revision = "0008_user_flows"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "billing_payments",
        sa.Column("reference", sa.String(64), primary_key=True),
        sa.Column("request_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("workspaces.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("payer_email", sa.String(320), nullable=False),
        sa.Column("amount_minor", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("checkout_url", sa.String(2048)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("paid_at", sa.DateTime(timezone=True)),
        sa.Column("access_until", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("workspace_id", "request_id", name="uq_billing_workspace_request"),
        sa.CheckConstraint("amount_minor > 0", name="ck_billing_positive_amount"),
        sa.CheckConstraint("currency = 'KES'", name="ck_billing_currency"),
    )
    op.create_index("ix_billing_payments_workspace_id", "billing_payments", ["workspace_id"])


def downgrade() -> None:
    op.drop_index("ix_billing_payments_workspace_id", table_name="billing_payments")
    op.drop_table("billing_payments")
