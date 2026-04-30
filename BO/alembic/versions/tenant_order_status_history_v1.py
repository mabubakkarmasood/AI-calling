"""tenant_order_status_history: admin manual payment status log per tenant.

Revision ID: tenant_order_status_history_v1
Revises: order_logs_gateway_view_v1
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "tenant_order_status_history_v1"
down_revision = "order_logs_gateway_view_v1"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "tenant_order_status_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("payment_status", sa.String(length=80), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("admin_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("admin_email", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["admin_user_id"], ["admin_users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_tenant_order_status_history_tenant_id"),
        "tenant_order_status_history",
        ["tenant_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_tenant_order_status_history_created_at"),
        "tenant_order_status_history",
        ["created_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_tenant_order_status_history_admin_user_id"),
        "tenant_order_status_history",
        ["admin_user_id"],
        unique=False,
    )


def downgrade():
    op.drop_index(op.f("ix_tenant_order_status_history_admin_user_id"), table_name="tenant_order_status_history")
    op.drop_index(op.f("ix_tenant_order_status_history_created_at"), table_name="tenant_order_status_history")
    op.drop_index(op.f("ix_tenant_order_status_history_tenant_id"), table_name="tenant_order_status_history")
    op.drop_table("tenant_order_status_history")
