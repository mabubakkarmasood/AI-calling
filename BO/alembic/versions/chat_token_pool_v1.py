"""Chat token pools - per-project allocation and usage ledger.

Revision ID: chat_token_pool_v1
Revises: chat_module_phase3_v1
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "chat_token_pool_v1"
down_revision = "chat_module_phase3_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "chat_projects",
        sa.Column("tokens_allocated", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "chat_projects",
        sa.Column("tokens_used", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "chat_projects",
        sa.Column("tokens_from_addon", sa.Integer(), nullable=False, server_default="0"),
    )

    op.create_table(
        "tenant_chat_token_pools",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("addon_balance", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("tenant_id", name="uq_tenant_chat_token_pool"),
    )
    op.create_index("ix_tenant_chat_token_pools_tenant_id", "tenant_chat_token_pools", ["tenant_id"])

    op.create_table(
        "chat_token_usage_logs",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("chat_project_id", UUID(as_uuid=True), sa.ForeignKey("chat_projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("output_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cache_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("source", sa.String(20), nullable=False, server_default="subscription"),
        sa.Column("channel", sa.String(20), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_chat_token_usage_logs_tenant_id", "chat_token_usage_logs", ["tenant_id"])
    op.create_index("ix_chat_token_usage_logs_chat_project_id", "chat_token_usage_logs", ["chat_project_id"])
    op.create_index("ix_chat_token_usage_logs_created_at", "chat_token_usage_logs", ["created_at"])


def downgrade() -> None:
    op.drop_table("chat_token_usage_logs")
    op.drop_table("tenant_chat_token_pools")
    op.drop_column("chat_projects", "tokens_from_addon")
    op.drop_column("chat_projects", "tokens_used")
    op.drop_column("chat_projects", "tokens_allocated")
