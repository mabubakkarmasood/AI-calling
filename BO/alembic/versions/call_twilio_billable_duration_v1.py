"""calls: Twilio raw + billable duration for per_minute outbound billing.

Revision ID: call_twilio_bill_v1
Revises: can_apl_cancel_plan_v1
"""
import sqlalchemy as sa
from alembic import op

revision = "call_twilio_bill_v1"
down_revision = "can_apl_cancel_plan_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("calls", sa.Column("twilio_duration_sec", sa.Integer(), nullable=True))
    op.add_column("calls", sa.Column("twilio_billable_duration_sec", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("calls", "twilio_billable_duration_sec")
    op.drop_column("calls", "twilio_duration_sec")
