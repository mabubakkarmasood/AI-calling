"""Add product cup_size for bra variants (band in size, cup in cup_size).

Revision ID: product_cup_size_v1
Revises: product_color_size_v1
"""
import sqlalchemy as sa
from alembic import op

revision = "product_cup_size_v1"
down_revision = "product_color_size_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("products", sa.Column("cup_size", sa.String(20), nullable=True))


def downgrade() -> None:
    op.drop_column("products", "cup_size")
