"""add company_phone, industry, address to leads

Revision ID: d8e2f4a3c901
Revises: c7a3d5f2b801
Create Date: 2026-02-10

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "d8e2f4a3c901"
down_revision = "c7a3d5f2b801"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("leads", sa.Column("company_phone", sa.String(50), nullable=True))
    op.add_column("leads", sa.Column("industry", sa.String(255), nullable=True))
    op.add_column("leads", sa.Column("address", sa.Text(), nullable=True))
    op.create_index("ix_leads_industry", "leads", ["industry"])


def downgrade() -> None:
    op.drop_index("ix_leads_industry", table_name="leads")
    op.drop_column("leads", "address")
    op.drop_column("leads", "industry")
    op.drop_column("leads", "company_phone")
