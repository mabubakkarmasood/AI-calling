"""Add price_synced_at to products for daily price cache.

Revision ID: product_price_synced_at_v1
Revises: chat_project_contacts_v1
"""
import sqlalchemy as sa
from alembic import op

revision = "product_price_synced_at_v1"
down_revision = "chat_project_contacts_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("products", sa.Column("price_synced_at", sa.DateTime(), nullable=True))
    op.create_index("ix_products_price_synced_at", "products", ["price_synced_at"])


def downgrade() -> None:
    op.drop_index("ix_products_price_synced_at", table_name="products")
    op.drop_column("products", "price_synced_at")
