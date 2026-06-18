"""Registry parity and voice split smoke tests."""
from uuid import uuid4

from app.services.feature_usage_catalog import CATALOG_FEATURE_KEYS, FEATURE_USAGE_REGISTRY


def test_registry_covers_full_catalog():
    assert len(FEATURE_USAGE_REGISTRY) == len(CATALOG_FEATURE_KEYS)
    for key in CATALOG_FEATURE_KEYS:
        assert key in FEATURE_USAGE_REGISTRY, f"missing registry entry for {key}"


def test_voice_keys_are_distinct_measure_types():
    ob = FEATURE_USAGE_REGISTRY["outbound_calling"]
    ib = FEATURE_USAGE_REGISTRY["inbound_calling"]
    ivr = FEATURE_USAGE_REGISTRY["ivr_mode"]
    assert ob.measure_type != ib.measure_type
    assert ivr.measure_type.value == "voice_ivr"


def test_campaigns_use_orm_not_voice():
    assert FEATURE_USAGE_REGISTRY["campaigns"].orm_table == "campaigns"
    assert FEATURE_USAGE_REGISTRY["lead_management"].orm_table == "leads"


def test_json_counter_features():
    for key in ("whatsapp", "bulk_email", "csv_import", "ecommerce_orders"):
        assert FEATURE_USAGE_REGISTRY[key].measure_type.value == "json_counter"


def test_boolean_and_not_tracked_features():
    assert FEATURE_USAGE_REGISTRY["white_label"].measure_type.value == "boolean"
    assert FEATURE_USAGE_REGISTRY["campaign_scheduling"].measure_type.value == "not_tracked"
    assert FEATURE_USAGE_REGISTRY["custom_voice_preset"].measure_type.value == "not_tracked"


def test_agent_modules_use_per_preset_tokens():
    for key in (
        "agent_marketing_pro",
        "agent_cold_caller",
        "agent_warm_outreach",
        "agent_consultant",
        "agent_sales_ace",
        "agent_executive",
        "agent_customer_support",
        "agent_ecommerce_order_taker",
    ):
        spec = FEATURE_USAGE_REGISTRY[key]
        assert spec.measure_type.value == "tokens"
        assert spec.limit_unit == "tokens"
        assert spec.category == "AI Agents"


def test_integration_providers_wired():
    assert FEATURE_USAGE_REGISTRY["crm_zoho"].integration_provider == "zoho"
    assert FEATURE_USAGE_REGISTRY["google_sheets"].integration_provider == "google_sheets"
