"""Catalog sync audit logs + alert dedupe timestamp on product_projects.

Revision ID: catalog_sync_logs_v1
Revises: product_audience_v1
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "catalog_sync_logs_v1"
down_revision = "product_audience_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "catalog_sync_logs",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "product_project_id",
            UUID(as_uuid=True),
            sa.ForeignKey("product_projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("mode", sa.String(16), nullable=False),
        sa.Column("created_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("deactivated_count", sa.Integer(), nullable=True),
        sa.Column("failed_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("active_products", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("errors_json", sa.Text(), nullable=True),
        sa.Column("client_ip", sa.String(64), nullable=True),
        sa.Column("user_agent", sa.String(512), nullable=True),
        sa.Column("ok", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_catalog_sync_logs_tenant_id", "catalog_sync_logs", ["tenant_id"])
    op.create_index("ix_catalog_sync_logs_product_project_id", "catalog_sync_logs", ["product_project_id"])
    op.create_index("ix_catalog_sync_logs_created_at", "catalog_sync_logs", ["created_at"])
    op.add_column(
        "product_projects",
        sa.Column("catalog_sync_alert_last_at", sa.DateTime(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("product_projects", "catalog_sync_alert_last_at")
    op.drop_index("ix_catalog_sync_logs_created_at", table_name="catalog_sync_logs")
    op.drop_index("ix_catalog_sync_logs_product_project_id", table_name="catalog_sync_logs")
    op.drop_index("ix_catalog_sync_logs_tenant_id", table_name="catalog_sync_logs")
    op.drop_table("catalog_sync_logs")
