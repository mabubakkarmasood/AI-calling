"""Cancellation appeals: multi-step settlement workflow columns.

Revision ID: can_ap_stlm_v1
Revises: ulo_full_mod_snap_v1
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "can_ap_stlm_v1"
down_revision = "ulo_full_mod_snap_v1"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "cancellation_appeals",
        sa.Column("settlement_accepted_at", sa.DateTime(), nullable=True),
    )
    op.add_column(
        "cancellation_appeals",
        sa.Column("settlement_remaining_snapshot", JSONB(), nullable=True),
    )
    op.add_column(
        "cancellation_appeals",
        sa.Column("funds_released_at", sa.DateTime(), nullable=True),
    )
    op.add_column(
        "cancellation_appeals",
        sa.Column("access_revoked_at", sa.DateTime(), nullable=True),
    )


def downgrade():
    op.drop_column("cancellation_appeals", "access_revoked_at")
    op.drop_column("cancellation_appeals", "funds_released_at")
    op.drop_column("cancellation_appeals", "settlement_remaining_snapshot")
    op.drop_column("cancellation_appeals", "settlement_accepted_at")
