"""Add catalog_price_api_config so each store can map its own price API contract."""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "catalog_price_api_cfg_v1"
down_revision = "product_brand_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "product_projects",
        sa.Column("catalog_price_api_config", postgresql.JSONB(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("product_projects", "catalog_price_api_config")
