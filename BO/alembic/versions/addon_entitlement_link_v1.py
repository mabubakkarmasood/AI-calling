"""Link add-on orders to subscription entitlements + per-entitlement add-on usage counters.

Revision ID: addon_entitlement_link_v1
Revises: addon_orders_v1
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "addon_entitlement_link_v1"
down_revision = "addon_orders_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "addon_orders",
        sa.Column("entitlement_id", UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "addon_orders",
        sa.Column("stripe_subscription_id", sa.String(length=255), nullable=True),
    )
    op.create_index("ix_addon_orders_entitlement_id", "addon_orders", ["entitlement_id"])

    op.add_column(
        "tenant_entitlement_usage",
        sa.Column(
            "addon_usage_counts",
            JSONB,
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )

    op.execute(
        """
        UPDATE addon_orders ao
        SET entitlement_id = t.subscription_entitlement_id,
            stripe_subscription_id = t.stripe_subscription_id
        FROM tenants t
        WHERE ao.tenant_id = t.id
          AND ao.entitlement_id IS NULL
          AND t.subscription_entitlement_id IS NOT NULL
        """
    )


def downgrade() -> None:
    op.drop_column("tenant_entitlement_usage", "addon_usage_counts")
    op.drop_index("ix_addon_orders_entitlement_id", table_name="addon_orders")
    op.drop_column("addon_orders", "stripe_subscription_id")
    op.drop_column("addon_orders", "entitlement_id")
