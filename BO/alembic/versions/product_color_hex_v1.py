"""Add optional color_hex for website product card swatches.

Revision ID: product_color_hex_v1
Revises: product_cup_size_v1
"""
import sqlalchemy as sa
from alembic import op

revision = "product_color_hex_v1"
down_revision = "product_cup_size_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("products", sa.Column("color_hex", sa.String(7), nullable=True))


def downgrade() -> None:
    op.drop_column("products", "color_hex")
