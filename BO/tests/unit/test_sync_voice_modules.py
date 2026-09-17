"""Sync voice module rows when Config -> Twilio is saved."""
from types import SimpleNamespace

from app.utils.provider_pricing import parse_provider_pricing
from app.utils.sync_voice_modules import (
    _ensure_billing_options,
    _voice_rules_from_twilio,
)


def test_voice_rules_from_twilio_60_60():
    rules = _voice_rules_from_twilio(0.014, 0.019, 60, 60)
    assert rules["min_billable_sec"] == 60
    assert abs(rules["twilio_min_cost_usd"] - 0.014) < 1e-9
    assert abs(rules["customer_block_price_usd"] - 0.019) < 1e-9


def test_ensure_billing_options_updates_per_minute_only():
    row = SimpleNamespace(
        price_unit="per_call",
        base_price_usd=0.2,
        individual_price_usd=0.0,
        data_limit_default=None,
        data_limit_unit=None,
    )
    extra = {
        "billing_options": [
            {"id": "outbound_calling:per_call", "unit": "per_call", "price_usd": 1.0, "enabled": True},
            {"id": "outbound_calling:per_minute", "unit": "per_minute", "price_usd": 0.2, "enabled": True},
            {"id": "outbound_calling:per_month", "unit": "per_month", "price_usd": 300.0, "enabled": True},
        ]
    }
    opts = _ensure_billing_options(extra, "outbound_calling", row, 0.019)
    by_unit = {o["unit"]: o for o in opts}
    assert abs(by_unit["per_minute"]["price_usd"] - 0.019) < 1e-9
    assert abs(by_unit["per_call"]["price_usd"] - 1.0) < 1e-9


def test_ensure_messaging_billing_options_updates_per_unit():
    row = SimpleNamespace(
        price_unit="per_unit",
        base_price_usd=0.01,
        individual_price_usd=0.0,
        data_limit_default=None,
        data_limit_unit=None,
    )
    extra = {
        "billing_options": [
            {"id": "bulk_email:per_unit", "unit": "per_unit", "price_usd": 0.01, "enabled": True},
            {"id": "bulk_email:per_month", "unit": "per_month", "price_usd": 50.0, "enabled": True},
        ]
    }
    from app.utils.sync_voice_modules import _ensure_messaging_billing_options

    opts = _ensure_messaging_billing_options(
        extra,
        "bulk_email",
        row,
        0.002,
        units=("per_unit", "per_month", "flat"),
        per_unit_key="per_unit",
    )
    by_unit = {o["unit"]: o for o in opts}
    assert abs(by_unit["per_unit"]["price_usd"] - 0.002) < 1e-9
    assert abs(by_unit["per_month"]["price_usd"] - 50.0) < 1e-9
