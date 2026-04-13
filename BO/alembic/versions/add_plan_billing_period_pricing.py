"""Add plans.billing_period_pricing JSON for per-period (1,3,9,12) pricing.

Revision ID: add_plan_bpp_v1
Revises: plan_billing_mode_v1
"""
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from alembic import op

revision = "add_plan_bpp_v1"
down_revision = "plan_billing_mode_v1"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "plans",
        sa.Column("billing_period_pricing", JSONB(), nullable=True),
    )


def downgrade():
    op.drop_column("plans", "billing_period_pricing")
