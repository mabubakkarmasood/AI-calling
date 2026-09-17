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


def normalize_promo_token(value: Optional[str]) -> str:
    """Case/space-insensitive token for matching promotion name or description at checkout."""
    return (value or "").strip().lower().replace(" ", "")


def promotion_matches_entered_code(p: PackagePromotion, code: str) -> bool:
    """True when customer-entered text matches promotion name or description."""
    needle = normalize_promo_token(code)
    if not needle:
        return False
    if normalize_promo_token(p.name) == needle:
        return True
    desc = (p.description or "").strip()
    return bool(desc) and normalize_promo_token(desc) == needle


def primary_usable_promotion(
    promos: List[PackagePromotion],
    now: Optional[datetime] = None,
) -> Optional[PackagePromotion]:
    """First usable promotion - same order as catalog pricing in GET /billing/plans."""
    now = now or utc_now_naive()
    for pr in promos:
        if is_promotion_usable(pr, now):
            return pr
    return None


def package_promotion_block_reason(
    db: Session,
    promo_code: str,
    *,
    plan_row: Any,
    billing_period_months: Optional[int] = None,
) -> Optional[str]:
    """
    When a package promotion exists for this plan but cannot be used, return a specific message.
    Used by POST /billing/validate-promo (before generic 'invalid').
    """
    if not plan_row or not (promo_code or "").strip():
        return None
    raw = (promo_code or "").strip()
    promos = (
        db.query(PackagePromotion)
        .filter(PackagePromotion.plan_id == plan_row.id)
        .order_by(PackagePromotion.starts_at.desc())
        .all()
    )
    matched = [p for p in promos if promotion_matches_entered_code(p, raw)]
    if not matched:
        return None
    now = utc_now_naive()
    for pr in matched:
        if pr.is_active is False:
            return f'Promotion "{pr.name}" is disabled in admin.'
        st = promotion_status(pr, now)
        if st == "upcoming":
            start = pr.starts_at.isoformat() if pr.starts_at else "its start date"
            return f'Promotion "{pr.name}" is not active yet (starts {start}).'
        if st == "expired":
            return f'Promotion "{pr.name}" has expired.'
        cap = pr.max_redemptions
        if cap is not None and (pr.redemptions_used or 0) >= cap:
            return f'Promotion "{pr.name}" has reached its maximum uses ({cap}).'
        if billing_period_months is not None:
            pd = getattr(pr, "period_discounts", None)
            if isinstance(pd, dict) and pd:
                sk = str(max(1, int(billing_period_months)))
                if sk not in pd:
                    return (
                        f'Promotion "{pr.name}" does not include a discount for '
                        f"{billing_period_months}-month billing."
                    )
        return None
    return f'Promotion "{matched[0].name}" cannot be used right now.'


def resolve_checkout_package_promotion(
    db: Session,
    plan_row: Any,
    plan_data: Optional[dict],
    interval_count: int,
    list_row: float,
    sale_row: float,
    price_monthly: float,
    *,
    raw_promo: str = "",
    explicit_id: str = "",
) -> Tuple[Optional[PackagePromotion], str]:
    """
    Resolve package promotion for Stripe checkout metadata + redemption counting.

    Order: explicit UUID -> typed name/description -> catalog sale promo (sale < list) -> price infer.
    """
    if not plan_row:
        return None, ""

    now = utc_now_naive()
    promos = (
        db.query(PackagePromotion)
        .filter(PackagePromotion.plan_id == plan_row.id, PackagePromotion.is_active == True)
        .order_by(PackagePromotion.starts_at.desc())
        .all()
    )

    ex = (explicit_id or "").strip()
    if ex:
        pr = package_promotion_by_explicit_id(db, plan_row, ex)
        if pr:
            return pr, str(pr.id)

    raw = (raw_promo or "").strip()
    if raw:
        for pr in promos:
            if not is_promotion_usable(pr, now):
                continue
            if promotion_matches_entered_code(pr, raw):
                return pr, str(pr.id)

    try:
        list_f = float(list_row)
        sale_f = float(sale_row)
        target = float(price_monthly)
    except (TypeError, ValueError):
        list_f = sale_f = target = 0.0

    if sale_f < list_f - 1e-4:
        pr = primary_usable_promotion(promos, now)
        if pr:
            sk = str(max(1, int(interval_count)))
            try:
                cand = float(compute_effective_prices_for_list_price(pr, list_f, sk))
                eff = min(cand, sale_f)
                if abs(eff - target) <= 0.05 or abs(eff - sale_f) <= 0.05:
                    return pr, str(pr.id)
            except Exception:
                pass
            return pr, str(pr.id)

    pr = infer_package_promotion_for_target_monthly(
        db, plan_row, interval_count, list_f, sale_f, target
    )
    if pr:
        return pr, str(pr.id)
    return None, ""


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
        "used_count": used,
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


def infer_promotion_id_from_checkout_metadata(
    db: Session,
    meta: Optional[dict],
) -> Optional[str]:
    """
    Resolve package promotion UUID for redemption counting from Stripe Checkout metadata.

    Uses explicit promotion_id / package_promotion_id when the row still exists, then typed
    promotion name, then pricing inference (same approach as stripe tenant sync).
    """
    if not meta or not isinstance(meta, dict):
        return None

    for key in ("promotion_id", "package_promotion_id"):
        raw = (meta.get(key) or "").strip()
        if not raw:
            continue
        try:
            uid = UUID(raw)
        except (ValueError, TypeError, AttributeError):
            continue
        pr = db.query(PackagePromotion).filter(PackagePromotion.id == uid).first()
        if pr and is_promotion_usable(pr):
            return str(pr.id)

    plan_slug = (meta.get("plan") or "").strip()
    if not plan_slug:
        return None

    from app.models.plan import Plan as PlanModel

    plan_row = db.query(PlanModel).filter(PlanModel.slug == plan_slug).first()
    if not plan_row:
        return None

    try:
        lst_f = float(meta.get("list_price_monthly"))
        eff_f = float(meta.get("price_monthly_effective"))
        bpm_i = int(meta.get("billing_period_months"))
    except (TypeError, ValueError):
        return None

    raw_code = (meta.get("promo_code_entered") or "").strip()
    if raw_code:
        promos = (
            db.query(PackagePromotion)
            .filter(PackagePromotion.plan_id == plan_row.id, PackagePromotion.is_active == True)
            .order_by(PackagePromotion.starts_at.desc())
            .all()
        )
        for pr in promos:
            if is_promotion_usable(pr) and promotion_matches_entered_code(pr, raw_code):
                return str(pr.id)

    from app.utils.billing_period_price import compute_period_prices_snapshot
    from app.utils.billing_periods import get_snapshot_months_tuple

    bpp = getattr(plan_row, "billing_period_pricing", None) or {}
    if not isinstance(bpp, dict):
        bpp = {}
    vm = get_snapshot_months_tuple(db)
    list_period = compute_period_prices_snapshot(float(plan_row.price_monthly), bpp, vm)
    sale_cap = float(list_period.get(str(bpm_i), lst_f))

    target_m = eff_f
    coupon_id = (meta.get("coupon_id") or "").strip()
    if coupon_id:
        try:
            from app.models.promo_code import PromoCode

            coupon_row = db.query(PromoCode).filter(PromoCode.id == UUID(coupon_id)).first()
            if coupon_row and coupon_row.discount_value is not None:
                dv = float(coupon_row.discount_value)
                dty = (coupon_row.discount_type or "percent").strip().lower()
                if dty in ("percent", "percentage", "pct") and 0 < dv < 100:
                    target_m = float(eff_f) / (1.0 - dv / 100.0)
                elif dty not in ("percent", "percentage", "pct"):
                    target_m = float(eff_f) + float(dv)
        except Exception:
            pass

    prx = infer_package_promotion_for_target_monthly(
        db, plan_row, bpm_i, float(lst_f), sale_cap, target_m
    )
    if prx:
        return str(prx.id)

    if sale_cap < float(lst_f) - 1e-4:
        promos = (
            db.query(PackagePromotion)
            .filter(PackagePromotion.plan_id == plan_row.id, PackagePromotion.is_active == True)
            .order_by(PackagePromotion.starts_at.desc())
            .all()
        )
        pr0 = primary_usable_promotion(promos)
        if pr0:
            return str(pr0.id)

    return None
