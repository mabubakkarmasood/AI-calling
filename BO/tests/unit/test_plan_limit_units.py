"""Builder line limit units (calls vs minutes)."""
from app.utils.plan_limits import (
    feature_limit_unit,
    is_minute_metered_voice,
    merge_feature_limits_from_builder,
)


def test_per_minute_builder_line_uses_minutes_unit():
    plan = {
        "builder_line_items": [
            {
                "feature_key": "outbound_calling",
                "data_limit": 1,
                "price_unit": "per_minute",
                "data_limit_unit": "minutes",
            }
        ],
        "feature_limits": {},
    }
    fl = merge_feature_limits_from_builder(plan["builder_line_items"], plan["feature_limits"])
    assert fl["outbound_calling"]["unit"] == "minutes"
    assert is_minute_metered_voice({**plan, "feature_limits": fl}, "outbound_calling")


def test_per_call_builder_line_uses_calls_unit():
    plan = {
        "builder_line_items": [
            {"feature_key": "outbound_calling", "data_limit": 10, "price_unit": "per_call"},
        ],
        "feature_limits": {},
    }
    fl = merge_feature_limits_from_builder(plan["builder_line_items"], plan["feature_limits"])
    assert fl["outbound_calling"]["unit"] == "calls"
    assert not is_minute_metered_voice({**plan, "feature_limits": fl}, "outbound_calling")


def test_feature_limits_minutes_without_builder_unit_field():
    plan = {
        "builder_line_items": [
            {"feature_key": "outbound_calling", "data_limit": 1, "price_unit": "per_minute"},
        ],
        "feature_limits": {"outbound_calling": {"value": 1, "unit": "minutes"}},
    }
    assert feature_limit_unit(plan, "outbound_calling") == "minutes"


def test_knowledge_base_per_document_uses_documents_unit():
    plan = {
        "builder_line_items": [
            {
                "feature_key": "knowledge_base_calling",
                "data_limit": 1,
                "price_unit": "per_unit",
                "data_limit_unit": "documents",
            }
        ],
        "feature_limits": {},
    }
    fl = merge_feature_limits_from_builder(plan["builder_line_items"], plan["feature_limits"])
    assert fl["knowledge_base_calling"]["unit"] == "documents"
    assert feature_limit_unit(plan, "knowledge_base_calling") == "documents"
