"""add apollo integration and integration_activities table

Revision ID: c7a3d5f2b801
Revises: b4f9c2e1a301
Create Date: 2026-02-10

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID


# revision identifiers, used by Alembic.
revision = "c7a3d5f2b801"
down_revision = "b4f9c2e1a301"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Apollo API key column on tenants
    op.add_column("tenants", sa.Column("apollo_api_key_encrypted", sa.Text(), nullable=True))

    # Integration activity tracking table
    op.create_table(
        "integration_activities",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("tenant_id", UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("integration", sa.String(50), nullable=False, index=True),
        sa.Column("action", sa.String(100), nullable=False),
        sa.Column("status", sa.String(20), server_default="success"),
        sa.Column("record_count", sa.Integer(), server_default="1"),
        sa.Column("details", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), index=True),
    )


def downgrade() -> None:
    op.drop_table("integration_activities")
    op.drop_column("tenants", "apollo_api_key_encrypted")
