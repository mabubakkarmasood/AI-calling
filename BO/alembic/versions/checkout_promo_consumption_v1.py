"""checkout_promo_consumption: idempotent promo/coupon redemption per Stripe checkout session.

Revision ID: checkout_promo_consumption_v1
Revises: tenant_order_status_history_v1
"""
import sqlalchemy as sa
from alembic import op

revision = "checkout_promo_consumption_v1"
down_revision = "tenant_order_status_history_v1"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "checkout_promo_consumption",
        sa.Column("checkout_session_id", sa.String(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("checkout_session_id"),
    )


def downgrade():
    op.drop_table("checkout_promo_consumption")
