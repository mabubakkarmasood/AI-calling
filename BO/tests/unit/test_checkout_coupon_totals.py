"""Checkout coupon applies to post-promo term total."""
from types import SimpleNamespace

from app.utils.checkout_coupon import (
    apply_admin_coupon_to_post_promo_cycle_total,
    effective_monthly_after_admin_coupon_on_promo_total,
)


def _coupon(discount_type: str, discount_value: float):
    return SimpleNamespace(discount_type=discount_type, discount_value=discount_value)


def test_percent_coupon_off_post_promo_cycle_total():
    """$100/mo × 3 with sale $90/mo -> $270; 10% coupon -> $243 total ($81/mo)."""
    coupon = _coupon("percent", 10)
    post_promo = 90.0 * 3
    final_cycle = apply_admin_coupon_to_post_promo_cycle_total(coupon, post_promo, 3)
    assert final_cycle == 243.0

    eff_mo, _savings_pm, savings_cycle = effective_monthly_after_admin_coupon_on_promo_total(
        coupon, list_m=100.0, sale_m=90.0, months=3
    )
    assert savings_cycle == 27.0
    assert eff_mo == 81.0


def test_fixed_coupon_off_invoice_total_once():
    """Fixed $25 off applies once to term total, not $25 × months."""
    coupon = _coupon("fixed", 25)
    post_promo = 270.0
    final_cycle = apply_admin_coupon_to_post_promo_cycle_total(coupon, post_promo, 3)
    assert final_cycle == 245.0

    eff_mo, _, savings_cycle = effective_monthly_after_admin_coupon_on_promo_total(
        coupon, list_m=100.0, sale_m=90.0, months=3
    )
    assert savings_cycle == 25.0
    assert round(eff_mo, 4) == round(245.0 / 3, 4)
