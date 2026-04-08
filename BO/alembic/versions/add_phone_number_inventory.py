"""add phone number inventory for auto-provisioning

Revision ID: l6m7n8o9p0q1
Revises: k5l6m7n8o9p0
Create Date: 2026-02-09

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, ENUM

revision = "l6m7n8o9p0q1"
down_revision = "k5l6m7n8o9p0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Create phone_numbers table
    op.create_table(
        "phone_numbers",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("phone_number", sa.String(50), nullable=False, unique=True),
        sa.Column("provider", sa.String(50), nullable=False, default="twilio"),
        sa.Column("provider_sid", sa.String(255), nullable=True),
        sa.Column("region", sa.String(10), nullable=False, default="US"),
        sa.Column("status", sa.String(50), nullable=False, default="available"),
        sa.Column("tenant_id", UUID(as_uuid=True), nullable=True),
        sa.Column("assigned_at", sa.DateTime(), nullable=True),
        sa.Column("released_at", sa.DateTime(), nullable=True),
        sa.Column("cost_per_month", sa.Float(), nullable=False, default=1.0),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="SET NULL"),
    )
    
    # Create indexes
    op.create_index("ix_phone_numbers_phone_number", "phone_numbers", ["phone_number"], unique=True)
    op.create_index("ix_phone_numbers_status", "phone_numbers", ["status"])
    op.create_index("ix_phone_numbers_tenant_id", "phone_numbers", ["tenant_id"])
    op.create_index("ix_phone_numbers_region", "phone_numbers", ["region"])
    op.create_index("ix_phone_numbers_provider_sid", "phone_numbers", ["provider_sid"])
    
    # Add tenant relationship columns
    op.add_column("tenants", sa.Column("auto_provisioned_phone_number_id", UUID(as_uuid=True), nullable=True))
    op.add_column("tenants", sa.Column("phone_number_status", sa.String(50), nullable=True, default="pending"))
    op.create_foreign_key(
        "fk_tenants_auto_provisioned_phone_number",
        "tenants",
        "phone_numbers",
        ["auto_provisioned_phone_number_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_tenants_auto_provisioned_phone_number_id", "tenants", ["auto_provisioned_phone_number_id"])


def downgrade() -> None:
    op.drop_index("ix_tenants_auto_provisioned_phone_number_id", table_name="tenants")
    op.drop_constraint("fk_tenants_auto_provisioned_phone_number", "tenants", type_="foreignkey")
    op.drop_column("tenants", "phone_number_status")
    op.drop_column("tenants", "auto_provisioned_phone_number_id")
    op.drop_table("phone_numbers")
