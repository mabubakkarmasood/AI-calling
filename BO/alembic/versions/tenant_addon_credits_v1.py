"""Tenant addon_credits - one-time module top-ups (never expire).

Revision ID: tenant_addon_credits_v1
Revises: chat_module_catalog_v3
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "tenant_addon_credits_v1"
down_revision = "chat_module_catalog_v3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "tenants",
        sa.Column("addon_credits", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
    )


def downgrade() -> None:
    op.drop_column("tenants", "addon_credits")
