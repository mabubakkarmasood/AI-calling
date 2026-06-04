"""Unit tests for settlement package usage estimate helpers."""
from app.services.settlement_usage_estimate import (
    _normalize_limit_unit,
    _usd_to_cents,
    remaining_amount_cents_from_frozen_base,
)


def test_usd_to_cents():
    assert _usd_to_cents(24.0) == 2400
    assert _usd_to_cents(0.03) == 3


def test_normalize_limit_unit():
    assert _normalize_limit_unit("MIN", "calls") == "minutes"
    assert _normalize_limit_unit("calls", "minutes") == "calls"
    assert _normalize_limit_unit(None, "calls") == "calls"


def test_remaining_per_unit_base():
    cents, base, _ = remaining_amount_cents_from_frozen_base(
        {"price_unit": "per_call", "base_price_usd": 1.15},
        unused_units=19.0,
        allocated=19,
    )
    assert base == 1.15
    assert cents == _usd_to_cents(19 * 1.15)


def test_remaining_prorated_flat_base():
    cents, base, basis = remaining_amount_cents_from_frozen_base(
        {"price_unit": "flat", "base_price_usd": 100.0},
        unused_units=60.0,
        allocated=100,
    )
    assert base == 100.0
    assert basis == "prorated_frozen_base_by_unused_share"
    assert cents == 6000


def test_remaining_no_base():
    cents, base, _ = remaining_amount_cents_from_frozen_base(
        {"price_unit": "flat", "base_price_usd": 0},
        unused_units=10.0,
        allocated=10,
    )
    assert cents is None and base is None
