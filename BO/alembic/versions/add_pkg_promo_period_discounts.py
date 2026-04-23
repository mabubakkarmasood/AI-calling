"""Package promotions: per billing length (1/3/9/12 mo) discount rules JSON.

Revision ID: pkg_promo_period_disc_v1
Revises: add_plan_bpp_v1
"""
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from alembic import op

revision = "pkg_promo_period_disc_v1"
down_revision = "add_plan_bpp_v1"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "package_promotions",
        sa.Column("period_discounts", JSONB(), nullable=True),
    )


def downgrade():
    op.drop_column("package_promotions", "period_discounts")
