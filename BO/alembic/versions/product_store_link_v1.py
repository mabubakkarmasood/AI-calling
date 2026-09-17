"""Product store URL and catalog show-store-links toggle.

Revision ID: product_store_link_v1
Revises: product_projects_v1
"""
import sqlalchemy as sa
from alembic import op

revision = "product_store_link_v1"
down_revision = "product_projects_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("products", sa.Column("store_url", sa.Text(), nullable=True))
    op.add_column(
        "product_projects",
        sa.Column("show_store_links", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )


def downgrade() -> None:
    op.drop_column("product_projects", "show_store_links")
    op.drop_column("products", "store_url")
