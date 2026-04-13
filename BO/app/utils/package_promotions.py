"""Serialize package promotions and compute live / expired state."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.models.package_promotion import PackagePromotion
from app.utils.billing_period_price import compute_period_prices_snapshot


def utc_now_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def promotion_status(p: PackagePromotion, now: Optional[datetime] = None) -> str:
    """inactive | upcoming | active | expired"""
    if not p.is_active:
        return "inactive"
    now = now or utc_now_naive()
    if p.starts_at > now:
        return "upcoming"
    if p.ends_at < now:
        return "expired"
    return "active"


def is_promotion_live(p: PackagePromotion, now: Optional[datetime] = None) -> bool:
    return promotion_status(p, now) == "active"


def is_promotion_usable(p: PackagePromotion, now: Optional[datetime] = None) -> bool:
    """Active window and redemptions remaining (if capped)."""
    if not is_promotion_live(p, now):
        return False
    cap = p.max_redemptions
    if cap is None:
        return True
    return (p.redemptions_used or 0) < cap


def clamp_percent(raw: Optional[float]) -> Optional[float]:
    if raw is None:
        return None
    return max(0.0, min(100.0, float(raw)))


def compute_effective_prices(
    p: PackagePromotion,
    list_monthly: float,
    list_annually: Optional[float],
) -> Tuple[float, Optional[float]]:
    """
    Sale price: discount_mode amount ($ off list), percent off, or legacy fixed promo_price_*.
    """
    m = float(list_monthly)
    a = float(list_annually) if list_annually is not None else None

    mode = (getattr(p, "discount_mode", None) or "").strip().lower()

    if mode == "amount" and p.discount_amount_monthly is not None:
        m = max(0.0, m - float(p.discount_amount_monthly))
    elif p.discount_amount_monthly is not None and mode != "percent" and p.discount_percent_monthly is None:
        m = max(0.0, m - float(p.discount_amount_monthly))
    else:
        dm = clamp_percent(p.discount_percent_monthly)
        if dm is not None:
            m = m * (1.0 - dm / 100.0)
        elif p.promo_price_monthly is not None:
            m = float(p.promo_price_monthly)

    if a is not None:
        if mode == "amount" and getattr(p, "discount_amount_annually", None) is not None:
            a = max(0.0, a - float(p.discount_amount_annually))
        elif getattr(p, "discount_amount_annually", None) is not None and mode != "percent" and p.discount_percent_annually is None:
            a = max(0.0, a - float(p.discount_amount_annually))
        else:
            da = clamp_percent(p.discount_percent_annually)
            if da is not None:
                a = a * (1.0 - da / 100.0)
            elif p.promo_price_annually is not None:
                a = float(p.promo_price_annually)

    return m, a


def compute_promo_period_sale_prices(
    p: PackagePromotion,
    base_monthly: float,
    billing_period_pricing: Optional[Dict[str, Any]],
) -> Dict[str, float]:
    """Per Stripe period (1,3,9,12): list monthly from package rules, then promo discount applied."""
    bpp = billing_period_pricing if isinstance(billing_period_pricing, dict) else None
    period_list = compute_period_prices_snapshot(float(base_monthly), bpp)
    out: Dict[str, float] = {}
    for k, list_m in period_list.items():
        sale_m, _ = compute_effective_prices(p, float(list_m), None)
        out[k] = round(float(sale_m), 2)
    return out


def promotion_to_dict(p: PackagePromotion, now: Optional[datetime] = None) -> Dict[str, Any]:
    now = now or utc_now_naive()
    cap = p.max_redemptions
    used = p.redemptions_used or 0
    remaining = None if cap is None else max(0, cap - used)
    return {
        "id": str(p.id),
        "name": p.name,
        "description": p.description or None,
        "plan_id": str(p.plan_id),
        "starts_at": p.starts_at.isoformat() if p.starts_at else None,
        "ends_at": p.ends_at.isoformat() if p.ends_at else None,
        "is_active": p.is_active,
        "status": promotion_status(p, now),
        "discount_mode": p.discount_mode,
        "discount_amount_monthly": float(p.discount_amount_monthly) if getattr(p, "discount_amount_monthly", None) is not None else None,
        "discount_amount_annually": float(p.discount_amount_annually) if getattr(p, "discount_amount_annually", None) is not None else None,
        "discount_percent_monthly": float(p.discount_percent_monthly) if p.discount_percent_monthly is not None else None,
        "discount_percent_annually": float(p.discount_percent_annually) if p.discount_percent_annually is not None else None,
        "promo_price_monthly": float(p.promo_price_monthly) if p.promo_price_monthly is not None else None,
        "promo_price_annually": float(p.promo_price_annually) if p.promo_price_annually is not None else None,
        "max_redemptions": cap,
        "redemptions_used": used,
        "redemptions_remaining": remaining,
    }


def load_promotions_by_plan_ids(db: Session, plan_ids: List[Any]) -> Dict[str, List[PackagePromotion]]:
    if not plan_ids:
        return {}
    rows = (
        db.query(PackagePromotion)
        .filter(PackagePromotion.plan_id.in_(plan_ids))
        .order_by(PackagePromotion.starts_at.desc())
        .all()
    )
    out: Dict[str, List[PackagePromotion]] = {}
    for r in rows:
        key = str(r.plan_id)
        out.setdefault(key, []).append(r)
    return out
