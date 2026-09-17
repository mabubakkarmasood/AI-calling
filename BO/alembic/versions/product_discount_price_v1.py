"""Add discount_price to products for sale pricing on catalog cards.

Revision ID: product_discount_price_v1
Revises: catalog_sync_v1
"""
import sqlalchemy as sa
from alembic import op

revision = "product_discount_price_v1"
down_revision = "catalog_sync_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "products",
        sa.Column("discount_price", sa.Numeric(10, 2), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("products", "discount_price")
