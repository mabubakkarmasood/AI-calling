"""tenant_entitlement_usage: monthly bucket state for period-month rollover.

Revision ID: ent_monthly_buckets_v1
Revises: uso_status_v1
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "ent_monthly_buckets_v1"
down_revision = "uso_status_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "tenant_entitlement_usage",
        sa.Column(
            "monthly_bucket_state",
            JSONB(),
            nullable=False,
            server_default=sa.text("'{\"current_month_index\": 0, \"history\": []}'::jsonb"),
        ),
    )


def downgrade() -> None:
    op.drop_column("tenant_entitlement_usage", "monthly_bucket_state")
