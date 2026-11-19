"""Inbound live agent hot transfer config + call transfer metadata.

Revision ID: inbound_hot_transfer_v1
Revises: campaign_catalog_scope_v1
"""
import sqlalchemy as sa
from alembic import op

revision = "inbound_hot_transfer_v1"
down_revision = "campaign_catalog_scope_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "tenants",
        sa.Column("inbound_live_transfer_enabled", sa.Boolean(), nullable=False, server_default="false"),
    )
    op.add_column("tenants", sa.Column("inbound_live_transfer_number", sa.String(length=50), nullable=True))
    op.add_column("tenants", sa.Column("inbound_live_transfer_label", sa.String(length=120), nullable=True))
    op.add_column("calls", sa.Column("transfer_status", sa.String(length=32), nullable=True))
    op.add_column("calls", sa.Column("transferred_to", sa.String(length=50), nullable=True))
    op.add_column("calls", sa.Column("ended_reason", sa.String(length=64), nullable=True))


def downgrade() -> None:
    op.drop_column("calls", "ended_reason")
    op.drop_column("calls", "transferred_to")
    op.drop_column("calls", "transfer_status")
    op.drop_column("tenants", "inbound_live_transfer_label")
    op.drop_column("tenants", "inbound_live_transfer_number")
    op.drop_column("tenants", "inbound_live_transfer_enabled")