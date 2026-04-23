"""Serialize package promotions and compute live / expired state."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.package_promotion import PackagePromotion
from app.utils.billing_period_price import compute_period_prices_snapshot

_FALLBACK_SNAPSHOT_MONTHS = (1, 3, 9, 12)


def utc_now_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def promotion_status(p: PackagePromotion, now: Optional[datetime] = None) -> str:
    """inactive | upcoming | active | expired"""
    if not p.is_active:
        return "inactive"
    now = now or utc_now_naive()
    # Avoid TypeError if legacy rows have null window bounds
    if p.starts_at is not None and p.starts_at > now:
        return "upcoming"
    if p.ends_at is not None and p.ends_at < now:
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


def apply_period_discount_rule(list_m: float, mode: str, value: float) -> float:
    """Apply percent or fixed $ off to a list monthly price for one billing length."""
    list_m = float(list_m)
    m = (mode or "").strip().lower()
    if m == "amount":
        return max(0.0, list_m - max(0.0, float(value)))
    pct = clamp_percent(float(value))
    if pct is None:
        return list_m
    return list_m * (1.0 - pct / 100.0)


def compute_effective_prices_for_list_price(
    p: PackagePromotion,
    list_m: float,
    period_key: Optional[str] = None,
) -> float:
    """
    Effective sale $/mo for a given list price.
    If period_discounts is set (per-length promo): only listed keys get a discount; missing keys = list price.
    Otherwise legacy flat discount_* on list_m.
    """
    pd = getattr(p, "period_discounts", None)
    if isinstance(pd, dict) and pd and period_key is not None:
        sk = str(period_key)
        if sk not in pd:
            return float(list_m)
        rule = pd.get(sk)
        if isinstance(rule, dict):
            mode = (rule.get("mode") or "").strip().lower()
            v = rule.get("value")
            if mode in ("percent", "amount") and v is not None:
                try:
                    return apply_period_discount_rule(float(list_m), mode, float(v))
                except (TypeError, ValueError):
                    pass
        return float(list_m)
    m, _ = compute_effective_prices(p, float(list_m), None)
    return float(m)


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
    valid_months: Tuple[int, ...] = _FALLBACK_SNAPSHOT_MONTHS,
) -> Dict[str, float]:
    """Per Stripe period: list monthly from package rules, then promo discount applied."""
    bpp = billing_period_pricing if isinstance(billing_period_pricing, dict) else None
    period_list = compute_period_prices_snapshot(float(base_monthly), bpp, valid_months)
    out: Dict[str, float] = {}
    for k, list_m in period_list.items():
        sale_m = compute_effective_prices_for_list_price(p, float(list_m), k)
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
        "period_discounts": getattr(p, "period_discounts", None) if isinstance(getattr(p, "period_discounts", None), dict) else None,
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


def package_promotion_by_explicit_id(db: Session, plan_row: Any, explicit_id: str) -> Optional[PackagePromotion]:
    """Return row if UUID belongs to this plan and the promotion is usable."""
    if not plan_row or not (explicit_id or "").strip():
        return None
    try:
        uid = UUID(str(explicit_id).strip())
    except (ValueError, TypeError, AttributeError):
        return None
    pr = db.query(PackagePromotion).filter(PackagePromotion.id == uid).first()
    if not pr or pr.plan_id != plan_row.id or not getattr(pr, "is_active", False):
        return None
    if not is_promotion_usable(pr, utc_now_naive()):
        return None
    return pr


def infer_package_promotion_for_target_monthly(
    db: Session,
    plan_row: Any,
    interval_count: int,
    list_row: float,
    sale_row_cap: float,
    target_monthly: float,
) -> Optional[PackagePromotion]:
    """
    Find an active package promotion whose effective $/mo (capped by sale_row_cap) matches target_monthly.
    Used to attach promotion_id to Stripe metadata when the customer did not type the promotion name.
    """
    if not plan_row:
        return None
    try:
        list_f = float(list_row)
        sale_cap = float(sale_row_cap)
        target = float(target_monthly)
    except (TypeError, ValueError):
        return None
    if abs(sale_cap - list_f) < 1e-4 and abs(target - list_f) < 1e-4:
        return None
    now = utc_now_naive()
    sk = str(max(1, int(interval_count)))
    promos = (
        db.query(PackagePromotion)
        .filter(PackagePromotion.plan_id == plan_row.id, PackagePromotion.is_active == True)
        .order_by(PackagePromotion.starts_at.desc())
        .all()
    )
    for pr in promos:
        if not is_promotion_usable(pr, now):
            continue
        try:
            cand = float(compute_effective_prices_for_list_price(pr, list_f, sk))
        except Exception:
            continue
        eff_final = min(cand, sale_cap)
        if abs(eff_final - target) <= 0.02:
            return pr
    return None
