"""Package promotions: percent off list price + redemption limits.

Revision ID: pkg_promo_pct_redemptions
Revises: pkg_promo_prices
"""
import sqlalchemy as sa
from alembic import op

revision = "pkg_promo_pct_redemptions"
down_revision = "pkg_promo_prices"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "package_promotions",
        sa.Column("discount_percent_monthly", sa.Float(), nullable=True),
    )
    op.add_column(
        "package_promotions",
        sa.Column("discount_percent_annually", sa.Float(), nullable=True),
    )
    op.add_column(
        "package_promotions",
        sa.Column("max_redemptions", sa.Integer(), nullable=True),
    )
    op.add_column(
        "package_promotions",
        sa.Column("redemptions_used", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade():
    op.drop_column("package_promotions", "redemptions_used")
    op.drop_column("package_promotions", "max_redemptions")
    op.drop_column("package_promotions", "discount_percent_annually")
    op.drop_column("package_promotions", "discount_percent_monthly")
