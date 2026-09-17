"""Add audience on products and catalog embedding metadata on product_projects.

Revision ID: product_audience_v1
Revises: product_discount_price_v1
"""
import sqlalchemy as sa
from alembic import op

revision = "product_audience_v1"
down_revision = "product_discount_price_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "products",
        sa.Column("audience", sa.String(20), nullable=True),
    )
    op.add_column(
        "product_projects",
        sa.Column("catalog_last_embedded_at", sa.DateTime(), nullable=True),
    )
    op.add_column(
        "product_projects",
        sa.Column("catalog_embedding_meta", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("product_projects", "catalog_embedding_meta")
    op.drop_column("product_projects", "catalog_last_embedded_at")
    op.drop_column("products", "audience")
