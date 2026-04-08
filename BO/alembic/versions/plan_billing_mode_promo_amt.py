"""Plans: billing_period_months; promos: discount_mode + amount off.

Revision ID: plan_billing_mode_v1
Revises: pkg_promo_pct_redemptions
"""
import sqlalchemy as sa
from alembic import op

revision = "plan_billing_mode_v1"
down_revision = "pkg_promo_pct_redemptions"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "plans",
        sa.Column("billing_period_months", sa.Integer(), nullable=False, server_default="1"),
    )
    op.execute(
        "UPDATE plans SET billing_period_months = 1 WHERE billing_period_months IS NULL"
    )
    op.add_column(
        "package_promotions",
        sa.Column("discount_mode", sa.String(length=20), nullable=True),
    )
    op.add_column(
        "package_promotions",
        sa.Column("discount_amount_monthly", sa.Float(), nullable=True),
    )
    op.add_column(
        "package_promotions",
        sa.Column("discount_amount_annually", sa.Float(), nullable=True),
    )


def downgrade():
    op.drop_column("package_promotions", "discount_amount_annually")
    op.drop_column("package_promotions", "discount_amount_monthly")
    op.drop_column("package_promotions", "discount_mode")
    op.drop_column("plans", "billing_period_months")
