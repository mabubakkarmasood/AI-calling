"""Per-tenant store locale: currency, timezone, reply language

Replaces the deployment-global DEFAULT_STORE_* settings as the only source, so
one deployment can serve stores in different countries. NULL keeps the old
behaviour of falling back to the deployment default.

Revision ID: tenant_store_locale_v1
Revises: catalog_price_api_cfg_v1
Create Date: 2026-08-12
"""
from alembic import op
import sqlalchemy as sa

revision = "tenant_store_locale_v1"
down_revision = "catalog_price_api_cfg_v1"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("tenants", sa.Column("store_currency", sa.String(length=3), nullable=True))
    op.add_column("tenants", sa.Column("store_timezone", sa.String(length=64), nullable=True))
    op.add_column("tenants", sa.Column("store_language", sa.String(length=16), nullable=True))


def downgrade():
    op.drop_column("tenants", "store_language")
    op.drop_column("tenants", "store_timezone")
    op.drop_column("tenants", "store_currency")
