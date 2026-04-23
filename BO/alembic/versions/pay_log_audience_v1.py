"""tenant_payment_activity_logs: human-readable title + story for admin timeline.

Revision ID: pay_log_audience_v1
Revises: tenant_payment_activity_logs_v1
"""
import sqlalchemy as sa
from alembic import op

revision = "pay_log_audience_v1"
down_revision = "tenant_payment_activity_logs_v1"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "tenant_payment_activity_logs",
        sa.Column("audience_title", sa.String(length=220), nullable=True),
    )
    op.add_column(
        "tenant_payment_activity_logs",
        sa.Column("audience_description", sa.Text(), nullable=True),
    )


def downgrade():
    op.drop_column("tenant_payment_activity_logs", "audience_description")
    op.drop_column("tenant_payment_activity_logs", "audience_title")
