"""Single catalog cache timestamp on product_projects.

Revision ID: catalog_single_cache_v1
Revises: catalog_file_sync_v1
"""
import sqlalchemy as sa
from alembic import op

revision = "catalog_single_cache_v1"
down_revision = "catalog_file_sync_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "product_projects",
        sa.Column("catalog_cache_built_at", sa.DateTime(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("product_projects", "catalog_cache_built_at")
