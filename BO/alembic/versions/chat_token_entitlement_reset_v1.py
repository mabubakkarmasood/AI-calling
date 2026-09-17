"""Track subscription token consumption per entitlement; pause add-on pool until package tokens used.

Revision ID: chat_token_entitlement_reset_v1
Revises: addon_entitlement_link_v1
"""
import sqlalchemy as sa
from alembic import op

revision = "chat_token_entitlement_reset_v1"
down_revision = "addon_entitlement_link_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "tenant_chat_token_pools",
        sa.Column("subscription_tokens_used", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "tenant_chat_token_pools",
        sa.Column("addon_pool_locked", sa.Boolean(), nullable=False, server_default="false"),
    )


def downgrade() -> None:
    op.drop_column("tenant_chat_token_pools", "addon_pool_locked")
    op.drop_column("tenant_chat_token_pools", "subscription_tokens_used")
