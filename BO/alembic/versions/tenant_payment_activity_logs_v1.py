"""tenant_payment_activity_logs: Stripe webhook + billing API audit per tenant.

Revision ID: tenant_payment_activity_logs_v1
Revises: promo_code_scope_v1
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "tenant_payment_activity_logs_v1"
down_revision = "promo_code_scope_v1"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "tenant_payment_activity_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("log_kind", sa.String(length=40), nullable=False),
        sa.Column("stripe_event_id", sa.String(length=255), nullable=True),
        sa.Column("stripe_event_type", sa.String(length=120), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("request_body", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("response_body", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("http_path", sa.String(length=500), nullable=True),
        sa.Column("http_status", sa.Integer(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_tenant_payment_activity_logs_tenant_id"),
        "tenant_payment_activity_logs",
        ["tenant_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_tenant_payment_activity_logs_log_kind"),
        "tenant_payment_activity_logs",
        ["log_kind"],
        unique=False,
    )
    op.create_index(
        op.f("ix_tenant_payment_activity_logs_stripe_event_id"),
        "tenant_payment_activity_logs",
        ["stripe_event_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_tenant_payment_activity_logs_stripe_event_type"),
        "tenant_payment_activity_logs",
        ["stripe_event_type"],
        unique=False,
    )
    op.create_index(
        op.f("ix_tenant_payment_activity_logs_http_status"),
        "tenant_payment_activity_logs",
        ["http_status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_tenant_payment_activity_logs_created_at"),
        "tenant_payment_activity_logs",
        ["created_at"],
        unique=False,
    )


def downgrade():
    op.drop_index(op.f("ix_tenant_payment_activity_logs_created_at"), table_name="tenant_payment_activity_logs")
    op.drop_index(op.f("ix_tenant_payment_activity_logs_http_status"), table_name="tenant_payment_activity_logs")
    op.drop_index(op.f("ix_tenant_payment_activity_logs_stripe_event_type"), table_name="tenant_payment_activity_logs")
    op.drop_index(op.f("ix_tenant_payment_activity_logs_stripe_event_id"), table_name="tenant_payment_activity_logs")
    op.drop_index(op.f("ix_tenant_payment_activity_logs_log_kind"), table_name="tenant_payment_activity_logs")
    op.drop_index(op.f("ix_tenant_payment_activity_logs_tenant_id"), table_name="tenant_payment_activity_logs")
    op.drop_table("tenant_payment_activity_logs")
