"""cancellation_appeals: store plan at time of appeal (not live tenant plan after revoke).

Revision ID: can_apl_cancel_plan_v1
Revises: ent_monthly_buckets_v1
"""
import sqlalchemy as sa
from alembic import op

revision = "can_apl_cancel_plan_v1"
down_revision = "ent_monthly_buckets_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "cancellation_appeals",
        sa.Column("cancelled_subscription_plan", sa.String(length=80), nullable=True),
    )
    op.add_column(
        "cancellation_appeals",
        sa.Column("cancelled_plan_name", sa.String(length=255), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("cancellation_appeals", "cancelled_plan_name")
    op.drop_column("cancellation_appeals", "cancelled_subscription_plan")
