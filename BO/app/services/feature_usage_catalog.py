"""
Canonical catalog of platform features for usage metering.
Keys must match frontend FEATURES_CATALOG (AdminPackages.tsx).
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Dict, FrozenSet, Tuple


class MeasureType(str, Enum):
    ORM_CREATE_COUNT = "orm_create_count"
    JSON_COUNTER = "json_counter"
    VOICE_OUTBOUND = "voice_outbound"
    VOICE_INBOUND = "voice_inbound"
    VOICE_IVR = "voice_ivr"
    CALLS_TABLE = "calls_table"
    DOCUMENTS = "documents"
    TOKENS = "tokens"
    INTEGRATION_EVENTS = "integration_events"
    PRODUCT_COUNT = "product_count"
    BOOLEAN = "boolean"
    NOT_TRACKED = "not_tracked"


# Default limit unit labels when builder line has no unit
FEATURE_LIMIT_UNITS: Dict[str, str] = {
    "outbound_calling": "calls",
    "inbound_calling": "calls",
    "ivr_mode": "calls",
    "call_recording": "calls",
    "ai_notes": "minutes",
    "campaigns": "campaigns",
    "follow_up_calls": "calls",
    "campaign_scheduling": "campaigns",
    "custom_agent_prompt": "campaigns",
    "lead_management": "leads",
    "lists": "lists",
    "csv_import": "imports",
    "lead_followup_page": "leads",
    "knowledge_base_calling": "documents",
    "knowledge_base_chat": "documents",
    "knowledge_base_ecommerce": "documents",
    "google_sheets": "syncs",
    "google_calendar": "bookings",
    "gmail": "emails",
    "crm_zoho": "syncs",
    "crm_salesforce": "syncs",
    "crm_hubspot": "syncs",
    "crm_brevo": "syncs",
    "crm_apollo": "imports",
    "whatsapp": "messages",
    "bulk_email": "emails",
    "products_catalog": "products",
    "ecommerce_orders": "orders",
    "chat_projects": "projects",
    "product_projects": "catalogs",
    "embed_chat_widget": "tokens",
    "dedicated_phone_number": "numbers",
    "custom_voice_preset": "presets",
    "white_label": "brands",
    "agent_marketing_pro": "tokens",
    "agent_cold_caller": "tokens",
    "agent_warm_outreach": "tokens",
    "agent_consultant": "tokens",
    "agent_sales_ace": "tokens",
    "agent_executive": "tokens",
    "agent_customer_support": "tokens",
    "agent_ecommerce_order_taker": "tokens",
}

PRICE_UNITS = frozenset({"flat", "per_call", "per_minute", "per_month", "per_unit"})


@dataclass(frozen=True)
class FeatureUsageSpec:
    key: str
    category: str
    measure_type: MeasureType
    limit_unit: str
    orm_table: str | None = None  # campaigns | leads | lists | products
    integration_provider: str | None = None  # crm/google filter
    calls_table_mode: str | None = None  # minutes_outbound | minutes_inbound | follow_up_outbound | with_recording | with_ai_notes


def _specs() -> Tuple[FeatureUsageSpec, ...]:
    u = FEATURE_LIMIT_UNITS
    return (
        # Calling
        FeatureUsageSpec("outbound_calling", "Calling", MeasureType.VOICE_OUTBOUND, u["outbound_calling"]),
        FeatureUsageSpec("inbound_calling", "Calling", MeasureType.VOICE_INBOUND, u["inbound_calling"]),
        FeatureUsageSpec("ivr_mode", "Calling", MeasureType.VOICE_IVR, u["ivr_mode"]),
        FeatureUsageSpec(
            "call_recording", "Calling", MeasureType.CALLS_TABLE, u["call_recording"], calls_table_mode="with_recording"
        ),
        FeatureUsageSpec(
            "ai_notes", "Calling", MeasureType.CALLS_TABLE, u["ai_notes"], calls_table_mode="with_ai_notes"
        ),
        # Campaigns
        FeatureUsageSpec("campaigns", "Campaigns", MeasureType.ORM_CREATE_COUNT, u["campaigns"], orm_table="campaigns"),
        FeatureUsageSpec(
            "follow_up_calls",
            "Campaigns",
            MeasureType.CALLS_TABLE,
            u["follow_up_calls"],
            calls_table_mode="follow_up_outbound",
        ),
        FeatureUsageSpec("campaign_scheduling", "Campaigns", MeasureType.NOT_TRACKED, u["campaign_scheduling"]),
        FeatureUsageSpec("custom_agent_prompt", "Campaigns", MeasureType.NOT_TRACKED, u["custom_agent_prompt"]),
        # Leads & Lists
        FeatureUsageSpec("lead_management", "Leads & Lists", MeasureType.ORM_CREATE_COUNT, u["lead_management"], orm_table="leads"),
        FeatureUsageSpec("lists", "Leads & Lists", MeasureType.ORM_CREATE_COUNT, u["lists"], orm_table="lists"),
        FeatureUsageSpec("csv_import", "Leads & Lists", MeasureType.JSON_COUNTER, u["csv_import"]),
        FeatureUsageSpec("lead_followup_page", "Leads & Lists", MeasureType.NOT_TRACKED, u["lead_followup_page"]),
        # Knowledge Base
        FeatureUsageSpec("knowledge_base_calling", "Knowledge Base", MeasureType.DOCUMENTS, "documents"),
        FeatureUsageSpec("knowledge_base_ecommerce", "Knowledge Base", MeasureType.DOCUMENTS, "documents"),
        # Google
        FeatureUsageSpec("google_sheets", "Google Integrations", MeasureType.INTEGRATION_EVENTS, u["google_sheets"], integration_provider="google_sheets"),
        FeatureUsageSpec("google_calendar", "Google Integrations", MeasureType.INTEGRATION_EVENTS, u["google_calendar"], integration_provider="google_calendar"),
        FeatureUsageSpec("gmail", "Google Integrations", MeasureType.INTEGRATION_EVENTS, u["gmail"], integration_provider="gmail"),
        # CRM
        FeatureUsageSpec("crm_zoho", "CRM Integrations", MeasureType.INTEGRATION_EVENTS, u["crm_zoho"], integration_provider="zoho"),
        FeatureUsageSpec("crm_salesforce", "CRM Integrations", MeasureType.INTEGRATION_EVENTS, u["crm_salesforce"], integration_provider="salesforce"),
        FeatureUsageSpec("crm_hubspot", "CRM Integrations", MeasureType.INTEGRATION_EVENTS, u["crm_hubspot"], integration_provider="hubspot"),
        FeatureUsageSpec("crm_brevo", "CRM Integrations", MeasureType.INTEGRATION_EVENTS, u["crm_brevo"], integration_provider="brevo"),
        FeatureUsageSpec("crm_apollo", "CRM Integrations", MeasureType.INTEGRATION_EVENTS, u["crm_apollo"], integration_provider="apollo"),
        # Email
        FeatureUsageSpec("bulk_email", "Email", MeasureType.JSON_COUNTER, u["bulk_email"]),
        # Chat
        FeatureUsageSpec("chat_projects", "Chat", MeasureType.ORM_CREATE_COUNT, u["chat_projects"], orm_table="chat_projects"),
        FeatureUsageSpec("embed_chat_widget", "Chat", MeasureType.TOKENS, u["embed_chat_widget"]),
        FeatureUsageSpec("knowledge_base_chat", "Chat", MeasureType.DOCUMENTS, u["knowledge_base_chat"]),
        FeatureUsageSpec("product_projects", "Chat", MeasureType.ORM_CREATE_COUNT, u["product_projects"], orm_table="product_projects"),
        FeatureUsageSpec("products_catalog", "Chat", MeasureType.PRODUCT_COUNT, u["products_catalog"], orm_table="products"),
        # Phone & Advanced
        FeatureUsageSpec("dedicated_phone_number", "Phone", MeasureType.BOOLEAN, u["dedicated_phone_number"]),
        FeatureUsageSpec("custom_voice_preset", "Advanced", MeasureType.NOT_TRACKED, u["custom_voice_preset"]),
        FeatureUsageSpec("white_label", "Advanced", MeasureType.BOOLEAN, u["white_label"]),
        # AI Agents (per-preset token metering)
        FeatureUsageSpec("agent_marketing_pro", "AI Agents", MeasureType.TOKENS, u["agent_marketing_pro"]),
        FeatureUsageSpec("agent_cold_caller", "AI Agents", MeasureType.TOKENS, u["agent_cold_caller"]),
        FeatureUsageSpec("agent_warm_outreach", "AI Agents", MeasureType.TOKENS, u["agent_warm_outreach"]),
        FeatureUsageSpec("agent_consultant", "AI Agents", MeasureType.TOKENS, u["agent_consultant"]),
        FeatureUsageSpec("agent_sales_ace", "AI Agents", MeasureType.TOKENS, u["agent_sales_ace"]),
        FeatureUsageSpec("agent_executive", "AI Agents", MeasureType.TOKENS, u["agent_executive"]),
        FeatureUsageSpec("agent_customer_support", "AI Agents", MeasureType.TOKENS, u["agent_customer_support"]),
        FeatureUsageSpec("agent_ecommerce_order_taker", "AI Agents", MeasureType.TOKENS, u["agent_ecommerce_order_taker"]),
    )


FEATURE_USAGE_REGISTRY: Dict[str, FeatureUsageSpec] = {s.key: s for s in _specs()}

CATALOG_FEATURE_KEYS: FrozenSet[str] = frozenset(FEATURE_USAGE_REGISTRY.keys())


def assert_catalog_parity(extra_allowed: FrozenSet[str] | None = None) -> None:
    """Raise if registry is missing keys (for tests)."""
    allowed = extra_allowed or frozenset()
    missing = allowed - CATALOG_FEATURE_KEYS
    if missing:
        raise AssertionError(f"Registry missing keys: {sorted(missing)}")
