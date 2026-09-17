"""Add brand column on products.

Revision ID: product_brand_v1
Revises: chat_analytics_train_v3
"""
import sqlalchemy as sa
from alembic import op

revision = "product_brand_v1"
down_revision = "chat_analytics_train_v3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "products",
        sa.Column("brand", sa.String(120), nullable=True),
    )
    op.create_index("ix_products_brand", "products", ["brand"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_products_brand", table_name="products")
    op.drop_column("products", "brand")
