"""add per-tenant CRM OAuth credentials

Revision ID: i3j4k5l6m7n8
Revises: h2i3j4k5l6m7
Create Date: 2026-02-12

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "i3j4k5l6m7n8"
down_revision = "h2i3j4k5l6m7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Add per-tenant OAuth credentials for Zoho, HubSpot, Salesforce
    op.add_column("tenants", sa.Column("zoho_client_id", sa.String(500), nullable=True))
    op.add_column("tenants", sa.Column("zoho_client_secret_encrypted", sa.Text(), nullable=True))
    op.add_column("tenants", sa.Column("salesforce_client_id", sa.String(500), nullable=True))
    op.add_column("tenants", sa.Column("salesforce_client_secret_encrypted", sa.Text(), nullable=True))
    op.add_column("tenants", sa.Column("hubspot_client_id", sa.String(500), nullable=True))
    op.add_column("tenants", sa.Column("hubspot_client_secret_encrypted", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("tenants", "hubspot_client_secret_encrypted")
    op.drop_column("tenants", "hubspot_client_id")
    op.drop_column("tenants", "salesforce_client_secret_encrypted")
    op.drop_column("tenants", "salesforce_client_id")
    op.drop_column("tenants", "zoho_client_secret_encrypted")
    op.drop_column("tenants", "zoho_client_id")
