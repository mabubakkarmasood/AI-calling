"""Add products table, WhatsApp fields on tenants, audit_logs, system_config

Revision ID: add_whatsapp_products
Revises: add_admin_panel
Create Date: 2026-03-24

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "add_whatsapp_products"
down_revision = "add_admin_panel"
branch_labels = None
depends_on = None


def upgrade():
    # Products table
    op.create_table(
        "products",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("image_url", sa.Text(), nullable=True),
        sa.Column("price", sa.Numeric(10, 2), nullable=True),
        sa.Column("currency", sa.String(10), server_default="USD"),
        sa.Column("category", sa.String(100), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default="true"),
        sa.Column("sort_order", sa.Integer(), server_default="0"),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_products_tenant_id", "products", ["tenant_id"])

    # WhatsApp fields on tenants
    op.add_column("tenants", sa.Column("whatsapp_phone_number_id", sa.String(255), nullable=True))
    op.add_column("tenants", sa.Column("whatsapp_access_token_encrypted", sa.Text(), nullable=True))
    op.add_column("tenants", sa.Column("whatsapp_business_account_id", sa.String(255), nullable=True))
    op.add_column("tenants", sa.Column("whatsapp_enabled", sa.Boolean(), server_default="false"))

    # Audit logs table (for admin panel)
    op.execute("""
        CREATE TABLE IF NOT EXISTS audit_logs (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            admin_id UUID REFERENCES admin_users(id) ON DELETE SET NULL,
            admin_email VARCHAR(255),
            action VARCHAR(100) NOT NULL,
            target_type VARCHAR(50),
            target_id VARCHAR(255),
            details JSONB,
            ip_address VARCHAR(50),
            created_at TIMESTAMP DEFAULT NOW()
        )
    """)
    op.execute("CREATE INDEX IF NOT EXISTS ix_audit_logs_admin_id ON audit_logs (admin_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_audit_logs_action ON audit_logs (action)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_audit_logs_target_type ON audit_logs (target_type)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_audit_logs_created_at ON audit_logs (created_at)")

    # System config table
    op.execute("""
        CREATE TABLE IF NOT EXISTS system_config (
            key VARCHAR(100) PRIMARY KEY,
            value JSONB,
            updated_by UUID,
            updated_at TIMESTAMP DEFAULT NOW()
        )
    """)


def downgrade():
    op.execute("DROP TABLE IF EXISTS system_config")
    op.execute("DROP TABLE IF EXISTS audit_logs")
    op.drop_column("tenants", "whatsapp_enabled")
    op.drop_column("tenants", "whatsapp_business_account_id")
    op.drop_column("tenants", "whatsapp_access_token_encrypted")
    op.drop_column("tenants", "whatsapp_phone_number_id")
    op.drop_index("ix_products_tenant_id", table_name="products")
    op.drop_table("products")
