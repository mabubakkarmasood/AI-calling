"""add CRM integration credential columns to tenants

Revision ID: b4f9c2e1a301
Revises: ab317b4ae5b6
Create Date: 2026-02-09

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "b4f9c2e1a301"
down_revision = "ab317b4ae5b6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("tenants", sa.Column("zoho_credentials_encrypted", sa.Text(), nullable=True))
    op.add_column("tenants", sa.Column("salesforce_credentials_encrypted", sa.Text(), nullable=True))
    op.add_column("tenants", sa.Column("hubspot_credentials_encrypted", sa.Text(), nullable=True))
    op.add_column("tenants", sa.Column("brevo_api_key_encrypted", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("tenants", "brevo_api_key_encrypted")
    op.drop_column("tenants", "hubspot_credentials_encrypted")
    op.drop_column("tenants", "salesforce_credentials_encrypted")
    op.drop_column("tenants", "zoho_credentials_encrypted")
