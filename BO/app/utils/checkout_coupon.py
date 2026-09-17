"""Admin coupon math for checkout - applied to post-promo term totals."""


def apply_admin_coupon_to_post_promo_cycle_total(
    coupon,
    post_promo_cycle_total: float,
    billing_period_months: int,
) -> float:
    """
    Apply admin coupon to the invoice total *after* package promotion (sale × months).
    - Percent: off that total (e.g. 10% off $270 -> $243).
    - Fixed: subtract discount_value once from the term total.
    """
    if coupon is None or coupon.discount_value is None:
        return float(post_promo_cycle_total)
    dv = float(coupon.discount_value)
    dt = (coupon.discount_type or "percent").strip().lower()
    total = float(post_promo_cycle_total)
    if dt in ("percent", "percentage", "pct"):
        return float(total * (1 - max(0.0, min(100.0, dv)) / 100.0))
    return float(max(0.0, total - dv))


def effective_monthly_after_admin_coupon_on_promo_total(
    coupon,
    list_m: float,
    sale_m: float,
    months: int,
) -> tuple[float, float, float]:
    """Returns (effective_monthly, coupon_savings_per_month, coupon_savings_off_cycle_total)."""
    months_i = max(1, int(months))
    post_promo_cycle = float(sale_m) * months_i
    cycle_final = apply_admin_coupon_to_post_promo_cycle_total(coupon, post_promo_cycle, months_i)
    eff = cycle_final / float(months_i)
    savings_cycle = float(post_promo_cycle - cycle_final)
    per_mo = savings_cycle / float(months_i)
    return float(eff), float(per_mo), float(savings_cycle)
