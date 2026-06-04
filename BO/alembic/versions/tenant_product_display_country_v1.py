"""Add product_display_country to tenants for catalog price display."""
import sqlalchemy as sa
from alembic import op

revision = "tenant_prod_display_v1"
down_revision = "tenant_ent_usage_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "tenants",
        sa.Column("product_display_country", sa.String(2), nullable=True, server_default="US"),
    )


def downgrade() -> None:
    op.drop_column("tenants", "product_display_country")
