"""Catalog file sync + dual cache config on product_projects.

Revision ID: catalog_file_sync_v1
Revises: catalog_sync_logs_v1
"""
import sqlalchemy as sa
from alembic import op

revision = "catalog_file_sync_v1"
down_revision = "catalog_sync_logs_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("product_projects", sa.Column("catalog_file_url", sa.Text(), nullable=True))
    op.add_column("product_projects", sa.Column("catalog_file_fetch_auth", sa.Text(), nullable=True))
    op.add_column("product_projects", sa.Column("catalog_price_api_url", sa.Text(), nullable=True))
    op.add_column("product_projects", sa.Column("catalog_price_api_auth", sa.Text(), nullable=True))
    op.add_column(
        "product_projects",
        sa.Column("catalog_active_cache_slot", sa.String(2), nullable=False, server_default="c1"),
    )
    op.add_column(
        "product_projects",
        sa.Column("catalog_rebuild_status", sa.String(32), nullable=False, server_default="idle"),
    )
    op.add_column("product_projects", sa.Column("catalog_slot_c1_built_at", sa.DateTime(), nullable=True))
    op.add_column("product_projects", sa.Column("catalog_slot_c2_built_at", sa.DateTime(), nullable=True))
    op.add_column("catalog_sync_logs", sa.Column("target_slot", sa.String(2), nullable=True))
    op.add_column("catalog_sync_logs", sa.Column("duration_ms", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("catalog_sync_logs", "duration_ms")
    op.drop_column("catalog_sync_logs", "target_slot")
    op.drop_column("product_projects", "catalog_slot_c2_built_at")
    op.drop_column("product_projects", "catalog_slot_c1_built_at")
    op.drop_column("product_projects", "catalog_rebuild_status")
    op.drop_column("product_projects", "catalog_active_cache_slot")
    op.drop_column("product_projects", "catalog_price_api_auth")
    op.drop_column("product_projects", "catalog_price_api_url")
    op.drop_column("product_projects", "catalog_file_fetch_auth")
    op.drop_column("product_projects", "catalog_file_url")
