"""Package promotion matching and checkout resolution."""
from datetime import datetime, timedelta
from unittest.mock import MagicMock
from uuid import uuid4

from app.models.package_promotion import PackagePromotion
from app.utils.package_promotions import (
    normalize_promo_token,
    promotion_matches_entered_code,
    package_promotion_block_reason,
    resolve_checkout_package_promotion,
    utc_now_naive,
)


def _promo(
    *,
    name="test101pro",
    description="test101",
    is_active=True,
    starts_at=None,
    ends_at=None,
    max_redemptions=None,
    redemptions_used=0,
    period_discounts=None,
):
    now = utc_now_naive()
    p = PackagePromotion(
        id=uuid4(),
        plan_id=uuid4(),
        name=name,
        description=description,
        is_active=is_active,
        starts_at=starts_at or (now - timedelta(days=1)),
        ends_at=ends_at or (now + timedelta(days=30)),
        max_redemptions=max_redemptions,
        redemptions_used=redemptions_used,
        period_discounts=period_discounts or {"1": {"mode": "percent", "value": 12}},
    )
    return p


def test_normalize_promo_token_strips_case_and_spaces():
    assert normalize_promo_token("  Test 101 Pro ") == "test101pro"


def test_promotion_matches_name_or_description():
    p = _promo(name="test101pro", description="test101")
    assert promotion_matches_entered_code(p, "test101pro") is True
    assert promotion_matches_entered_code(p, "Test 101") is True
    assert promotion_matches_entered_code(p, "wrong") is False


def test_package_promotion_block_reason_max_redemptions():
    p = _promo(max_redemptions=1, redemptions_used=1)
    plan_row = MagicMock()
    plan_row.id = p.plan_id
    db = MagicMock()
    db.query.return_value.filter.return_value.order_by.return_value.all.return_value = [p]
    msg = package_promotion_block_reason(db, "test101pro", plan_row=plan_row)
    assert msg is not None
    assert "maximum redemptions" in msg


def test_resolve_checkout_attaches_catalog_sale_promo_without_typed_code():
    p = _promo()
    plan_row = MagicMock()
    plan_row.id = p.plan_id
    db = MagicMock()
    db.query.return_value.filter.return_value.order_by.return_value.all.return_value = [p]

    plan_data = {
        "period_list_prices": {"1": 210.0},
        "period_prices": {"1": 184.8},
        "price_monthly": 184.8,
    }
    applied, promo_id = resolve_checkout_package_promotion(
        db,
        plan_row,
        plan_data,
        1,
        210.0,
        184.8,
        184.8,
        raw_promo="",
        explicit_id="",
    )
    assert applied is p
    assert promo_id == str(p.id)


def test_resolve_checkout_prefers_typed_description_over_catalog():
    p = _promo(name="test101pro", description="test101")
    plan_row = MagicMock()
    plan_row.id = p.plan_id
    db = MagicMock()
    db.query.return_value.filter.return_value.order_by.return_value.all.return_value = [p]

    applied, promo_id = resolve_checkout_package_promotion(
        db,
        plan_row,
        {"period_list_prices": {"1": 210.0}, "period_prices": {"1": 184.8}},
        1,
        210.0,
        184.8,
        184.8,
        raw_promo="test101",
        explicit_id="",
    )
    assert applied is p
    assert promo_id == str(p.id)
