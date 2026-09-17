"""Chat token pool phase 2 - reallocation log, addon purchases, expiry tracking.

Revision ID: chat_token_pool_v2
Revises: chat_token_pool_v1
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "chat_token_pool_v2"
down_revision = "chat_token_pool_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "tenant_chat_token_pools",
        sa.Column("setup_tokens_consumed", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "tenant_chat_token_pools",
        sa.Column("last_subscription_expiry_at", sa.DateTime(), nullable=True),
    )

    op.create_table(
        "chat_token_reallocations",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("action", sa.String(20), nullable=False),
        sa.Column("from_project_id", UUID(as_uuid=True), sa.ForeignKey("chat_projects.id", ondelete="SET NULL"), nullable=True),
        sa.Column("to_project_id", UUID(as_uuid=True), sa.ForeignKey("chat_projects.id", ondelete="SET NULL"), nullable=True),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("note", sa.String(255), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_chat_token_reallocations_tenant_id", "chat_token_reallocations", ["tenant_id"])

    op.create_table(
        "chat_token_addon_purchases",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("stripe_session_id", sa.String(255), nullable=False),
        sa.Column("addon_slug", sa.String(100), nullable=False),
        sa.Column("token_amount", sa.Integer(), nullable=False),
        sa.Column("amount_cents", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("stripe_session_id", name="uq_chat_token_addon_stripe_session"),
    )
    op.create_index("ix_chat_token_addon_purchases_tenant_id", "chat_token_addon_purchases", ["tenant_id"])


def downgrade() -> None:
    op.drop_table("chat_token_addon_purchases")
    op.drop_table("chat_token_reallocations")
    op.drop_column("tenant_chat_token_pools", "last_subscription_expiry_at")
    op.drop_column("tenant_chat_token_pools", "setup_tokens_consumed")
