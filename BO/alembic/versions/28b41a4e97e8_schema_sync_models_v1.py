"""schema_sync_models_v1

Revision ID: 28b41a4e97e8
Revises: plan_show_on_website_v1
Create Date: 2026-10-08 11:25:49.837590

Idempotent index/column sync for DBs that already partially match current models.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "28b41a4e97e8"
down_revision: Union[str, None] = "plan_show_on_website_v1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _drop_idx(name: str, table: str) -> None:
    op.drop_index(name, table_name=table, if_exists=True)


def _add_idx(name: str, table: str, columns: list[str], *, unique: bool = False) -> None:
    op.create_index(name, table, columns, unique=unique, if_not_exists=True)


def _set_nullable(
    table: str,
    column: str,
    nullable: bool,
    *,
    existing_type,
    existing_server_default=None,
) -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    current = next(c for c in insp.get_columns(table) if c["name"] == column)
    if bool(current.get("nullable")) == nullable:
        return
    kwargs = {"existing_type": existing_type, "nullable": nullable}
    if existing_server_default is not None:
        kwargs["existing_server_default"] = existing_server_default
    op.alter_column(table, column, **kwargs)


def upgrade() -> None:
    _drop_idx("ix_addon_orders_occurred_at", "addon_orders")
    _drop_idx("ix_analytics_daily_rollups_project", "analytics_daily_rollups")
    _add_idx("ix_analytics_daily_rollups_chat_project_id", "analytics_daily_rollups", ["chat_project_id"])
    _add_idx("ix_analytics_daily_rollups_day", "analytics_daily_rollups", ["day"])
    _add_idx("ix_analytics_daily_rollups_tenant_id", "analytics_daily_rollups", ["tenant_id"])
    _add_idx("ix_analytics_geo_rollups_chat_project_id", "analytics_geo_rollups", ["chat_project_id"])
    _add_idx("ix_analytics_keyword_rollups_chat_project_id", "analytics_keyword_rollups", ["chat_project_id"])
    _add_idx("ix_analytics_keyword_rollups_day", "analytics_keyword_rollups", ["day"])
    _drop_idx("ix_analytics_number_rollups_project", "analytics_number_rollups")
    _add_idx("ix_analytics_number_rollups_chat_project_id", "analytics_number_rollups", ["chat_project_id"])
    _add_idx("ix_analytics_number_rollups_phone_e164", "analytics_number_rollups", ["phone_e164"])
    _add_idx("ix_analytics_session_rollups_chat_project_id", "analytics_session_rollups", ["chat_project_id"])
    _add_idx("ix_analytics_session_rollups_session_id", "analytics_session_rollups", ["session_id"])
    _drop_idx("ix_calls_tenant_created", "calls")
    _drop_idx("ix_calls_tenant_status", "calls")
    _add_idx("ix_calls_call_type", "calls", ["call_type"])
    _drop_idx("ix_campaigns_agent_voice_preset", "campaigns")
    _drop_idx("ix_campaigns_tenant_status", "campaigns")
    _add_idx("ix_campaigns_campaign_type", "campaigns", ["campaign_type"])
    _drop_idx("ix_chat_analytics_events_conversation", "chat_analytics_events")
    _drop_idx("ix_chat_analytics_events_created", "chat_analytics_events")
    _drop_idx("ix_chat_analytics_events_phone", "chat_analytics_events")
    _drop_idx("ix_chat_analytics_events_project", "chat_analytics_events")
    _drop_idx("ix_chat_analytics_events_session", "chat_analytics_events")
    _drop_idx("ix_chat_analytics_events_tenant", "chat_analytics_events")
    _add_idx("ix_chat_analytics_events_chat_project_id", "chat_analytics_events", ["chat_project_id"])
    _add_idx("ix_chat_analytics_events_conversation_id", "chat_analytics_events", ["conversation_id"])
    _add_idx("ix_chat_analytics_events_created_at", "chat_analytics_events", ["created_at"])
    _add_idx("ix_chat_analytics_events_customer_phone", "chat_analytics_events", ["customer_phone"])
    _add_idx("ix_chat_analytics_events_session_id", "chat_analytics_events", ["session_id"])
    _add_idx("ix_chat_analytics_events_tenant_id", "chat_analytics_events", ["tenant_id"])
    _drop_idx("ix_chat_conversations_status", "chat_conversations")
    _add_idx("ix_chat_conversations_customer_phone", "chat_conversations", ["customer_phone"])
    _add_idx("ix_chat_conversations_session_id", "chat_conversations", ["session_id"])
    _drop_idx("ix_chat_handoff_requests_status", "chat_handoff_requests")
    _drop_idx("ix_chat_ml_models_project", "chat_ml_models")
    _add_idx("ix_chat_ml_models_chat_project_id", "chat_ml_models", ["chat_project_id"])
    _add_idx("ix_chat_ml_models_tenant_id", "chat_ml_models", ["tenant_id"])
    _drop_idx("ix_chat_project_contacts_last_seen", "chat_project_contacts")
    _drop_idx("ix_chat_project_contacts_project", "chat_project_contacts")
    _drop_idx("ix_chat_project_contacts_tenant", "chat_project_contacts")
    _add_idx("ix_chat_project_contacts_chat_project_id", "chat_project_contacts", ["chat_project_id"])
    _add_idx("ix_chat_project_contacts_last_seen_at", "chat_project_contacts", ["last_seen_at"])
    _add_idx("ix_chat_project_contacts_tenant_id", "chat_project_contacts", ["tenant_id"])
    _set_nullable(
        "chat_projects",
        "embed_enabled",
        True,
        existing_type=sa.BOOLEAN(),
        existing_server_default=sa.text("true"),
    )
    _set_nullable(
        "chat_projects",
        "use_products_enabled",
        True,
        existing_type=sa.BOOLEAN(),
        existing_server_default=sa.text("false"),
    )
    _set_nullable(
        "chat_projects",
        "whatsapp_enabled",
        True,
        existing_type=sa.BOOLEAN(),
        existing_server_default=sa.text("false"),
    )
    _add_idx("ix_conversation_routing_logs_agent_preset_id", "conversation_routing_logs", ["agent_preset_id"])
    _add_idx("ix_conversation_routing_logs_conversation_id", "conversation_routing_logs", ["conversation_id"])
    _set_nullable("email_verifications", "created_at", True, existing_type=postgresql.TIMESTAMP())
    _drop_idx("ix_integration_activities_tenant_created", "integration_activities")
    _drop_idx("ix_integration_activities_tenant_integration", "integration_activities")
    _drop_idx("ix_leads_tenant_source", "leads")
    _drop_idx("ix_leads_tenant_status", "leads")
    _add_idx("ix_mcp_tool_tokens_chat_project_id", "mcp_tool_tokens", ["chat_project_id"])
    _set_nullable("phone_numbers", "created_at", True, existing_type=postgresql.TIMESTAMP())
    _set_nullable("phone_numbers", "updated_at", True, existing_type=postgresql.TIMESTAMP())
    _set_nullable(
        "plans",
        "billing_period_months",
        True,
        existing_type=sa.INTEGER(),
        existing_server_default=sa.text("1"),
    )
    _set_nullable(
        "product_projects",
        "ai_order_taking_enabled",
        True,
        existing_type=sa.BOOLEAN(),
        existing_server_default=sa.text("false"),
    )
    _set_nullable(
        "product_projects",
        "show_store_links",
        True,
        existing_type=sa.BOOLEAN(),
        existing_server_default=sa.text("false"),
    )
    _set_nullable(
        "tenant_entitlement_usage",
        "created_at",
        True,
        existing_type=postgresql.TIMESTAMP(),
        existing_server_default=sa.text("now()"),
    )
    _set_nullable(
        "tenant_entitlement_usage",
        "updated_at",
        True,
        existing_type=postgresql.TIMESTAMP(),
        existing_server_default=sa.text("now()"),
    )
    _drop_idx("ix_tenants_auto_provisioned_phone_number_id", "tenants")
    _add_idx("ix_tool_invocation_logs_agent_preset_id", "tool_invocation_logs", ["agent_preset_id"])
    _add_idx("ix_tool_invocation_logs_conversation_id", "tool_invocation_logs", ["conversation_id"])
    _drop_idx("ix_usage_log_orders_tenant_status", "usage_log_orders")
    _drop_idx("uq_usage_log_orders_stripe_invoice_id", "usage_log_orders")
    _add_idx("ix_usage_log_orders_stripe_invoice_id", "usage_log_orders", ["stripe_invoice_id"], unique=True)
    _add_idx("ix_voice_routing_logs_campaign_id", "voice_routing_logs", ["campaign_id"])


def downgrade() -> None:
    # Best-effort reverse; not idempotent (rarely used on production).
    op.drop_index("ix_voice_routing_logs_campaign_id", table_name="voice_routing_logs", if_exists=True)
    op.drop_index("ix_usage_log_orders_stripe_invoice_id", table_name="usage_log_orders", if_exists=True)
    op.create_index(
        "uq_usage_log_orders_stripe_invoice_id",
        "usage_log_orders",
        ["stripe_invoice_id"],
        unique=True,
        if_not_exists=True,
    )
    op.create_index(
        "ix_usage_log_orders_tenant_status",
        "usage_log_orders",
        ["tenant_id", "status"],
        unique=False,
        if_not_exists=True,
    )
