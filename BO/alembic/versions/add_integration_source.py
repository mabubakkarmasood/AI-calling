"""add integration_source to leads

Revision ID: e8f3a5b6c902
Revises: d8e2f4a3c901
Create Date: 2026-02-11

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "e8f3a5b6c902"
down_revision = "d8e2f4a3c901"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("leads", sa.Column("integration_source", sa.String(50), nullable=True))
    op.create_index("ix_leads_integration_source", "leads", ["integration_source"])


def downgrade() -> None:
    op.drop_index("ix_leads_integration_source", table_name="leads")
    op.drop_column("leads", "integration_source")
