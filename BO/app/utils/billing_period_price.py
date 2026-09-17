"""Resolve per-billing-period monthly price from optional plan JSON."""
from __future__ import annotations

from typing import Any, Dict, Optional, Tuple

# Legacy default when callers do not pass explicit months (e.g. unit tests).
_FALLBACK_VALID_MONTHS = (1, 3, 9, 12)


def effective_monthly_for_period(
    base_monthly: float,
    period_months: int,
    pricing: Optional[Dict[str, Any]],
    valid_months: Tuple[int, ...] = _FALLBACK_VALID_MONTHS,
) -> float:
    """
    `pricing` shape (keys match valid_months as strings, e.g. "1","3","9"):
      - {"mode": "price", "price_per_month": 50}
      - {"mode": "discount", "discount_type": "fixed"|"percent", "value": 10}
    Missing key -> use base_monthly.
    """
    if period_months not in valid_months:
        period_months = 1
    if not pricing:
        return float(base_monthly)
    entry = pricing.get(str(period_months))
    if not entry or not isinstance(entry, dict):
        return float(base_monthly)
    b = float(base_monthly)
    mode = entry.get("mode") or "base"
    if mode == "price" and entry.get("price_per_month") is not None:
        return max(0.0, float(entry["price_per_month"]))
    if mode == "discount":
        dt = entry.get("discount_type")
        v = float(entry.get("value") or 0)
        if dt == "fixed":
            return max(0.0, b - v)
        if dt == "percent":
            return b * (1 - min(100.0, max(0.0, v)) / 100.0)
    return b


def compute_period_prices_snapshot(
    base_monthly: float,
    pricing: Optional[Dict[str, Any]],
    valid_months: Tuple[int, ...] = _FALLBACK_VALID_MONTHS,
) -> Dict[str, float]:
    out: Dict[str, float] = {}
    for m in valid_months:
        out[str(m)] = round(effective_monthly_for_period(base_monthly, m, pricing, valid_months), 2)
    return out
