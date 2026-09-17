"""Persist shopping session context on chat conversations (optional column; app may not use it).

Revision ID: chat_shopping_context_v1
Revises: product_color_hex_v1
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "chat_shopping_context_v1"
down_revision = "product_color_hex_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("chat_conversations", sa.Column("shopping_context", JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("chat_conversations", "shopping_context")
