"""Cancellation appeals: tenant requests + admin chat + accept (refund) / reject.

Revision ID: cancellation_appeals_v1
Revises: checkout_promo_consumption_v1
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "cancellation_appeals_v1"
down_revision = "checkout_promo_consumption_v1"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "cancellation_appeals",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("tenant_id", UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("admin_id", UUID(as_uuid=True), sa.ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("admin_note", sa.Text(), nullable=True),
        sa.Column("decided_at", sa.DateTime(), nullable=True),
        sa.Column("stripe_refund_id", sa.String(255), nullable=True),
        sa.Column("stripe_charge_id", sa.String(255), nullable=True),
        sa.Column("refund_amount_cents", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
    )
    op.create_index("ix_cancellation_appeals_tenant_id", "cancellation_appeals", ["tenant_id"])
    op.create_index("ix_cancellation_appeals_status", "cancellation_appeals", ["status"])
    op.create_index("ix_cancellation_appeals_created_at", "cancellation_appeals", ["created_at"])

    op.create_table(
        "cancellation_appeal_messages",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "appeal_id",
            UUID(as_uuid=True),
            sa.ForeignKey("cancellation_appeals.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("from_admin", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("admin_user_id", UUID(as_uuid=True), sa.ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("tenant_user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
    )
    op.create_index("ix_cancellation_appeal_messages_appeal_id", "cancellation_appeal_messages", ["appeal_id"])


def downgrade():
    op.drop_index("ix_cancellation_appeal_messages_appeal_id", table_name="cancellation_appeal_messages")
    op.drop_table("cancellation_appeal_messages")
    op.drop_index("ix_cancellation_appeals_created_at", table_name="cancellation_appeals")
    op.drop_index("ix_cancellation_appeals_status", table_name="cancellation_appeals")
    op.drop_index("ix_cancellation_appeals_tenant_id", table_name="cancellation_appeals")
    op.drop_table("cancellation_appeals")
