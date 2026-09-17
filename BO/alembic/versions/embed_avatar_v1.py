"""Add embed_avatar to chat_projects and tenants.

Revision ID: embed_avatar_v1
Revises: chat_token_entitlement_reset_v1
"""
import sqlalchemy as sa
from alembic import op

revision = "embed_avatar_v1"
down_revision = "chat_token_entitlement_reset_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "chat_projects",
        sa.Column("embed_avatar", sa.String(50), nullable=True, server_default="robot_wave"),
    )
    op.add_column(
        "tenants",
        sa.Column("embed_avatar", sa.String(50), nullable=True, server_default="robot_wave"),
    )


def downgrade() -> None:
    op.drop_column("tenants", "embed_avatar")
    op.drop_column("chat_projects", "embed_avatar")
