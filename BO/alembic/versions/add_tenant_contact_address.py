"""Tenant contact phone + billing address (signup / profile).

Revision ID: tenant_contact_addr_v1
Revises: add_promo_code_name_v1
"""
import sqlalchemy as sa
from alembic import op

revision = "tenant_contact_addr_v1"
down_revision = "add_promo_code_name_v1"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("tenants", sa.Column("contact_phone", sa.String(length=50), nullable=True))
    op.add_column("tenants", sa.Column("billing_address_line1", sa.String(length=500), nullable=True))
    op.add_column("tenants", sa.Column("billing_address_city", sa.String(length=120), nullable=True))
    op.add_column("tenants", sa.Column("billing_address_state", sa.String(length=120), nullable=True))
    op.add_column("tenants", sa.Column("billing_address_postal_code", sa.String(length=32), nullable=True))
    op.add_column("tenants", sa.Column("billing_address_country", sa.String(length=2), nullable=True))


def downgrade():
    op.drop_column("tenants", "billing_address_country")
    op.drop_column("tenants", "billing_address_postal_code")
    op.drop_column("tenants", "billing_address_state")
    op.drop_column("tenants", "billing_address_city")
    op.drop_column("tenants", "billing_address_line1")
    op.drop_column("tenants", "contact_phone")
