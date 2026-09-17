"""addon_orders: one row per paid add-on checkout (admin Orders + tenant history).

Revision ID: addon_orders_v1
Revises: tenant_addon_credits_v1
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "addon_orders_v1"
down_revision = "tenant_addon_credits_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "addon_orders",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("tenant_id", UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("stripe_session_id", sa.String(length=255), nullable=False),
        sa.Column("addon_slug", sa.String(length=100), nullable=False),
        sa.Column("addon_name", sa.String(length=200), nullable=False),
        sa.Column("feature_key", sa.String(length=80), nullable=False),
        sa.Column("unit", sa.String(length=40), nullable=False, server_default="units"),
        sa.Column("pack_quantity", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("credit_amount", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("amount_cents", sa.Integer(), nullable=True),
        sa.Column("currency", sa.String(length=8), nullable=False, server_default="usd"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="paid"),
        sa.Column("occurred_at", sa.DateTime(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("stripe_session_id", name="uq_addon_orders_stripe_session"),
    )
    op.create_index("ix_addon_orders_tenant_id", "addon_orders", ["tenant_id"])
    op.create_index("ix_addon_orders_occurred_at", "addon_orders", ["occurred_at"])

    # Backfill from prior successful add-on credits (no stripe session duplicate).
    op.execute(
        """
        INSERT INTO addon_orders (
            id, tenant_id, stripe_session_id, addon_slug, addon_name, feature_key,
            unit, pack_quantity, credit_amount, amount_cents, currency, status,
            occurred_at, created_at
        )
        SELECT
            gen_random_uuid(),
            p.tenant_id,
            p.stripe_session_id,
            p.addon_slug,
            COALESCE(a.name, p.addon_slug),
            COALESCE(a.feature_key, 'embed_chat_widget'),
            COALESCE(NULLIF(TRIM(a.unit), ''), 'units'),
            COALESCE(a.quantity, p.token_amount),
            p.token_amount,
            p.amount_cents,
            'usd',
            'paid',
            COALESCE(p.created_at, NOW() AT TIME ZONE 'utc'),
            COALESCE(p.created_at, NOW() AT TIME ZONE 'utc')
        FROM chat_token_addon_purchases p
        LEFT JOIN addons a ON a.slug = p.addon_slug
        ON CONFLICT (stripe_session_id) DO NOTHING
        """
    )


def downgrade() -> None:
    op.drop_index("ix_addon_orders_occurred_at", table_name="addon_orders")
    op.drop_index("ix_addon_orders_tenant_id", table_name="addon_orders")
    op.drop_table("addon_orders")
