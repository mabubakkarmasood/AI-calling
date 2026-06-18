"""Admin-configurable voice billing rules."""
from app.utils.voice_billing_rules import (
    compute_customer_block_price_usd,
    compute_minimum_customer_charge_usd,
    compute_twilio_block_cost_usd,
    parse_voice_billing_rules,
)


def test_parse_defaults_on_missing():
    r = parse_voice_billing_rules(None)
    assert r.min_billable_sec == 60
    assert r.billing_block_sec == 60
    assert r.twilio_min_cost_usd == 0.0
    assert r.markup_multiplier == 1.0
    assert r.customer_block_price_usd == 0.0


def test_parse_clamps_invalid_values():
    r = parse_voice_billing_rules({"min_billable_sec": 0, "billing_block_sec": 99999})
    assert r.min_billable_sec == 1
    assert r.billing_block_sec == 3600


def test_parse_price_fields_with_markup():
    r = parse_voice_billing_rules(
        {
            "min_billable_sec": 14,
            "billing_block_sec": 60,
            "twilio_min_cost_usd": 0.0014,
            "markup_multiplier": 167.0,
        }
    )
    assert r.twilio_min_cost_usd == 0.0014
    assert r.markup_multiplier == 167.0
    twilio_block = compute_twilio_block_cost_usd(0.0014, 14, 60)
    assert abs(twilio_block - (0.0014 * 60 / 14)) < 1e-9
    assert abs(r.customer_block_price_usd - twilio_block * 167.0) < 1e-6
    assert abs(r.minimum_customer_charge_usd() - (0.0014 * 167.0)) < 1e-6


def test_infer_markup_from_legacy_customer_price():
    r = parse_voice_billing_rules(
        {
            "min_billable_sec": 14,
            "billing_block_sec": 60,
            "twilio_min_cost_usd": 0.0014,
            "customer_block_price_usd": 1.0,
        }
    )
    twilio_block = compute_twilio_block_cost_usd(0.0014, 14, 60)
    assert abs(r.markup_multiplier - (1.0 / twilio_block)) < 1e-3
    assert abs(r.customer_block_price_usd - 1.0) < 1e-6


def test_compute_minimum_customer_charge_usd():
    assert abs(compute_minimum_customer_charge_usd(1.0, 13, 60) - (1.0 * 13 / 60)) < 1e-9
    assert abs(compute_minimum_customer_charge_usd(2.0, 14, 30) - (2.0 * 14 / 30)) < 1e-9


def test_compute_customer_block_price_usd():
    assert abs(compute_customer_block_price_usd(0.0014, 14, 60, 2) - (0.0014 * 60 / 14 * 2)) < 1e-6
    assert abs(compute_customer_block_price_usd(0.0014, 14, 60, 167) - (0.0014 * 60 / 14 * 167)) < 1e-6
