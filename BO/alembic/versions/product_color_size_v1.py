"""Add product color and size (variant = color + size).

Revision ID: product_color_size_v1
Revises: whatsapp_welcome_template_v1
"""
import sqlalchemy as sa
from alembic import op

revision = "product_color_size_v1"
down_revision = "whatsapp_welcome_template_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("products", sa.Column("color", sa.String(100), nullable=True))
    op.add_column("products", sa.Column("size", sa.String(100), nullable=True))


def downgrade() -> None:
    op.drop_column("products", "size")
    op.drop_column("products", "color")
