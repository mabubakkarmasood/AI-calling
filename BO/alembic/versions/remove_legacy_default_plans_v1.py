"""Remove legacy seeded plans (free, starter, pro, enterprise).

Revision ID: rm_legacy_plans_v1
Revises: call_twilio_bill_v1
"""
import sqlalchemy as sa
from alembic import op

revision = "rm_legacy_plans_v1"
down_revision = "call_twilio_bill_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        sa.text("DELETE FROM plans WHERE slug IN ('free', 'starter', 'pro', 'enterprise')")
    )


def downgrade() -> None:
    pass
