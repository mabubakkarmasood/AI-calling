"""Phase 2 orchestrator: agent_profiles, routing logs, tool logs, MCP tokens."""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "chat_orchestrator_phase2_v1"
down_revision = "product_meta_keywords_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "agent_profiles",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=True),
        sa.Column(
            "chat_project_id",
            UUID(as_uuid=True),
            sa.ForeignKey("chat_projects.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("preset_id", sa.String(50), nullable=False),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("feature_key", sa.String(80), nullable=False),
        sa.Column("channels", JSONB(), server_default='["embed","whatsapp"]', nullable=False),
        sa.Column(
            "allowed_tools",
            JSONB(),
            server_default='["kb_search","faq_lookup","handoff","client_config"]',
            nullable=False,
        ),
        sa.Column("is_default", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("is_platform_template", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("system_prompt_override", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("tenant_id", "chat_project_id", "preset_id", name="uq_agent_profiles_scope_preset"),
    )
    op.create_index("ix_agent_profiles_tenant_id", "agent_profiles", ["tenant_id"])
    op.create_index("ix_agent_profiles_chat_project_id", "agent_profiles", ["chat_project_id"])
    op.create_index("ix_agent_profiles_preset_id", "agent_profiles", ["preset_id"])
    op.create_index("ix_agent_profiles_feature_key", "agent_profiles", ["feature_key"])

    op.create_table(
        "tool_invocation_logs",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "chat_project_id",
            UUID(as_uuid=True),
            sa.ForeignKey("chat_projects.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "conversation_id",
            UUID(as_uuid=True),
            sa.ForeignKey("chat_conversations.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("agent_preset_id", sa.String(50), nullable=True),
        sa.Column("tool_name", sa.String(80), nullable=False),
        sa.Column("source", sa.String(32), server_default="internal", nullable=False),
        sa.Column("success", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("request_summary", sa.Text(), nullable=True),
        sa.Column("response_summary", sa.Text(), nullable=True),
        sa.Column("metadata_json", JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_tool_invocation_logs_tenant_id", "tool_invocation_logs", ["tenant_id"])
    op.create_index("ix_tool_invocation_logs_chat_project_id", "tool_invocation_logs", ["chat_project_id"])
    op.create_index("ix_tool_invocation_logs_tool_name", "tool_invocation_logs", ["tool_name"])
    op.create_index("ix_tool_invocation_logs_created_at", "tool_invocation_logs", ["created_at"])

    op.create_table(
        "conversation_routing_logs",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "chat_project_id",
            UUID(as_uuid=True),
            sa.ForeignKey("chat_projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "conversation_id",
            UUID(as_uuid=True),
            sa.ForeignKey("chat_conversations.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "customer_message_id",
            UUID(as_uuid=True),
            sa.ForeignKey("chat_messages.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("channel", sa.String(20), server_default="embed", nullable=False),
        sa.Column("message_preview", sa.Text(), nullable=True),
        sa.Column("intent", sa.String(32), nullable=False),
        sa.Column("agent_preset_id", sa.String(50), nullable=False),
        sa.Column(
            "agent_profile_id",
            UUID(as_uuid=True),
            sa.ForeignKey("agent_profiles.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("reason", sa.String(120), nullable=True),
        sa.Column("routing_payload", JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_conversation_routing_logs_tenant_id", "conversation_routing_logs", ["tenant_id"])
    op.create_index("ix_conversation_routing_logs_chat_project_id", "conversation_routing_logs", ["chat_project_id"])
    op.create_index("ix_conversation_routing_logs_intent", "conversation_routing_logs", ["intent"])
    op.create_index("ix_conversation_routing_logs_created_at", "conversation_routing_logs", ["created_at"])

    op.create_table(
        "mcp_tool_tokens",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "chat_project_id",
            UUID(as_uuid=True),
            sa.ForeignKey("chat_projects.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("token_prefix", sa.String(16), nullable=False),
        sa.Column("token_hash", sa.String(128), nullable=False),
        sa.Column(
            "allowed_tools",
            JSONB(),
            server_default='["kb_search","faq_lookup","client_config"]',
            nullable=False,
        ),
        sa.Column(
            "created_by_user_id",
            UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("expires_at", sa.DateTime(), nullable=True),
        sa.Column("last_used_at", sa.DateTime(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_mcp_tool_tokens_tenant_id", "mcp_tool_tokens", ["tenant_id"])
    op.create_index("ix_mcp_tool_tokens_token_prefix", "mcp_tool_tokens", ["token_prefix"])


def downgrade() -> None:
    op.drop_table("mcp_tool_tokens")
    op.drop_table("conversation_routing_logs")
    op.drop_table("tool_invocation_logs")
    op.drop_table("agent_profiles")
