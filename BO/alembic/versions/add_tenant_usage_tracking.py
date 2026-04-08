"""add tenant usage tracking for subscription limits

Revision ID: m7n8o9p0q1r2
Revises: l6m7n8o9p0q1
Create Date: 2026-02-09

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

revision = "m7n8o9p0q1r2"
down_revision = "l6m7n8o9p0q1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Check if table already exists (in case it was created manually)
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = inspector.get_table_names()
    
    if "tenant_usage" not in tables:
        # Create tenant_usage table
        op.create_table(
            "tenant_usage",
            sa.Column("id", UUID(as_uuid=True), primary_key=True),
            sa.Column("tenant_id", UUID(as_uuid=True), nullable=False),
            sa.Column("month_year", sa.String(7), nullable=False),  # Format: "2025-02"
            sa.Column("calls_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("documents_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("tokens_used", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
            sa.UniqueConstraint("tenant_id", "month_year", name="uq_tenant_usage_month"),
        )
    
    # Create indexes (check if they exist first)
    indexes = inspector.get_indexes("tenant_usage") if "tenant_usage" in tables else []
    index_names = [idx["name"] for idx in indexes]
    
    if "ix_tenant_usage_tenant_id" not in index_names:
        op.create_index("ix_tenant_usage_tenant_id", "tenant_usage", ["tenant_id"])
    if "ix_tenant_usage_month_year" not in index_names:
        op.create_index("ix_tenant_usage_month_year", "tenant_usage", ["month_year"])


def downgrade() -> None:
    op.drop_index("ix_tenant_usage_month_year", table_name="tenant_usage")
    op.drop_index("ix_tenant_usage_tenant_id", table_name="tenant_usage")
    op.drop_table("tenant_usage")
