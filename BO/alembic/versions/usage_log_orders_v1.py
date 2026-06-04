"""usage_log_orders: frozen plan + feature rates per invoice for admin Usage log.

Revision ID: usage_log_orders_v1
Revises: cancellation_appeals_v1
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID, JSONB

revision = "usage_log_orders_v1"
down_revision = "cancellation_appeals_v1"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "usage_log_orders",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("tenant_id", UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source", sa.String(length=40), nullable=False, server_default="stripe"),
        sa.Column("stripe_invoice_id", sa.String(length=255), nullable=True),
        sa.Column("stripe_subscription_id", sa.String(length=255), nullable=True),
        sa.Column("order_label", sa.String(length=120), nullable=True),
        sa.Column("occurred_at", sa.DateTime(), nullable=False),
        sa.Column("amount_cents", sa.Integer(), nullable=True),
        sa.Column("currency", sa.String(length=8), nullable=False, server_default="usd"),
        sa.Column("frozen_plan_snapshot", JSONB(), nullable=False),
        sa.Column("feature_rates_snapshot", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_usage_log_orders_tenant_id", "usage_log_orders", ["tenant_id"], unique=False)
    op.create_index("ix_usage_log_orders_occurred_at", "usage_log_orders", ["occurred_at"], unique=False)
    op.create_index("ix_usage_log_orders_stripe_subscription_id", "usage_log_orders", ["stripe_subscription_id"], unique=False)
    op.create_index(
        "uq_usage_log_orders_stripe_invoice_id",
        "usage_log_orders",
        ["stripe_invoice_id"],
        unique=True,
    )


def downgrade():
    op.drop_index("uq_usage_log_orders_stripe_invoice_id", table_name="usage_log_orders")
    op.drop_index("ix_usage_log_orders_stripe_subscription_id", table_name="usage_log_orders")
    op.drop_index("ix_usage_log_orders_occurred_at", table_name="usage_log_orders")
    op.drop_index("ix_usage_log_orders_tenant_id", table_name="usage_log_orders")
    op.drop_table("usage_log_orders")
