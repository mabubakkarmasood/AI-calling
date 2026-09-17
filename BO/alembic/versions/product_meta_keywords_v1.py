"""Add product meta_keywords for catalog search tags.

Revision ID: product_meta_keywords_v1
Revises: tenant_store_locale_v1
"""
import sqlalchemy as sa
from alembic import op

revision = "product_meta_keywords_v1"
down_revision = "tenant_store_locale_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "products",
        sa.Column("meta_keywords", sa.String(500), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("products", "meta_keywords")
