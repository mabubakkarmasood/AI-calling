"""Per-catalog WhatsApp Buy now checkout base URL + store product id.

Revision ID: catalog_checkout_base_v1
Revises: embed_avatar_v1
"""
import sqlalchemy as sa
from alembic import op

revision = "catalog_checkout_base_v1"
down_revision = "embed_avatar_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("product_projects", sa.Column("checkout_base_url", sa.Text(), nullable=True))
    op.add_column(
        "product_projects",
        sa.Column("checkout_url_pattern", sa.String(255), nullable=False, server_default="{base}{id}"),
    )
    op.add_column(
        "product_projects",
        sa.Column("buy_now_button_label", sa.String(40), nullable=False, server_default="Buy now"),
    )
    op.add_column(
        "product_projects",
        sa.Column(
            "whatsapp_buy_now_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.add_column("products", sa.Column("store_product_id", sa.String(64), nullable=True))


def downgrade() -> None:
    op.drop_column("products", "store_product_id")
    op.drop_column("product_projects", "whatsapp_buy_now_enabled")
    op.drop_column("product_projects", "buy_now_button_label")
    op.drop_column("product_projects", "checkout_url_pattern")
    op.drop_column("product_projects", "checkout_base_url")
