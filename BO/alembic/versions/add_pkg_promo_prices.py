"""Add promotional pricing columns to package_promotions.

Revision ID: pkg_promo_prices
Revises: pkg_promos_v1
"""
import sqlalchemy as sa
from alembic import op

revision = "pkg_promo_prices"
down_revision = "pkg_promos_v1"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("package_promotions", sa.Column("promo_price_monthly", sa.Float(), nullable=True))
    op.add_column("package_promotions", sa.Column("promo_price_annually", sa.Float(), nullable=True))


def downgrade():
    op.drop_column("package_promotions", "promo_price_annually")
    op.drop_column("package_promotions", "promo_price_monthly")
