"""Chat analytics events for intelligence module.

Revision ID: chat_analytics_events_v1
Revises: product_price_synced_at_v1
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "chat_analytics_events_v1"
down_revision = "product_price_synced_at_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "chat_analytics_events",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.Column("chat_project_id", sa.UUID(), nullable=False),
        sa.Column("conversation_id", sa.UUID(), nullable=False),
        sa.Column("customer_message_id", sa.UUID(), nullable=True),
        sa.Column("ai_message_id", sa.UUID(), nullable=True),
        sa.Column("channel", sa.String(20), nullable=False, server_default="embed"),
        sa.Column("customer_phone", sa.String(32), nullable=True),
        sa.Column("session_id", sa.String(64), nullable=True),
        sa.Column("country_code", sa.String(8), nullable=True),
        sa.Column("customer_body", sa.Text(), nullable=True),
        sa.Column("search_intent", sa.Text(), nullable=True),
        sa.Column("primary_keyword", sa.String(255), nullable=True),
        sa.Column("keywords", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("analysis_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("reply_mode", sa.String(20), nullable=False, server_default="chat"),
        sa.Column("conversation_type", sa.String(32), nullable=False, server_default="chat"),
        sa.Column("search_catalog", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("search_docs", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("is_smalltalk", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("handoff_triggered", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("zero_result", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("products_shown_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("product_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("categories_shown", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("cache_hit", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["chat_project_id"], ["chat_projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["conversation_id"], ["chat_conversations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["customer_message_id"], ["chat_messages.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["ai_message_id"], ["chat_messages.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_chat_analytics_events_tenant", "chat_analytics_events", ["tenant_id"])
    op.create_index("ix_chat_analytics_events_project", "chat_analytics_events", ["chat_project_id"])
    op.create_index("ix_chat_analytics_events_conversation", "chat_analytics_events", ["conversation_id"])
    op.create_index("ix_chat_analytics_events_phone", "chat_analytics_events", ["customer_phone"])
    op.create_index("ix_chat_analytics_events_session", "chat_analytics_events", ["session_id"])
    op.create_index("ix_chat_analytics_events_primary_keyword", "chat_analytics_events", ["primary_keyword"])
    op.create_index("ix_chat_analytics_events_created", "chat_analytics_events", ["created_at"])
    op.create_index(
        "ix_chat_analytics_project_created",
        "chat_analytics_events",
        ["chat_project_id", "created_at"],
    )
    op.create_index(
        "ix_chat_analytics_project_keyword",
        "chat_analytics_events",
        ["chat_project_id", "primary_keyword"],
    )


def downgrade() -> None:
    op.drop_index("ix_chat_analytics_project_keyword", table_name="chat_analytics_events")
    op.drop_index("ix_chat_analytics_project_created", table_name="chat_analytics_events")
    op.drop_index("ix_chat_analytics_events_created", table_name="chat_analytics_events")
    op.drop_index("ix_chat_analytics_events_primary_keyword", table_name="chat_analytics_events")
    op.drop_index("ix_chat_analytics_events_session", table_name="chat_analytics_events")
    op.drop_index("ix_chat_analytics_events_phone", table_name="chat_analytics_events")
    op.drop_index("ix_chat_analytics_events_conversation", table_name="chat_analytics_events")
    op.drop_index("ix_chat_analytics_events_project", table_name="chat_analytics_events")
    op.drop_index("ix_chat_analytics_events_tenant", table_name="chat_analytics_events")
    op.drop_table("chat_analytics_events")
