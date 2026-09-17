"""Catalog sync API key and last sync metadata on product_projects.

Revision ID: catalog_sync_v1
Revises: chat_shopping_context_v1
"""
import sqlalchemy as sa
from alembic import op

revision = "catalog_sync_v1"
down_revision = "chat_shopping_context_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "product_projects",
        sa.Column("catalog_sync_api_key", sa.String(128), nullable=True),
    )
    op.add_column(
        "product_projects",
        sa.Column("catalog_last_sync_at", sa.DateTime(), nullable=True),
    )
    op.add_column(
        "product_projects",
        sa.Column("catalog_sync_meta", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("product_projects", "catalog_sync_meta")
    op.drop_column("product_projects", "catalog_last_sync_at")
    op.drop_column("product_projects", "catalog_sync_api_key")
