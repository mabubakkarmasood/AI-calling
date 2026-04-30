"""
Stripe billing endpoints for SaaS subscription management.
"""
import logging
import re
from datetime import datetime, timezone
from typing import Optional, Set
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Request, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.config import get_settings, stripe_publishable_secret_match
from app.database import get_db
from app.utils.plan_limits import enrich_plan_dict
from app.utils.package_promotions import (
    load_promotions_by_plan_ids,
    promotion_to_dict,
    is_promotion_usable,
    utc_now_naive,
    compute_effective_prices,
    compute_effective_prices_for_list_price,
    compute_promo_period_sale_prices,
    package_promotion_by_explicit_id,
    infer_package_promotion_for_target_monthly,
)
from app.models.tenant import Tenant
from app.models.user import User
from app.utils.auth_utils import get_current_user
from app.utils.tenant_context import get_current_tenant_id
from stripe.error import StripeError as StripeAPIError

settings = get_settings()
logger = logging.getLogger(__name__)
router = APIRouter()


def _subscription_bypass_emails() -> Set[str]:
    raw = (get_settings().BILLING_BYPASS_EMAILS or "").strip()
    if not raw:
        return set()
    return {e.strip().lower() for e in raw.split(",") if e.strip()}


def email_has_subscription_bypass(email: Optional[str]) -> bool:
    """True if this login email may activate plans without Stripe (see BILLING_BYPASS_EMAILS)."""
    if not email or not isinstance(email, str):
        return False
    return email.strip().lower() in _subscription_bypass_emails()


def _stripe_product_and_price_for_plan(
    stripe_mod,
    *,
    plan_name: str,
    features: list,
    unit_amount_cents: int,
    interval_count: int,
    metadata: Optional[dict] = None,
):
    """
    Create Product + Price for subscription checkout.

    Newer Stripe API versions reject ``price_data.product_data`` on Subscription.create and some
    Checkout flows; use an explicit Product and Price, then pass ``price`` id.
    """
    desc = ", ".join(str(x) for x in (features or [])[:8])
    if len(desc) > 500:
        desc = desc[:497] + "..."
    product = stripe_mod.Product.create(
        name=f"AI Caller - {plan_name}",
        description=desc or None,
        metadata={k: str(v) for k, v in (metadata or {}).items()},
    )
    price = stripe_mod.Price.create(
        product=product.id,
        unit_amount=unit_amount_cents,
        currency="usd",
        recurring={"interval": "month", "interval_count": interval_count},
    )
    return product, price


def _apply_subscription_without_stripe(
    db: Session,
    current_user: User,
    tenant: Tenant,
    plan_slug: str,
    billing_period: Optional[int],
    promo_code: str,
    plans: dict,
    *,
    package_promotion_id: Optional[str] = None,
) -> dict:
    """
    Assign plan + entitlement without payment. Only for BILLING_BYPASS_EMAILS.
    Mirrors promo handling from create_subscription; skips Stripe entirely.
    """
    from app.models.plan import Plan as PlanModel
    from app.models.package_promotion import PackagePromotion
    from app.utils.billing_periods import get_stripe_allowed_billing_months_tuple
    from app.services.plan_snapshot import apply_subscription_snapshot

    plan_data = plans[plan_slug]
    plan_row = db.query(PlanModel).filter(PlanModel.slug == plan_slug).first()

    allowed_stripe = set(get_stripe_allowed_billing_months_tuple(db))
    raw_offered = plan_data.get("billing_periods_offered")
    if isinstance(raw_offered, list) and raw_offered:
        offered_set = {int(x) for x in raw_offered if int(x) in allowed_stripe}
    else:
        offered_set = set(allowed_stripe)
    if not offered_set:
        offered_set = set(allowed_stripe)

    if billing_period is not None:
        if billing_period not in offered_set:
            raise HTTPException(
                status_code=400,
                detail=f"Billing period {billing_period} months is not available for this package",
            )
        interval_count = billing_period
    elif plan_row and getattr(plan_row, "billing_period_months", None):
        ic = int(plan_row.billing_period_months)
        interval_count = ic if ic in offered_set else min(offered_set)
    else:
        interval_count = min(offered_set)

    list_row = _list_price_for_checkout_interval(plan_data, plan_row, interval_count, db)
    sale_row = _sale_price_for_checkout_interval(plan_data, interval_count)

    applied_promo = None
    applied_coupon = None
    if promo_code:
        _, c = _checkout_coupon_effective_price(
            db, promo_code, list_row, plan_row=plan_row, interval_count=interval_count,
        )
        if c is not None:
            applied_coupon = c

    if not applied_coupon and promo_code and plan_row:
        now = utc_now_naive()
        promos = (
            db.query(PackagePromotion)
            .filter(PackagePromotion.plan_id == plan_row.id, PackagePromotion.is_active == True)
            .all()
        )
        for pr in promos:
            if not is_promotion_usable(pr, now):
                continue
            if pr.name.lower().replace(" ", "") == promo_code.lower().replace(" ", ""):
                applied_promo = pr
                break

    ex_pid = (package_promotion_id or "").strip()
    if not applied_coupon and plan_row:
        if not applied_promo and ex_pid:
            prx = package_promotion_by_explicit_id(db, plan_row, ex_pid)
            if prx:
                applied_promo = prx
        if not applied_promo:
            prx = infer_package_promotion_for_target_monthly(
                db, plan_row, interval_count, float(list_row), float(sale_row), float(sale_row)
            )
            if prx:
                applied_promo = prx

    price_monthly = float(sale_row)
    if applied_coupon is not None:
        price_monthly, _, _ = _effective_monthly_after_admin_coupon_on_promo_total(
            applied_coupon, float(list_row), float(sale_row), interval_count
        )
    elif applied_promo:
        from app.utils.package_promotions import compute_effective_prices_for_list_price

        price_monthly = min(
            float(compute_effective_prices_for_list_price(applied_promo, list_row, str(interval_count))),
            float(sale_row),
        )

    if tenant.stripe_subscription_id and (get_settings().STRIPE_SECRET_KEY or "").strip():
        try:
            import stripe as stripe_mod
            stripe_mod.api_key = get_settings().STRIPE_SECRET_KEY
            stripe_mod.Subscription.cancel(tenant.stripe_subscription_id, prorate=True)
        except Exception as ex:
            logger.warning("Billing bypass: could not cancel existing Stripe subscription: %s", ex)
    tenant.stripe_subscription_id = None

    raw_pc = (promo_code or "").strip()
    apply_subscription_snapshot(
        db,
        tenant,
        plan_slug,
        price_monthly_effective=price_monthly,
        list_price_monthly=list_row,
        billing_period_months=interval_count,
        checkout_promo_code_entered=raw_pc or None,
        checkout_coupon_id=str(applied_coupon.id) if applied_coupon else None,
        checkout_coupon_code=applied_coupon.code if applied_coupon else None,
        checkout_package_promotion_id=str(applied_promo.id) if applied_promo else None,
        checkout_package_promotion_name=applied_promo.name if applied_promo else None,
    )
    if applied_promo:
        applied_promo.redemptions_used = (applied_promo.redemptions_used or 0) + 1
    if applied_coupon:
        applied_coupon.used_count = (applied_coupon.used_count or 0) + 1
    db.commit()
    logger.info(
        "Tenant %s subscribed to %s via BILLING_BYPASS_EMAILS (user=%s)",
        tenant.id,
        plan_slug,
        current_user.email,
    )

    if plan_slug != "free":
        try:
            from app.services.phone_number_inventory import PhoneNumberInventoryService
            PhoneNumberInventoryService(db).assign_to_tenant(tenant.id)
        except Exception as e:
            logger.error("Failed to auto-provision phone for %s: %s", tenant.id, e)

    return {"status": "active", "subscription_id": None, "dev_bypass": True}


def _list_price_for_checkout_interval(
    plan_data: dict,
    plan_row,
    interval_count: int,
    db: Session,
) -> float:
    """
    Pre-discount list $/mo for this billing length — must match GET /billing/plans ``period_list_prices``
    and POST /billing/validate-promo. Do not use ``period_prices`` here (that row is often the *sale* price
    when a package promotion is active).
    """
    from app.utils.billing_period_price import compute_period_prices_snapshot
    from app.utils.billing_periods import get_snapshot_months_tuple

    plp = plan_data.get("period_list_prices") or {}
    k = str(interval_count)
    v = plp.get(k)
    if v is not None:
        return float(v)
    v1 = plp.get("1")
    if v1 is not None:
        return float(v1)
    reg = plan_data.get("regular_price_monthly")
    if reg is not None:
        return float(reg)
    if not plan_row:
        return float(plan_data.get("price_monthly") or 0)
    vm = get_snapshot_months_tuple(db)
    bpp = getattr(plan_row, "billing_period_pricing", None) or {}
    if not isinstance(bpp, dict):
        bpp = {}
    snap = compute_period_prices_snapshot(float(plan_row.price_monthly), bpp, vm)
    return float(snap.get(k, plan_row.price_monthly))


def _sale_price_for_checkout_interval(plan_data: dict, interval_count: int) -> float:
    """What the package card shows for this billing length (sale / effective catalog row)."""
    pp = plan_data.get("period_prices") or {}
    k = str(interval_count)
    v = pp.get(k)
    if v is not None:
        return float(v)
    return float(plan_data.get("price_monthly") or 0)


def _naive_utc_for_compare(dt: Optional[datetime]) -> Optional[datetime]:
    """Normalize DB/datetime values so comparisons to utc_now_naive() are consistent."""
    if dt is None:
        return None
    if dt.tzinfo is not None and dt.utcoffset() is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def _norm_billing_month_list(raw) -> list[int]:
    if raw is None:
        return []
    if isinstance(raw, list):
        out: list[int] = []
        for x in raw:
            try:
                n = int(x)
                if n > 0:
                    out.append(n)
            except (TypeError, ValueError):
                continue
        return sorted(set(out))
    return []


def _coupon_scope_blocked_message(coupon, plan_row, interval_count: Optional[int]) -> Optional[str]:
    """If this admin coupon does not apply to the checkout plan/period, return a user-facing reason."""
    apply_all_packages = getattr(coupon, "apply_all_packages", True)
    if apply_all_packages is False:
        pid = getattr(coupon, "plan_id", None)
        if pid is None:
            return "This coupon is restricted but is missing a package in admin. Please contact support."
        if plan_row is None or plan_row.id != pid:
            return "This coupon does not apply to this package."

    apply_all_bp = getattr(coupon, "apply_all_billing_periods", True)
    if apply_all_bp is False:
        months = _norm_billing_month_list(getattr(coupon, "allowed_billing_period_months", None))
        if not months:
            return "This coupon is misconfigured (no allowed billing periods)."
        if interval_count is None:
            return "This coupon requires a billing period to be selected."
        if int(interval_count) not in months:
            return (
                "This coupon only applies to these billing lengths (months): "
                + ", ".join(str(m) for m in months)
                + "."
            )
    return None


def _promo_checkout_block_reason(
    db: Session,
    promo_code: str,
    *,
    plan_slug: Optional[str] = None,
    billing_period_months: Optional[int] = None,
) -> Optional[str]:
    """
    If a promo_codes row exists but checkout cannot apply it, return a specific message.
    Used only for POST /validate-promo UX (avoids generic 'invalid' when the code is known).
    """
    from sqlalchemy import func
    from app.models.promo_code import PromoCode

    raw = (promo_code or "").strip()
    if not raw:
        return None
    needle = raw.upper()
    lc = raw.lower()
    c = db.query(PromoCode).filter(PromoCode.code == needle).first()
    if c is None:
        c = db.query(PromoCode).filter(func.lower(PromoCode.code) == lc).first()
    if c is None:
        return None
    if c.is_active is False:
        return "This coupon has been deactivated."
    now = utc_now_naive()
    vf = _naive_utc_for_compare(c.valid_from)
    vu = _naive_utc_for_compare(c.valid_until)
    if vf and vf > now:
        return "This coupon is not active yet (check the start date in admin)."
    if vu and vu < now:
        return "This coupon has expired."
    if c.usage_limit is not None and (c.used_count or 0) >= c.usage_limit:
        return "This coupon has reached its maximum number of uses."
    if c.discount_value is None:
        return "This coupon is misconfigured (missing discount value)."
    if plan_slug and billing_period_months is not None:
        from app.models.plan import Plan as PlanModel

        prow = db.query(PlanModel).filter(PlanModel.slug == plan_slug.strip()).first()
        if prow:
            scope_msg = _coupon_scope_blocked_message(c, prow, int(billing_period_months))
            if scope_msg:
                return scope_msg
    return None


def _checkout_coupon_effective_price(
    db: Session,
    promo_code: str,
    list_price_monthly: float,
    *,
    plan_row=None,
    interval_count: Optional[int] = None,
):
    """
    Admin → Promotions → Coupon codes (promo_codes table).
    Returns (effective_monthly_price, coupon_row) or (None, None) if not applicable.
    """
    from sqlalchemy import func
    from app.models.promo_code import PromoCode

    raw = (promo_code or "").strip()
    if not raw:
        return None, None
    needle = raw.upper()
    lc = raw.lower()
    # Admin stores uppercase; exact match is fast and reliable
    coupon = db.query(PromoCode).filter(PromoCode.code == needle).first()
    if coupon is None:
        coupon = db.query(PromoCode).filter(func.lower(PromoCode.code) == lc).first()
    # Treat NULL is_active as active (legacy rows); only explicit False deactivates.
    if not coupon or coupon.is_active is False:
        return None, None
    now = utc_now_naive()
    vf = _naive_utc_for_compare(coupon.valid_from)
    vu = _naive_utc_for_compare(coupon.valid_until)
    if vf and vf > now:
        return None, None
    if vu and vu < now:
        return None, None
    if coupon.usage_limit is not None and (coupon.used_count or 0) >= coupon.usage_limit:
        return None, None
    scope_msg = _coupon_scope_blocked_message(coupon, plan_row, interval_count)
    if scope_msg:
        return None, None
    base = float(list_price_monthly)
    if coupon.discount_value is None:
        return None, None
    dv = float(coupon.discount_value)
    dt = (coupon.discount_type or "percent").strip().lower()
    if dt in ("percent", "percentage", "pct"):
        eff = base * (1 - max(0.0, min(100.0, dv)) / 100.0)
    else:
        # fixed, amount, flat, etc.
        eff = max(0.0, base - dv)
    return float(eff), coupon


def _apply_admin_coupon_to_post_promo_cycle_total(
    coupon,
    post_promo_cycle_total: float,
    billing_period_months: int,
) -> float:
    """
    Apply admin coupon to the invoice total *after* package promotion (sale × months), not to list $/mo.
    - Percent: taken off that total (same as % off the order after promo).
    - Fixed: subtract (discount_value × billing_period_months) from that total ($/mo off the term).
    """
    if coupon is None or coupon.discount_value is None:
        return float(post_promo_cycle_total)
    dv = float(coupon.discount_value)
    dt = (coupon.discount_type or "percent").strip().lower()
    total = float(post_promo_cycle_total)
    if dt in ("percent", "percentage", "pct"):
        return float(total * (1 - max(0.0, min(100.0, dv)) / 100.0))
    months = max(1, int(billing_period_months))
    return float(max(0.0, total - dv * months))


def _effective_monthly_after_admin_coupon_on_promo_total(
    coupon,
    list_m: float,
    sale_m: float,
    months: int,
) -> tuple[float, float, float]:
    """
    Returns (effective_monthly, coupon_savings_per_month, coupon_savings_off_cycle_total).

    Savings are computed only from the post–package-promotion invoice total (sale × months):
    percent = that total × %, fixed = dv × months off that total. Does NOT use list price for display math.
    coupon_savings_per_month = coupon_savings_off_cycle_total / months (for legacy /mo copy).
    """
    months_i = max(1, int(months))
    post_promo_cycle = float(sale_m) * months_i
    cycle_final = _apply_admin_coupon_to_post_promo_cycle_total(coupon, post_promo_cycle, months_i)
    eff = cycle_final / float(months_i)
    savings_cycle = float(post_promo_cycle - cycle_final)
    per_mo = savings_cycle / float(months_i)
    return float(eff), float(per_mo), float(savings_cycle)


# Fallback when plans table is empty
def _fallback_plan(pm: float, docs: int, calls: int, feats: list) -> dict:
    return {
        "name": "",
        "price_monthly": pm,
        "price_annually": None,
        "regular_price_monthly": pm,
        "regular_price_annually": None,
        "max_calls_per_month": calls,
        "max_documents": docs,
        "features": feats,
        "promotions": [],
    }


# Internal defaults for limit resolution when a tenant has no snapshot and no DB row (see usage_service).
# Not exposed via GET /plans when the catalog is empty.
PLANS_FALLBACK = {
    "free": {**_fallback_plan(0, 0, 0, ["No calls", "No documents", "Basic features"]), "name": "Free"},
    "starter": {**_fallback_plan(49, 10, 500, ["500 calls/month", "10 documents", "Google Sheets", "Email support"]), "name": "Starter"},
    "pro": {**_fallback_plan(149, 50, 2000, ["2,000 calls/month", "50 documents", "All integrations", "Priority support"]), "name": "Professional"},
    "enterprise": {**_fallback_plan(499, 500, 10000, ["10,000 calls/month", "Unlimited documents", "Custom voice", "Dedicated support", "SLA"]), "name": "Enterprise"},
}


def _billing_periods_offered_from_bpp(bpp: dict, db: Session) -> list[int]:
    """
    Which renewal lengths the package sells (admin Packages → billing lengths checkboxes).
    Stored as billing_period_pricing._meta.offered = ["3","9",...]. Default: all configured offerable months.
    """
    from app.utils.billing_periods import offerable_months_set

    allowed_offerable = offerable_months_set(db)
    if not isinstance(bpp, dict):
        return sorted(allowed_offerable)
    meta = bpp.get("_meta")
    if isinstance(meta, dict):
        offered = meta.get("offered")
        if isinstance(offered, list) and offered:
            out: list[int] = []
            for x in offered:
                try:
                    n = int(x)
                    if n in allowed_offerable:
                        out.append(n)
                except (TypeError, ValueError):
                    pass
            if out:
                return sorted(set(out))
    return sorted(allowed_offerable)


def _get_plans_dict(db: Session):
    """Active packages from DB only. Returns {} if none — no hardcoded Starter/Pro/Enterprise."""
    from app.models.plan import Plan
    from app.utils.billing_period_price import compute_period_prices_snapshot
    from app.utils.billing_periods import get_snapshot_months_tuple, offerable_months_set

    vm = get_snapshot_months_tuple(db)
    allowed_stripe = set(vm)
    plans = db.query(Plan).filter(Plan.is_active == True).order_by(Plan.sort_order, Plan.price_monthly).all()
    if plans:
        by_plan = load_promotions_by_plan_ids(db, [p.id for p in plans])
        now = utc_now_naive()
        result = {}
        for p in plans:
            bpm = getattr(p, "billing_period_months", None) or 1
            if bpm not in allowed_stripe:
                bpm = 1
            bpp = getattr(p, "billing_period_pricing", None) or {}
            if not isinstance(bpp, dict):
                bpp = {}
            base = enrich_plan_dict(
                {
                    "name": p.name,
                    "price_monthly": p.price_monthly,
                    "price_annually": p.price_annually,
                    "billing_period_months": bpm,
                    "billing_period_pricing": bpp,
                    "max_calls_per_month": p.max_calls_per_month,
                    "max_documents": p.max_documents,
                    "features": p.features or [],
                    "feature_limits": p.feature_limits or {},
                    "builder_line_items": p.builder_line_items or [],
                }
            )
            prs = by_plan.get(str(p.id), [])
            regular_m = float(p.price_monthly)
            regular_a = float(p.price_annually) if p.price_annually is not None else None
            list_period = compute_period_prices_snapshot(regular_m, bpp, vm)
            promo_dicts = []
            sale_period_after_promo: Optional[dict] = None
            promo_list_headline: Optional[float] = None
            for x in prs:
                if not is_promotion_usable(x, now):
                    continue
                d = promotion_to_dict(x, now)
                eff_m, eff_a = compute_effective_prices(x, regular_m, regular_a)
                if getattr(x, "period_discounts", None):
                    pp_sale = compute_promo_period_sale_prices(x, regular_m, bpp, vm)
                    # Promo dict headline = 1-month row (same as package card hero)
                    eff_m = float(pp_sale.get("1", eff_m))
                    promo_list_headline = float(list_period.get("1", regular_m))
                    if sale_period_after_promo is None:
                        sale_period_after_promo = {str(k): float(v) for k, v in pp_sale.items()}
                    d["list_price_monthly"] = promo_list_headline
                else:
                    d["list_price_monthly"] = regular_m
                d["regular_price_monthly"] = regular_m
                d["regular_price_annually"] = regular_a
                d["list_price_annually"] = regular_a
                d["promo_price_monthly"] = eff_m
                d["promo_price_annually"] = eff_a
                promo_dicts.append(d)
            base["promotions"] = promo_dicts

            eff_m = regular_m
            eff_a = regular_a
            for d in promo_dicts:
                if d.get("promo_price_monthly") is not None:
                    eff_m = float(d["promo_price_monthly"])
                    break
            for d in promo_dicts:
                if d.get("promo_price_annually") is not None:
                    eff_a = float(d["promo_price_annually"])
                    break
            base["regular_price_annually"] = regular_a
            base["price_annually"] = eff_a
            if sale_period_after_promo is not None:
                base["period_prices"] = sale_period_after_promo
            else:
                base["period_prices"] = compute_period_prices_snapshot(eff_m, bpp, vm)
            # List (pre-promo) per billing length — for UI: compare vs period_prices (sale)
            base["period_list_prices"] = {str(k): float(v) for k, v in list_period.items()}
            # Hero price on cards = 1-month billing only (matches "1 month" row; not min across 3/9/12)
            base["price_monthly"] = float(base["period_prices"].get("1", eff_m))
            base["regular_price_monthly"] = float(base["period_list_prices"].get("1", regular_m))
            base["billing_periods_offered"] = _billing_periods_offered_from_bpp(bpp, db)
            result[p.slug] = base
        return result
    # No active packages in admin — do not inject hardcoded Starter/Pro/Enterprise. Billing UI can show Free only.
    return {}


@router.get("/plans")
def get_plans(db: Session = Depends(get_db)):
    """Get available subscription plans."""
    from app.utils.billing_periods import get_snapshot_months_tuple

    return {
        "plans": _get_plans_dict(db),
        "billing_period_months_catalog": list(get_snapshot_months_tuple(db)),
    }


@router.get("/addons")
def get_addons(db: Session = Depends(get_db)):
    """Get purchasable add-on items."""
    from app.models.plan import Addon
    addons = db.query(Addon).filter(Addon.is_active == True).order_by(Addon.sort_order, Addon.feature_key).all()
    return [
        {
            "id": str(a.id),
            "slug": a.slug,
            "feature_key": a.feature_key,
            "name": a.name,
            "description": a.description,
            "unit": a.unit,
            "quantity": a.quantity,
            "price": a.price,
            "individual_price": a.individual_price,
        }
        for a in addons
    ]


@router.post("/create-checkout")
async def create_checkout_session(
    plan: str,
    billing_period_months: int | None = Query(None, description="1, 3, 9, or 12 — must be offered for this package"),
    promo_code: str | None = Query(None, description="Admin coupon code or package promotion name (same as /subscribe)"),
    package_promotion_id: str | None = Query(
        None,
        description="Optional UUID of a package promotion on this plan (stored in Stripe metadata when valid)",
    ),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Create a Stripe-hosted Checkout session (customer pays on stripe.com — no card fields on our site)."""
    from urllib.parse import quote

    plans = _get_plans_dict(db)
    if plan not in plans:
        raise HTTPException(status_code=400, detail=f"Invalid plan: {plan}")

    if not settings.STRIPE_SECRET_KEY:
        raise HTTPException(status_code=500, detail="Stripe not configured")

    import stripe
    stripe.api_key = settings.STRIPE_SECRET_KEY

    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    # Create or retrieve Stripe customer
    if not tenant.stripe_customer_id:
        customer = stripe.Customer.create(
            email=current_user.email,
            name=tenant.name,
            metadata={"tenant_id": str(tenant.id)},
        )
        tenant.stripe_customer_id = customer.id
        db.commit()

    plan_data = plans[plan]
    from app.models.plan import Plan as PlanModel
    from app.utils.billing_periods import get_stripe_allowed_billing_months_tuple

    allowed_stripe = set(get_stripe_allowed_billing_months_tuple(db))
    plan_row = db.query(PlanModel).filter(PlanModel.slug == plan).first()

    raw_offered = plan_data.get("billing_periods_offered")
    if isinstance(raw_offered, list) and raw_offered:
        offered_set = {int(x) for x in raw_offered if int(x) in allowed_stripe}
    else:
        offered_set = set(allowed_stripe)
    if not offered_set:
        offered_set = set(allowed_stripe)

    billing_period = billing_period_months
    if billing_period is not None:
        if billing_period not in offered_set:
            raise HTTPException(
                status_code=400,
                detail=f"Billing period {billing_period} months is not available for this package",
            )
        interval_count = billing_period
    elif plan_row and getattr(plan_row, "billing_period_months", None):
        ic = int(plan_row.billing_period_months)
        interval_count = ic if ic in offered_set else min(offered_set)
    else:
        interval_count = min(offered_set)

    list_row = _list_price_for_checkout_interval(plan_data, plan_row, interval_count, db)
    sale_row = _sale_price_for_checkout_interval(plan_data, interval_count)
    price_monthly = float(sale_row)

    promo_id = ""
    applied_promo = None
    applied_coupon = None
    raw_promo = (promo_code or "").strip()
    if raw_promo:
        _, c = _checkout_coupon_effective_price(
            db, raw_promo, list_row, plan_row=plan_row, interval_count=interval_count,
        )
        if c is not None:
            price_monthly, _, _ = _effective_monthly_after_admin_coupon_on_promo_total(
                c, float(list_row), float(sale_row), interval_count
            )
            applied_coupon = c

    if not applied_coupon and raw_promo and plan_row:
        from app.models.package_promotion import PackagePromotion
        from app.utils.package_promotions import is_promotion_usable, compute_effective_prices_for_list_price, utc_now_naive
        now = utc_now_naive()
        promos = (
            db.query(PackagePromotion)
            .filter(PackagePromotion.plan_id == plan_row.id, PackagePromotion.is_active == True)
            .all()
        )
        for pr in promos:
            if not is_promotion_usable(pr, now):
                continue
            if pr.name.lower().replace(" ", "") == raw_promo.lower().replace(" ", ""):
                price_monthly = min(
                    float(compute_effective_prices_for_list_price(pr, list_row, str(interval_count))),
                    float(sale_row),
                )
                promo_id = str(pr.id)
                applied_promo = pr
                break

    if not applied_coupon and plan_row:
        ex = (package_promotion_id or "").strip()
        if not promo_id and ex:
            prx = package_promotion_by_explicit_id(db, plan_row, ex)
            if prx:
                promo_id = str(prx.id)
                applied_promo = prx
        if not promo_id:
            prx = infer_package_promotion_for_target_monthly(
                db, plan_row, interval_count, float(list_row), float(sale_row), float(price_monthly)
            )
            if prx:
                promo_id = str(prx.id)
                applied_promo = prx

    cycle_total_checkout = float(price_monthly) * float(interval_count)

    md: dict = {
        "tenant_id": str(tenant.id),
        "plan": plan,
        "list_price_monthly": str(round(float(list_row), 4)),
        "price_monthly_effective": str(round(float(price_monthly), 4)),
        "billing_period_months": str(int(interval_count)),
    }
    if promo_id:
        md["promotion_id"] = promo_id
    if applied_coupon:
        md["coupon_id"] = str(applied_coupon.id)
    if raw_promo:
        md["promo_code_entered"] = raw_promo[:500]

    _, price_obj = _stripe_product_and_price_for_plan(
        stripe,
        plan_name=plan_data["name"],
        features=list(plan_data.get("features") or []),
        unit_amount_cents=int(round(cycle_total_checkout * 100)),
        interval_count=interval_count,
        metadata={"plan": plan},
    )

    base_fe = (settings.FRONTEND_URL or "http://localhost:5173").rstrip("/")
    plan_name_q = quote(plan_data.get("name") or plan, safe="")
    success_url = f"{base_fe}/checkout/success?plan={quote(plan, safe='')}&name={plan_name_q}&session_id={{CHECKOUT_SESSION_ID}}"
    cancel_url = f"{base_fe}/checkout?plan={quote(plan, safe='')}&cancelled=1"

    safe_checkout_log = {
        "plan": plan,
        "billing_period_months": interval_count,
        "promo_code": (raw_promo[:120] if raw_promo else None),
        "package_promotion_id": ((package_promotion_id or "").strip()[:80] if package_promotion_id else None),
    }
    try:
        session = stripe.checkout.Session.create(
            customer=tenant.stripe_customer_id,
            mode="subscription",
            line_items=[{"price": price_obj.id, "quantity": 1}],
            success_url=success_url,
            cancel_url=cancel_url,
            metadata=md,
            # Propagate to the Stripe Subscription so customer.subscription.* events carry plan/tenant.
            subscription_data={"metadata": {k: str(v) for k, v in md.items()}},
        )
    except StripeAPIError as e:
        msg = getattr(e, "user_message", None) or getattr(e, "message", None) or str(e)
        try:
            from app.services.payment_activity_log import record_billing_api_activity

            record_billing_api_activity(
                tenant.id,
                http_path="/billing/create-checkout",
                request_body={
                    **safe_checkout_log,
                    "stripe_api": "stripe.checkout.Session.create",
                    "stripe_api_path": "POST https://api.stripe.com/v1/checkout/sessions",
                    "our_api_path": "POST /billing/create-checkout",
                },
                response_body={"stripe_error": str(msg)[:2000]},
                http_status=400,
                error_message=str(msg)[:8000],
                summary="GET /billing/create-checkout — Stripe session error",
                audience_title="Checkout could not open on Stripe",
                audience_description=(
                    f"We tried to start Stripe’s hosted payment page for {plan_data.get('name') or plan}, "
                    f"but Stripe returned an error. Nothing was charged. Ask support to check Stripe keys and logs."
                ),
            )
        except Exception:
            pass
        raise HTTPException(status_code=400, detail=msg) from e

    try:
        from app.services.payment_activity_log import record_billing_api_activity

        record_billing_api_activity(
            tenant.id,
            http_path="/billing/create-checkout",
            log_kind="checkout_journey",
            request_body={
                **safe_checkout_log,
                "stripe_api": "stripe.checkout.Session.create",
                "stripe_api_path": "POST https://api.stripe.com/v1/checkout/sessions",
                "our_api_path": "POST /billing/create-checkout",
                "stripe_request": {
                    "customer": tenant.stripe_customer_id,
                    "mode": "subscription",
                    "metadata": md,
                    "unit_amount_cents": int(round(cycle_total_checkout * 100)),
                    "interval_count": int(interval_count),
                },
            },
            response_body={
                "stripe_session_id": session.id,
                "stripe_customer_id": tenant.stripe_customer_id,
                "subscription": session.get("subscription") if isinstance(session, dict) else getattr(session, "subscription", None),
                "checkout_url": session.url[:500] + ("…" if len(session.url) > 500 else ""),
                "expires_at": session.get("expires_at") if isinstance(session, dict) else getattr(session, "expires_at", None),
                "payment_status": session.get("payment_status") if isinstance(session, dict) else getattr(session, "payment_status", None),
                "status": session.get("status") if isinstance(session, dict) else getattr(session, "status", None),
                "amount_total": session.get("amount_total") if isinstance(session, dict) else getattr(session, "amount_total", None),
                "currency": session.get("currency") if isinstance(session, dict) else getattr(session, "currency", None),
            },
            http_status=200,
            summary="POST /billing/create-checkout — Stripe session created",
            audience_title="Customer was sent to Stripe’s payment page",
            audience_description=(
                f"A secure Stripe Checkout session was created for {plan_data.get('name') or plan} "
                f"(session id {session.id}). They pay every {interval_count} month(s) on the invoice. "
                "Card entry happens on Stripe; on return our backend will verify the session before "
                "granting dashboard access."
            ),
        )
    except Exception:
        pass

    return {
        "checkout_url": session.url,
        "stripe_session_id": session.id,
        "stripe_customer_id": tenant.stripe_customer_id,
    }


@router.post("/verify-checkout-session")
async def verify_checkout_session(
    session_id: str = Query(..., min_length=4, max_length=200, description="Stripe Checkout Session id (cs_...)"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Authoritative success-page check.

    The frontend MUST call this after returning from Stripe Checkout instead of trusting
    the URL ``?plan=...`` parameter. It:

    1. Retrieves the Checkout Session from Stripe.
    2. Confirms it belongs to the **calling tenant's** Stripe customer (and the metadata
       tenant_id matches), so a different account cannot replay someone else's session id.
    3. Confirms ``payment_status == "paid"`` AND ``status == "complete"``.
    4. If the webhook hasn't yet upgraded this tenant for the same Stripe subscription id,
       applies the snapshot here so the user can enter the dashboard immediately.
    5. Records a per-tenant order-log row for both success and failure cases (so admins
       can see in the order history what we received from Stripe and what we did with it).

    Returns 4xx for sessions that are not paid / not yours / expired — the frontend will
    show an error rather than letting the user into the app.
    """
    from app.services.payment_activity_log import record_billing_api_activity
    from app.services.plan_snapshot import apply_subscription_snapshot
    from app.models.plan import Plan as PlanModel
    from app.models.package_promotion import PackagePromotion
    from app.models.promo_code import PromoCode

    sid = (session_id or "").strip()
    if not sid.startswith("cs_"):
        raise HTTPException(status_code=400, detail="Invalid session id format")

    if not settings.STRIPE_SECRET_KEY:
        raise HTTPException(status_code=500, detail="Stripe not configured")

    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    import stripe
    stripe.api_key = settings.STRIPE_SECRET_KEY

    safe_req: Dict[str, Any] = {
        "stripe_session_id": sid,
        "tenant_id": str(tenant.id),
        "stripe_customer_id": tenant.stripe_customer_id,
    }

    try:
        session = stripe.checkout.Session.retrieve(sid)
    except Exception as exc:
        try:
            record_billing_api_activity(
                tenant.id,
                http_path="/billing/verify-checkout-session",
                log_kind="checkout_journey",
                request_body={
                    **safe_req,
                    "stripe_api": "stripe.checkout.Session.retrieve",
                    "stripe_api_path": "GET https://api.stripe.com/v1/checkout/sessions/:id",
                    "our_api_path": "POST /billing/verify-checkout-session",
                },
                response_body={"stripe_error": str(exc)[:2000]},
                http_status=404,
                error_message=str(exc)[:2000],
                summary="POST /billing/verify-checkout-session — Stripe lookup failed",
                audience_title="Could not verify Stripe checkout session",
                audience_description=(
                    "We tried to confirm a Stripe Checkout session that the customer returned with on the success page, "
                    "but Stripe could not find it. The session id may be made-up, expired, or belong to a different "
                    "Stripe account. No subscription was activated."
                ),
            )
        except Exception:
            pass
        raise HTTPException(status_code=404, detail="Checkout session not found") from exc

    sess_d: Dict[str, Any] = session.to_dict() if hasattr(session, "to_dict") else dict(session)
    sess_cust_raw = sess_d.get("customer")
    sess_cust = (
        sess_cust_raw if isinstance(sess_cust_raw, str)
        else (sess_cust_raw.get("id") if isinstance(sess_cust_raw, dict) else None)
    )
    sess_meta = sess_d.get("metadata") or {}
    if not isinstance(sess_meta, dict):
        sess_meta = {}
    sess_status = (sess_d.get("status") or "").lower()
    sess_payment_status = (sess_d.get("payment_status") or "").lower()
    meta_tenant_id = (sess_meta.get("tenant_id") or "").strip()
    meta_plan = (sess_meta.get("plan") or "").strip()

    response_summary: Dict[str, Any] = {
        "stripe_session_id": sess_d.get("id"),
        "stripe_customer_id": sess_cust,
        "subscription_id": sess_d.get("subscription"),
        "status": sess_status,
        "payment_status": sess_payment_status,
        "metadata": sess_meta,
        "amount_total": sess_d.get("amount_total"),
        "currency": (sess_d.get("currency") or "").upper() or None,
    }

    def _log_failure(http_status: int, why: str, reason: str, extra: str = "") -> None:
        try:
            tail = f" {extra}" if extra else ""
            record_billing_api_activity(
                tenant.id,
                http_path="/billing/verify-checkout-session",
                log_kind="checkout_journey",
                request_body={
                    **safe_req,
                    "stripe_api": "stripe.checkout.Session.retrieve",
                    "stripe_api_path": "GET https://api.stripe.com/v1/checkout/sessions/:id",
                    "our_api_path": "POST /billing/verify-checkout-session",
                },
                response_body={**response_summary, "rejected_reason": reason},
                http_status=http_status,
                error_message=reason,
                summary=f"POST /billing/verify-checkout-session — rejected ({reason})",
                audience_title=why,
                audience_description=(
                    f"The customer hit the success page with session id {sid}, but the verify check rejected it: "
                    f"{reason}. The subscription was NOT activated; the user is still on the previous plan."
                    f"{tail}"
                ),
            )
        except Exception:
            pass

    # Bind to caller's customer so a stolen / replayed session id can't grant access.
    if not sess_cust or not tenant.stripe_customer_id or sess_cust != tenant.stripe_customer_id:
        _log_failure(
            403,
            "Replayed checkout session blocked",
            "Stripe customer on the session does not match the logged-in tenant",
        )
        raise HTTPException(status_code=403, detail="This Stripe checkout session does not belong to your account.")

    if meta_tenant_id and meta_tenant_id != str(tenant.id):
        _log_failure(
            403,
            "Replayed checkout session blocked",
            "metadata.tenant_id on the session does not match the logged-in tenant",
        )
        raise HTTPException(status_code=403, detail="This Stripe checkout session does not belong to your account.")

    if sess_status == "expired":
        _log_failure(410, "Stripe checkout session expired", "Session expired before payment")
        raise HTTPException(status_code=410, detail="Checkout session expired. Please start a new checkout.")

    if sess_status != "complete" or sess_payment_status != "paid":
        _log_failure(
            402,
            "Customer landed on success page but Stripe says unpaid",
            f"status={sess_status or 'unknown'}, payment_status={sess_payment_status or 'unknown'}",
            (
                " Note: Stripe often redirects to your success URL before the Checkout Session is fully "
                "`complete`/`paid` in the API. If this is a timing race, the customer can use Retry on the "
                "success page, or wait a few seconds for webhooks to finish."
            ),
        )
        raise HTTPException(status_code=402, detail="Stripe has not confirmed this payment yet.")

    if meta_plan:
        if not db.query(PlanModel).filter(PlanModel.slug == meta_plan).first():
            _log_failure(400, "Plan slug from Stripe is unknown to admin", f"Unknown plan slug: {meta_plan}")
            raise HTTPException(status_code=400, detail="The package on this session is not configured.")

    new_sub_id = sess_d.get("subscription")
    already_applied = bool(
        new_sub_id
        and tenant.stripe_subscription_id == new_sub_id
        and (tenant.subscription_plan or "free") == (meta_plan or tenant.subscription_plan)
        and isinstance(tenant.subscription_plan_snapshot, dict)
    )

    if not already_applied and meta_plan:
        eff_s = sess_meta.get("price_monthly_effective")
        lst_s = sess_meta.get("list_price_monthly")
        bpm_s = sess_meta.get("billing_period_months")
        try:
            eff_f = float(eff_s) if eff_s is not None else None
        except (TypeError, ValueError):
            eff_f = None
        try:
            lst_f = float(lst_s) if lst_s is not None else None
        except (TypeError, ValueError):
            lst_f = None
        try:
            bpm_i = int(bpm_s) if bpm_s is not None else None
        except (TypeError, ValueError):
            bpm_i = None

        co_entered = (sess_meta.get("promo_code_entered") or "").strip() or None
        promo_id_str = (sess_meta.get("promotion_id") or "").strip()
        coupon_id_str = (sess_meta.get("coupon_id") or "").strip()
        co_ccode = None
        co_pname = None
        if coupon_id_str:
            try:
                pc0 = db.query(PromoCode).filter(PromoCode.id == UUID(coupon_id_str)).first()
                if pc0:
                    co_ccode = pc0.code
            except Exception:
                pass
        if promo_id_str:
            try:
                pr0 = (
                    db.query(PackagePromotion)
                    .filter(PackagePromotion.id == UUID(promo_id_str))
                    .first()
                )
                if pr0:
                    co_pname = pr0.name
            except Exception:
                pass

        apply_subscription_snapshot(
            db,
            tenant,
            meta_plan,
            price_monthly_effective=eff_f,
            list_price_monthly=lst_f,
            billing_period_months=bpm_i,
            checkout_promo_code_entered=co_entered,
            checkout_coupon_id=coupon_id_str or None,
            checkout_coupon_code=co_ccode,
            checkout_package_promotion_id=promo_id_str or None,
            checkout_package_promotion_name=co_pname,
        )
        if isinstance(new_sub_id, str) and new_sub_id.startswith("sub_"):
            tenant.stripe_subscription_id = new_sub_id
        if isinstance(sess_cust, str) and sess_cust.startswith("cus_"):
            tenant.stripe_customer_id = sess_cust
        db.commit()
        logger.info(
            "verify-checkout-session: tenant %s upgraded to %s (session %s) ahead of webhook",
            tenant.id,
            meta_plan,
            sess_d.get("id"),
        )

    try:
        record_billing_api_activity(
            tenant.id,
            http_path="/billing/verify-checkout-session",
            log_kind="checkout_journey",
            request_body={
                **safe_req,
                "stripe_api": "stripe.checkout.Session.retrieve",
                "stripe_api_path": "GET https://api.stripe.com/v1/checkout/sessions/:id",
                "our_api_path": "POST /billing/verify-checkout-session",
            },
            response_body={**response_summary, "already_applied": already_applied},
            http_status=200,
            summary="POST /billing/verify-checkout-session — paid and verified",
            audience_title="Customer payment confirmed by Stripe",
            audience_description=(
                f"Stripe confirmed this checkout session is paid and belongs to the customer's account. "
                f"Plan {meta_plan or '(from webhook)'} is now active "
                f"({'already applied via webhook' if already_applied else 'applied during verification'}). "
                "The customer is allowed into the dashboard."
            ),
        )
    except Exception:
        pass

    return {
        "ok": True,
        "plan": meta_plan or tenant.subscription_plan,
        "billing_period_months": int(sess_meta.get("billing_period_months") or 0) or None,
        "subscription_id": new_sub_id,
        "already_applied": already_applied,
    }


_STRIPE_PK_RE = re.compile(r"^pk_(test|live)_[a-zA-Z0-9]+$")


@router.get("/stripe-key")
def get_stripe_publishable_key():
    """Return the publishable key for Stripe Elements on the frontend. Empty if not configured (checkout uses no-Stripe UI)."""
    pk = (settings.STRIPE_PUBLISHABLE_KEY or "").strip()
    sk = (settings.STRIPE_SECRET_KEY or "").strip()
    pairing_ok = stripe_publishable_secret_match(pk, sk) if pk and sk else True
    format_ok = bool(pk) and bool(_STRIPE_PK_RE.match(pk))
    if pk and not format_ok:
        logger.warning(
            "STRIPE_PUBLISHABLE_KEY does not match expected pk_(test|live)_… (alphanumeric suffix). "
            "Check for quotes, spaces, or a truncated copy in .env."
        )
    sk_ok = bool((settings.STRIPE_SECRET_KEY or "").strip())
    payload = {
        "publishable_key": pk,
        "configured": bool(pk),
        "pairing_ok": pairing_ok,
        "format_ok": format_ok,
        "hosted_checkout_available": sk_ok,
    }
    return JSONResponse(
        content=payload,
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate",
            "Pragma": "no-cache",
        },
    )


@router.post("/setup-intent")
async def create_setup_intent(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Create a Stripe SetupIntent so the frontend can collect card details via Elements."""
    if not settings.STRIPE_SECRET_KEY:
        raise HTTPException(status_code=500, detail="Stripe not configured")

    import stripe
    stripe.api_key = settings.STRIPE_SECRET_KEY

    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    if not tenant.stripe_customer_id:
        customer = stripe.Customer.create(
            email=current_user.email,
            name=tenant.name,
            metadata={"tenant_id": str(tenant.id)},
        )
        tenant.stripe_customer_id = customer.id
        db.commit()

    intent = stripe.SetupIntent.create(
        customer=tenant.stripe_customer_id,
        payment_method_types=["card"],
        metadata={"tenant_id": str(tenant.id)},
    )

    return {"client_secret": intent.client_secret}


@router.get("/checkout-bypass-eligible")
def checkout_bypass_eligible(current_user: User = Depends(get_current_user)):
    """True when this user's login email is in BILLING_BYPASS_EMAILS (checkout without Stripe)."""
    return {"eligible": email_has_subscription_bypass(current_user.email)}


@router.post("/subscribe")
async def create_subscription(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Create a Stripe Subscription using a PaymentMethod collected via Elements.
    Body: { plan, billing_period_months, payment_method_id, promo_code?, package_promotion_id? }
    For emails in BILLING_BYPASS_EMAILS, payment_method_id is omitted and no Stripe call is made.
    """
    body = await request.json()
    plan_slug = body.get("plan")
    raw_bpm = body.get("billing_period_months")
    try:
        billing_period = int(raw_bpm) if raw_bpm not in (None, "") else None
        if billing_period == 0:
            billing_period = None
    except (TypeError, ValueError):
        billing_period = None
    payment_method_id = body.get("payment_method_id")
    promo_code = (body.get("promo_code") or "").strip()
    body_package_promotion_id = (body.get("package_promotion_id") or "").strip()

    if not plan_slug:
        raise HTTPException(status_code=400, detail="plan is required")

    plans = _get_plans_dict(db)
    if plan_slug not in plans:
        raise HTTPException(status_code=400, detail=f"Invalid plan: {plan_slug}")

    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    if email_has_subscription_bypass(current_user.email):
        return _apply_subscription_without_stripe(
            db,
            current_user,
            tenant,
            plan_slug,
            billing_period,
            promo_code,
            plans,
            package_promotion_id=body_package_promotion_id or None,
        )

    if not settings.STRIPE_SECRET_KEY:
        raise HTTPException(status_code=500, detail="Stripe not configured")

    if not payment_method_id:
        raise HTTPException(status_code=400, detail="plan and payment_method_id are required")

    import stripe
    stripe.api_key = settings.STRIPE_SECRET_KEY

    if not tenant.stripe_customer_id:
        customer = stripe.Customer.create(
            email=current_user.email,
            name=tenant.name,
            metadata={"tenant_id": str(tenant.id)},
        )
        tenant.stripe_customer_id = customer.id
        db.commit()

    # Attach payment method to customer
    stripe.PaymentMethod.attach(payment_method_id, customer=tenant.stripe_customer_id)
    stripe.Customer.modify(
        tenant.stripe_customer_id,
        invoice_settings={"default_payment_method": payment_method_id},
    )

    from app.utils.billing_periods import get_stripe_allowed_billing_months_tuple

    allowed_stripe = set(get_stripe_allowed_billing_months_tuple(db))
    plan_data = plans[plan_slug]

    from app.models.plan import Plan as PlanModel
    plan_row = db.query(PlanModel).filter(PlanModel.slug == plan_slug).first()

    raw_offered = plan_data.get("billing_periods_offered")
    if isinstance(raw_offered, list) and raw_offered:
        offered_set = {int(x) for x in raw_offered if int(x) in allowed_stripe}
    else:
        offered_set = set(allowed_stripe)
    if not offered_set:
        offered_set = set(allowed_stripe)

    # Determine billing interval (must match package-offered lengths from admin)
    if billing_period is not None:
        if billing_period not in offered_set:
            raise HTTPException(
                status_code=400,
                detail=f"Billing period {billing_period} months is not available for this package",
            )
        interval_count = billing_period
    elif plan_row and getattr(plan_row, "billing_period_months", None):
        ic = int(plan_row.billing_period_months)
        interval_count = ic if ic in offered_set else min(offered_set)
    else:
        interval_count = min(offered_set)

    list_row = _list_price_for_checkout_interval(plan_data, plan_row, interval_count, db)
    sale_row = _sale_price_for_checkout_interval(plan_data, interval_count)
    price_monthly = sale_row

    # 1) Admin coupon codes (promo_codes): discount applies to (package sale × period) total, then /months.
    # 2) Package promotions (name match on this plan), from list_row.
    promo_id = ""
    applied_promo = None
    applied_coupon = None
    if promo_code:
        _, c = _checkout_coupon_effective_price(
            db, promo_code, list_row, plan_row=plan_row, interval_count=interval_count,
        )
        if c is not None:
            price_monthly, _, _ = _effective_monthly_after_admin_coupon_on_promo_total(
                c, float(list_row), float(sale_row), interval_count
            )
            applied_coupon = c

    if not applied_coupon and promo_code and plan_row:
        from app.models.package_promotion import PackagePromotion
        from app.utils.package_promotions import is_promotion_usable, compute_effective_prices_for_list_price, utc_now_naive
        now = utc_now_naive()
        promos = (
            db.query(PackagePromotion)
            .filter(PackagePromotion.plan_id == plan_row.id, PackagePromotion.is_active == True)
            .all()
        )
        for pr in promos:
            if not is_promotion_usable(pr, now):
                continue
            if pr.name.lower().replace(" ", "") == promo_code.lower().replace(" ", ""):
                price_monthly = min(
                    float(compute_effective_prices_for_list_price(pr, list_row, str(interval_count))),
                    float(sale_row),
                )
                promo_id = str(pr.id)
                applied_promo = pr
                break

    if not applied_coupon and plan_row:
        ex = body_package_promotion_id
        if not promo_id and ex:
            prx = package_promotion_by_explicit_id(db, plan_row, ex)
            if prx:
                promo_id = str(prx.id)
                applied_promo = prx
        if not promo_id:
            prx = infer_package_promotion_for_target_monthly(
                db, plan_row, interval_count, float(list_row), float(sale_row), float(price_monthly)
            )
            if prx:
                promo_id = str(prx.id)
                applied_promo = prx

    md = {
        "tenant_id": str(tenant.id),
        "plan": plan_slug,
        "list_price_monthly": str(round(float(list_row), 4)),
        "price_monthly_effective": str(round(float(price_monthly), 4)),
        "billing_period_months": str(int(interval_count)),
    }
    if promo_id:
        md["promotion_id"] = promo_id
    if applied_coupon:
        md["coupon_id"] = str(applied_coupon.id)
    if (promo_code or "").strip():
        md["promo_code_entered"] = (promo_code or "").strip()[:500]

    # Cancel existing subscription if upgrading
    if tenant.stripe_subscription_id:
        try:
            stripe.Subscription.cancel(tenant.stripe_subscription_id, prorate=True)
        except Exception as ex:
            logger.warning("Could not cancel old subscription: %s", ex)

    safe_subscribe_log = {
        "plan": plan_slug,
        "billing_period_months": interval_count,
        "promo_code": (promo_code[:120] if promo_code else None),
        "package_promotion_id": (body_package_promotion_id[:80] if body_package_promotion_id else None),
        "payment_method_present": bool(payment_method_id),
        "stripe_api": "stripe.Subscription.create",
        "stripe_api_path": "POST https://api.stripe.com/v1/subscriptions",
        "our_api_path": "POST /billing/subscribe",
    }

    try:
        # period_prices / coupon math are $/mo; Stripe recurring unit_amount = total charged each
        # billing cycle (every interval_count months), matching checkout UI: monthly × interval_count.
        cycle_total = float(price_monthly) * float(interval_count)
        _, sub_price = _stripe_product_and_price_for_plan(
            stripe,
            plan_name=plan_data["name"],
            features=list(plan_data.get("features") or []),
            unit_amount_cents=int(round(cycle_total * 100)),
            interval_count=interval_count,
            metadata={"plan": plan_slug},
        )
        subscription = stripe.Subscription.create(
            customer=tenant.stripe_customer_id,
            items=[{"price": sub_price.id}],
            default_payment_method=payment_method_id,
            metadata=md,
            expand=["latest_invoice.payment_intent"],
        )
        # Re-fetch so latest_invoice + payment_intent are reliably expanded (Create sometimes returns shallow objects).
        subscription = stripe.Subscription.retrieve(
            subscription.id,
            expand=["latest_invoice.payment_intent"],
        )
    except StripeAPIError as e:
        logger.exception("Stripe error during subscribe")
        msg = getattr(e, "user_message", None) or getattr(e, "message", None) or str(e)
        try:
            from app.services.payment_activity_log import record_billing_api_activity

            record_billing_api_activity(
                tenant.id,
                http_path="/billing/subscribe",
                request_body=safe_subscribe_log,
                response_body={"stripe_error": str(msg)[:2000]},
                http_status=400,
                error_message=str(msg)[:8000],
                summary="POST /billing/subscribe — Stripe error",
            )
        except Exception:
            pass
        raise HTTPException(status_code=400, detail=msg) from e

    # Stripe returns StripeObject (dict-like), not plain dicts — use .get on nested objects.
    li = subscription.get("latest_invoice") if hasattr(subscription, "get") else None
    if li is None:
        li = {}
    pi = li.get("payment_intent", {}) if hasattr(li, "get") else {}
    if pi is None:
        pi = {}
    pi_status = pi.get("status") if hasattr(pi, "get") else None
    client_secret = pi.get("client_secret") if hasattr(pi, "get") else None

    sub_status = subscription.get("status") if hasattr(subscription, "get") else getattr(subscription, "status", None)

    if pi_status == "succeeded" or sub_status == "active":
        # Activate immediately
        from app.services.plan_snapshot import apply_subscription_snapshot
        apply_subscription_snapshot(
            db,
            tenant,
            plan_slug,
            price_monthly_effective=price_monthly,
            list_price_monthly=list_row,
            billing_period_months=interval_count,
            checkout_promo_code_entered=(promo_code or "").strip() or None,
            checkout_coupon_id=str(applied_coupon.id) if applied_coupon else None,
            checkout_coupon_code=applied_coupon.code if applied_coupon else None,
            checkout_package_promotion_id=promo_id if promo_id else None,
            checkout_package_promotion_name=applied_promo.name if applied_promo else None,
        )
        tenant.stripe_subscription_id = subscription["id"]
        if applied_promo:
            applied_promo.redemptions_used = (applied_promo.redemptions_used or 0) + 1
        if applied_coupon:
            applied_coupon.used_count = (applied_coupon.used_count or 0) + 1
        db.commit()
        logger.info(f"Tenant {tenant.id} subscribed to {plan_slug} via in-app checkout")

        if plan_slug != "free":
            try:
                from app.services.phone_number_inventory import PhoneNumberInventoryService
                inventory = PhoneNumberInventoryService(db)
                inventory.assign_to_tenant(tenant.id)
            except Exception as e:
                logger.error(f"Failed to auto-provision phone for {tenant.id}: {e}")

        try:
            from app.services.payment_activity_log import record_billing_api_activity

            record_billing_api_activity(
                tenant.id,
                http_path="/billing/subscribe",
                request_body=safe_subscribe_log,
                response_body={"status": "active", "subscription_id": subscription["id"]},
                http_status=200,
                summary="POST /billing/subscribe — subscription active",
                audience_title="Subscription is active — payment went through",
                audience_description=(
                    f"The customer’s card was charged and their subscription to {plan_data.get('name') or plan_slug} is now active in Stripe. "
                    f"They are billed every {interval_count} month(s). Their plan limits apply on the dashboard."
                ),
            )
        except Exception:
            pass

        return {"status": "active", "subscription_id": subscription["id"]}

    elif pi_status == "requires_action":
        try:
            from app.services.payment_activity_log import record_billing_api_activity

            record_billing_api_activity(
                tenant.id,
                http_path="/billing/subscribe",
                request_body=safe_subscribe_log,
                response_body={
                    "status": "requires_action",
                    "subscription_id": subscription["id"],
                    "has_client_secret": bool(client_secret),
                },
                http_status=200,
                summary="POST /billing/subscribe — requires_action",
                audience_title="Bank asked for extra card verification (3D Secure)",
                audience_description=(
                    "The card issuer requires an extra authentication step (for example SMS or banking app). "
                    "The customer should complete that step; no charge is final until they do."
                ),
            )
        except Exception:
            pass
        return {
            "status": "requires_action",
            "client_secret": client_secret,
            "subscription_id": subscription["id"],
        }
    else:
        try:
            from app.services.payment_activity_log import record_billing_api_activity

            record_billing_api_activity(
                tenant.id,
                http_path="/billing/subscribe",
                request_body=safe_subscribe_log,
                response_body={
                    "status": pi_status or sub_status or "incomplete",
                    "subscription_id": subscription["id"],
                },
                http_status=200,
                summary="POST /billing/subscribe — incomplete / pending",
                audience_title="Subscription started but payment is still pending",
                audience_description=(
                    "Stripe created the subscription, but the first payment is not complete yet (for example still processing). "
                    "Check Stripe for this subscription id if the customer says they paid."
                ),
            )
        except Exception:
            pass
        return {
            "status": pi_status or sub_status or "incomplete",
            "subscription_id": subscription["id"],
        }


@router.post("/validate-promo")
async def validate_promo_code(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Validate checkout discount: Admin coupon code (promo_codes) first, then package promotion name match.
    Body: { plan, promo_code }
    Returns the discounted price if valid.
    """
    body = await request.json()
    plan_slug = body.get("plan", "").strip()
    promo_code = body.get("promo_code", "").strip()

    if not plan_slug or not promo_code:
        raise HTTPException(status_code=400, detail="plan and coupon code are required")

    from app.models.plan import Plan as PlanModel
    from app.models.package_promotion import PackagePromotion
    from app.utils.package_promotions import is_promotion_usable, compute_effective_prices_for_list_price, utc_now_naive

    plans_ctx = _get_plans_dict(db)
    plan_data = plans_ctx.get(plan_slug)
    plan_row = db.query(PlanModel).filter(PlanModel.slug == plan_slug).first()
    if not plan_row or not plan_data:
        raise HTTPException(status_code=404, detail="Plan not found")

    bpp = getattr(plan_row, "billing_period_pricing", None) or {}
    if not isinstance(bpp, dict):
        bpp = {}
    offered = _billing_periods_offered_from_bpp(bpp, db)
    # 1-month list price always exists in snapshots; allow validating promos against that row.
    offered_set = set(offered) | {1}
    billing_period = body.get("billing_period") or body.get("billing_period_months")
    if billing_period is None:
        billing_period = offered[0] if offered else 1
    try:
        billing_period = int(billing_period)
    except (TypeError, ValueError):
        billing_period = offered[0] if offered else 1
    if billing_period not in offered_set:
        raise HTTPException(
            status_code=400,
            detail=f"Billing period {billing_period} months is not available for this package",
        )
    # Same list $/mo as GET /billing/plans + POST /billing/subscribe (period_list_prices / bpp rules).
    list_m = float(_list_price_for_checkout_interval(plan_data, plan_row, billing_period, db))
    sale_m = float(_sale_price_for_checkout_interval(plan_data, billing_period))

    _, coupon = _checkout_coupon_effective_price(
        db, promo_code, list_m, plan_row=plan_row, interval_count=billing_period,
    )
    if coupon is not None:
        eff_final, savings_pm, savings_cycle = _effective_monthly_after_admin_coupon_on_promo_total(
            coupon, list_m, sale_m, billing_period
        )
        out = {
            "valid": True,
            "promo_kind": "admin_coupon",
            "promo_name": coupon.code,
            "discount_amount": round(savings_pm, 2),
            "discount_off_cycle": round(savings_cycle, 2),
            "effective_price": round(eff_final, 2),
            "original_price": list_m,
        }
        dt = (coupon.discount_type or "percent").strip().lower()
        if dt in ("percent", "percentage", "pct") and coupon.discount_value is not None:
            out["discount_percent"] = float(coupon.discount_value)
        try:
            from app.services.payment_activity_log import record_billing_api_activity

            record_billing_api_activity(
                current_user.tenant_id,
                http_path="/billing/validate-promo",
                log_kind="checkout_journey",
                    request_body={
                        "plan": plan_slug,
                        "billing_period_months": billing_period,
                        "promo_kind": "admin_coupon",
                        "stripe_api": "none (internal DB lookup)",
                        "stripe_api_path": "none",
                        "our_api_path": "POST /billing/validate-promo",
                    },
                response_body={"valid": True, "coupon_code": (coupon.code or "")[:80]},
                http_status=200,
                summary="POST /billing/validate-promo — admin coupon accepted",
                audience_title="Customer checked a discount code (accepted)",
                audience_description=(
                    f"They entered admin coupon “{coupon.code}” for {plan_data.get('name') or plan_slug}. "
                    f"Billing every {billing_period} month(s). "
                    f"Estimated savings this billing period: about US ${round(savings_cycle, 2):.2f} off the total after any package promotion."
                ),
            )
        except Exception:
            pass
        return out

    block = _promo_checkout_block_reason(
        db, promo_code, plan_slug=plan_slug, billing_period_months=billing_period,
    )
    if block:
        return {"valid": False, "message": block}

    now = utc_now_naive()
    promos = (
        db.query(PackagePromotion)
        .filter(PackagePromotion.plan_id == plan_row.id, PackagePromotion.is_active == True)
        .all()
    )

    for pr in promos:
        if not is_promotion_usable(pr, now):
            continue
        if pr.name.lower().replace(" ", "") == promo_code.lower().replace(" ", ""):
            eff_m = float(compute_effective_prices_for_list_price(pr, list_m, str(billing_period)))
            eff_final = min(eff_m, sale_m)
            discount_amount = list_m - eff_final
            bp = max(1, int(billing_period))
            off_cycle = max(0.0, float(sale_m) * bp - float(eff_final) * bp)
            out_pkg = {
                "valid": True,
                "promo_kind": "package_promotion",
                "package_promotion_id": str(pr.id),
                "promo_name": pr.name,
                "discount_amount": round(discount_amount, 2),
                "discount_off_cycle": round(off_cycle, 2),
                "effective_price": round(eff_final, 2),
                "original_price": list_m,
            }
            try:
                from app.services.payment_activity_log import record_billing_api_activity

                record_billing_api_activity(
                    current_user.tenant_id,
                    http_path="/billing/validate-promo",
                    log_kind="checkout_journey",
                    request_body={
                        "plan": plan_slug,
                        "billing_period_months": billing_period,
                        "promo_kind": "package_promotion",
                        "stripe_api": "none (internal DB lookup)",
                        "stripe_api_path": "none",
                        "our_api_path": "POST /billing/validate-promo",
                    },
                    response_body={"valid": True, "promotion_name": (pr.name or "")[:200]},
                    http_status=200,
                    summary="POST /billing/validate-promo — package promotion matched",
                    audience_title="Customer matched a package promotion (accepted)",
                    audience_description=(
                        f"They typed the promotion name for “{pr.name}” on {plan_data.get('name') or plan_slug}. "
                        f"Billing every {billing_period} month(s). "
                        f"Estimated savings vs list price: about US ${round(off_cycle, 2):.2f} for this billing period."
                    ),
                )
            except Exception:
                pass
            return out_pkg

    return {"valid": False, "message": "Invalid or expired coupon code"}


@router.post("/checkout-journey")
async def checkout_journey_event(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Client-side checkout funnel steps (opened page, changed billing length, going to Stripe, etc.).
    Stored for the admin order Log/history in plain language.
    """
    body = await request.json()
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="JSON body required")
    step = (body.get("step") or "").strip()
    if not step or len(step) > 80:
        raise HTTPException(status_code=400, detail="step is required")

    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    _STEP_STRIPE_API_MAP = {
        "checkout_opened":         ("none (page view)",                                    "none",                                                    "POST /billing/checkout-journey"),
        "going_to_stripe":         ("stripe.checkout.Session (redirect to Stripe)",        "GET https://checkout.stripe.com/pay/:session_id",         "POST /billing/checkout-journey"),
        "stripe_returned_success": ("none (URL return, pending verify)",                   "none",                                                    "POST /billing/checkout-journey"),
        "stripe_returned_cancel":  ("none (URL return, cancelled)",                        "none",                                                    "POST /billing/checkout-journey"),
        "billing_period_changed":  ("none (UI change)",                                    "none",                                                    "POST /billing/checkout-journey"),
        "promo_applied":           ("none (UI promo entry)",                               "none",                                                    "POST /billing/checkout-journey"),
        "promo_invalid":           ("none (UI promo entry)",                               "none",                                                    "POST /billing/checkout-journey"),
        "checkout_abandoned_hint": ("none (page leave)",                                   "none",                                                    "POST /billing/checkout-journey"),
        "subscribe_started":       ("stripe.PaymentMethod + stripe.Subscription.create",   "POST https://api.stripe.com/v1/subscriptions",            "POST /billing/subscribe"),
        "subscribe_failed":        ("stripe.Subscription.create (declined)",               "POST https://api.stripe.com/v1/subscriptions",            "POST /billing/subscribe"),
        "subscribe_requires_action": ("stripe.PaymentIntent (requires_action / 3DS)",      "GET https://api.stripe.com/v1/payment_intents/:id",       "POST /billing/subscribe"),
    }
    _step_entry = _STEP_STRIPE_API_MAP.get(step, ("none (client journey step)", "none", "POST /billing/checkout-journey"))
    safe = {
        "step": step,
        "plan_slug": (str(body.get("plan_slug") or body.get("plan") or "").strip()[:120] or None),
        "billing_period_months": body.get("billing_period_months"),
        "promo_code_preview": (str(body.get("promo_code_preview") or "").strip()[:80] or None),
        "package_promotion_id": (str(body.get("package_promotion_id") or "").strip()[:80] or None),
        "note": (str(body.get("note") or "").strip()[:500] or None),
        "stripe_api": _step_entry[0],
        "stripe_api_path": _step_entry[1],
        "our_api_path": _step_entry[2],
    }
    from app.services.payment_activity_log import narrate_checkout_journey_step, record_billing_api_activity

    title, story = narrate_checkout_journey_step(step, safe)
    try:
        record_billing_api_activity(
            tenant.id,
            http_path="/billing/checkout-journey",
            log_kind="checkout_journey",
            request_body=safe,
            response_body={"ok": True},
            http_status=200,
            summary=f"Checkout journey: {step}",
            audience_title=title,
            audience_description=story,
        )
    except Exception:
        pass
    return {"ok": True}


@router.post("/auto-renewal")
async def set_auto_renewal(
    enabled: bool = Query(..., description="True to turn on, False to turn off"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Turn auto-renewal on (enabled=True) or off (enabled=False). Off = cancel at period end."""
    if not settings.STRIPE_SECRET_KEY:
        raise HTTPException(status_code=500, detail="Stripe not configured")

    import stripe
    stripe.api_key = settings.STRIPE_SECRET_KEY

    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    if not tenant or not tenant.stripe_subscription_id:
        raise HTTPException(status_code=400, detail="No active subscription")

    stripe.Subscription.modify(
        tenant.stripe_subscription_id,
        cancel_at_period_end=not enabled,
    )
    return {"auto_renewal": enabled}


@router.post("/portal")
async def create_billing_portal(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Create a Stripe billing portal session."""
    if not settings.STRIPE_SECRET_KEY:
        raise HTTPException(status_code=500, detail="Stripe not configured")

    import stripe
    stripe.api_key = settings.STRIPE_SECRET_KEY

    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    if not tenant or not tenant.stripe_customer_id:
        raise HTTPException(status_code=400, detail="No billing account found")

    session = stripe.billing_portal.Session.create(
        customer=tenant.stripe_customer_id,
        return_url=f"{settings.FRONTEND_URL}/billing",
    )

    return {"portal_url": session.url}


@router.post("/webhook")
async def stripe_webhook(request: Request, db: Session = Depends(get_db)):
    """Handle Stripe webhook events."""
    if not settings.STRIPE_SECRET_KEY or not settings.STRIPE_WEBHOOK_SECRET:
        raise HTTPException(status_code=500, detail="Stripe not configured")

    import stripe
    stripe.api_key = settings.STRIPE_SECRET_KEY

    payload = await request.body()
    sig_header = request.headers.get("stripe-signature", "")

    try:
        event = stripe.Webhook.construct_event(
            payload, sig_header, settings.STRIPE_WEBHOOK_SECRET
        )
    except (ValueError, stripe.error.SignatureVerificationError):
        raise HTTPException(status_code=400, detail="Invalid webhook")

    # Tenant we already matched in this request — ensures activity logs (e.g. cancel) attach after DB changes.
    webhook_tenant_hint: Optional[UUID] = None

    if event["type"] == "checkout.session.completed":
        session = event["data"]["object"]
        meta = session.get("metadata") or {}
        tenant_id_raw = meta.get("tenant_id")
        plan = meta.get("plan")

        tenant_uuid: Optional[UUID] = None
        if tenant_id_raw:
            try:
                tenant_uuid = UUID(str(tenant_id_raw))
            except (ValueError, TypeError):
                tenant_uuid = None

        if tenant_uuid and plan:
            tenant = db.query(Tenant).filter(Tenant.id == tenant_uuid).first()
            if tenant:
                webhook_tenant_hint = tenant.id
                from app.models.plan import Plan as PlanModel
                from app.services.plan_snapshot import apply_subscription_snapshot
                from app.models.package_promotion import PackagePromotion
                from app.models.promo_code import PromoCode

                if not db.query(PlanModel).filter(PlanModel.slug == plan).first():
                    logger.error(
                        "checkout.session.completed: unknown plan slug %r — tenant %s not updated. Add a Plan with this slug in Admin → Packages.",
                        plan,
                        tenant_uuid,
                    )
                else:
                    eff_s = meta.get("price_monthly_effective")
                    lst_s = meta.get("list_price_monthly")
                    bpm_s = meta.get("billing_period_months")
                    try:
                        eff_f = float(eff_s) if eff_s is not None else None
                    except (TypeError, ValueError):
                        eff_f = None
                    try:
                        lst_f = float(lst_s) if lst_s is not None else None
                    except (TypeError, ValueError):
                        lst_f = None
                    try:
                        bpm_i = int(bpm_s) if bpm_s is not None else None
                    except (TypeError, ValueError):
                        bpm_i = None

                    co_entered = (meta.get("promo_code_entered") or "").strip() or None
                    promo_id_str = (meta.get("promotion_id") or "").strip()
                    coupon_id_str = (meta.get("coupon_id") or "").strip()
                    co_ccode = None
                    co_pname = None
                    if coupon_id_str:
                        try:
                            pc0 = db.query(PromoCode).filter(PromoCode.id == UUID(coupon_id_str)).first()
                            if pc0:
                                co_ccode = pc0.code
                        except Exception:
                            pass
                    if promo_id_str:
                        try:
                            pr0 = (
                                db.query(PackagePromotion)
                                .filter(PackagePromotion.id == UUID(promo_id_str))
                                .first()
                            )
                            if pr0:
                                co_pname = pr0.name
                        except Exception:
                            pass

                    apply_subscription_snapshot(
                        db,
                        tenant,
                        plan,
                        price_monthly_effective=eff_f,
                        list_price_monthly=lst_f,
                        billing_period_months=bpm_i,
                        checkout_promo_code_entered=co_entered,
                        checkout_coupon_id=coupon_id_str or None,
                        checkout_coupon_code=co_ccode,
                        checkout_package_promotion_id=promo_id_str or None,
                        checkout_package_promotion_name=co_pname,
                    )
                    tenant.stripe_subscription_id = session.get("subscription")
                    # So later webhooks (e.g. subscription.deleted) can resolve tenant by stripe_customer_id.
                    sess_cust = session.get("customer")
                    if sess_cust:
                        cid = (
                            sess_cust
                            if isinstance(sess_cust, str)
                            else (sess_cust.get("id") if isinstance(sess_cust, dict) else None)
                        )
                        if isinstance(cid, str) and cid.startswith("cus_"):
                            if not tenant.stripe_customer_id or tenant.stripe_customer_id != cid:
                                tenant.stripe_customer_id = cid
                    if promo_id_str:
                        try:
                            pr = (
                                db.query(PackagePromotion)
                                .filter(PackagePromotion.id == UUID(promo_id_str))
                                .first()
                            )
                            if pr:
                                pr.redemptions_used = (pr.redemptions_used or 0) + 1
                        except Exception as ex:
                            logger.warning("Could not increment promotion redemption: %s", ex)
                    if coupon_id_str:
                        try:
                            pc = db.query(PromoCode).filter(PromoCode.id == UUID(coupon_id_str)).first()
                            if pc:
                                pc.used_count = (pc.used_count or 0) + 1
                        except Exception as ex:
                            logger.warning("Could not increment coupon usage: %s", ex)
                    db.commit()
                    new_sub_id = session.get("subscription")
                    if new_sub_id and tenant.stripe_customer_id:
                        try:
                            for sub in stripe.Subscription.list(
                                customer=tenant.stripe_customer_id, limit=100
                            ).auto_paging_iter():
                                st = getattr(sub, "status", None) or ""
                                if sub.id == new_sub_id or st in ("canceled", "incomplete_expired"):
                                    continue
                                try:
                                    stripe.Subscription.cancel(sub.id, prorate=True)
                                    logger.info(
                                        "Cancelled prior Stripe subscription %s for tenant %s (keeping %s)",
                                        sub.id,
                                        tenant.id,
                                        new_sub_id,
                                    )
                                except Exception as ex:
                                    logger.warning(
                                        "Could not cancel prior subscription %s: %s", sub.id, ex
                                    )
                        except Exception as ex:
                            logger.warning("Could not list/cancel duplicate subscriptions: %s", ex)

                    logger.info("Tenant %s upgraded to %s (snapshot frozen)", tenant.id, plan)

                    # Auto-provision phone number for paid plans
                    if plan != "free":
                        try:
                            from app.services.phone_number_inventory import PhoneNumberInventoryService
                            inventory = PhoneNumberInventoryService(db)
                            phone_number = inventory.assign_to_tenant(tenant.id)
                            logger.info(
                                "Auto-provisioned phone number %s for tenant %s on %s subscription",
                                phone_number.phone_number,
                                tenant.id,
                                plan,
                            )
                        except Exception as e:
                            logger.error("Failed to auto-provision phone number for tenant %s: %s", tenant.id, e)
                            # Don't fail the webhook - mark as pending
                            tenant.phone_number_status = "pending"
                            db.commit()

    elif event["type"] == "customer.subscription.deleted":
        subscription = event["data"]["object"]
        tenant = db.query(Tenant).filter(
            Tenant.stripe_subscription_id == subscription["id"]
        ).first()
        if tenant:
            webhook_tenant_hint = tenant.id
            tenant.subscription_plan = "free"
            tenant.stripe_subscription_id = None
            tenant.subscription_plan_snapshot = None
            tenant.subscription_entitlement_id = None

            # Release phone number with grace period (30 days)
            try:
                from app.services.phone_number_inventory import PhoneNumberInventoryService
                inventory = PhoneNumberInventoryService(db)
                inventory.release_from_tenant(tenant.id, grace_period_days=30)
                logger.info(f"Tenant {tenant.id} subscription cancelled, phone number scheduled for release")
            except Exception as e:
                logger.error(f"Failed to release phone number for tenant {tenant.id}: {e}")
            
            db.commit()
            logger.info(f"Tenant {tenant.id} subscription cancelled")
    
    elif event["type"] == "customer.subscription.updated":
        # Handle plan upgrades/downgrades
        subscription = event["data"]["object"]
        tenant = db.query(Tenant).filter(
            Tenant.stripe_subscription_id == subscription["id"]
        ).first()
        if tenant:
            webhook_tenant_hint = tenant.id
            # Subscription status changed (e.g., active, past_due, canceled)
            status = subscription.get("status")
            plan = subscription.get("metadata", {}).get("plan") or tenant.subscription_plan
            
            if status == "active":
                # Ensure phone number is assigned for paid plans
                if plan != "free" and not tenant.auto_provisioned_phone_number_id:
                    try:
                        from app.services.phone_number_inventory import PhoneNumberInventoryService
                        inventory = PhoneNumberInventoryService(db)
                        phone_number = inventory.assign_to_tenant(tenant.id)
                        logger.info(f"Assigned phone number to tenant {tenant.id} on subscription update")
                    except Exception as e:
                        logger.error(f"Failed to assign phone number on subscription update: {e}")
                # Update plan if changed (freeze new snapshot for upgrades/downgrades)
                if plan != tenant.subscription_plan:
                    from app.services.plan_snapshot import apply_subscription_snapshot
                    apply_subscription_snapshot(db, tenant, plan)
                    logger.info(f"Tenant {tenant.id} plan updated to {plan} (snapshot refreshed)")
            elif status in ["past_due", "unpaid", "canceled"]:
                # Don't release number immediately - let grace period handle it
                # But mark subscription as inactive
                if status == "canceled":
                    tenant.subscription_plan = "free"
                    tenant.subscription_plan_snapshot = None
                    tenant.subscription_entitlement_id = None
                    logger.info(f"Tenant {tenant.id} subscription canceled, phone number will be released after grace period")
            
            db.commit()
    
    elif event["type"] == "invoice.payment_succeeded":
        inv_obj = event["data"]["object"]
        subscription = inv_obj.get("subscription")
        cust_id = inv_obj.get("customer")
        # If checkout.webhook missed DB update, reconcile from this paid invoice's subscription.
        if cust_id and subscription:
            tenant = db.query(Tenant).filter(Tenant.stripe_customer_id == str(cust_id)).first()
            if tenant:
                webhook_tenant_hint = tenant.id
            if tenant and (
                (tenant.subscription_plan or "free") == "free"
                or tenant.subscription_plan_snapshot is None
                or not tenant.stripe_subscription_id
            ):
                try:
                    from app.services.stripe_tenant_sync import sync_tenant_plan_from_stripe

                    if sync_tenant_plan_from_stripe(
                        db, tenant, prefer_subscription_id=str(subscription)
                    ):
                        logger.info(
                            "invoice.payment_succeeded: synced tenant %s from subscription %s",
                            tenant.id,
                            subscription,
                        )
                except Exception as ex:
                    logger.warning("invoice.payment_succeeded sync: %s", ex)
        if subscription:
            tenant = db.query(Tenant).filter(
                Tenant.stripe_subscription_id == subscription
            ).first()
            if tenant:
                webhook_tenant_hint = tenant.id
                # Usage resets automatically via month_year tracking, but log renewal
                logger.info(f"Tenant {tenant.id} subscription renewed successfully")
    
    elif event["type"] == "customer.subscription.payment_failed":
        # Payment failed - mark as past_due, allow grace period
        subscription = event["data"]["object"]
        tenant = db.query(Tenant).filter(
            Tenant.stripe_subscription_id == subscription["id"]
        ).first()
        if tenant:
            webhook_tenant_hint = tenant.id
            # Don't downgrade immediately - Stripe will retry
            # After 3 failed attempts, Stripe sends subscription.deleted
            logger.warning(f"Payment failed for tenant {tenant.id}, subscription {subscription['id']}")
            # Optionally: Send email notification (use Stripe's built-in emails)

    elif event["type"] == "charge.refunded":
        charge = event["data"]["object"]
        if isinstance(charge, dict):
            cus = charge.get("customer")
            if isinstance(cus, dict):
                cus = cus.get("id")
            if isinstance(cus, str) and cus.startswith("cus_"):
                t = db.query(Tenant).filter(Tenant.stripe_customer_id == cus).first()
                if t:
                    webhook_tenant_hint = t.id

    elif event["type"] == "refund.created":
        ref0 = event["data"]["object"]
        if isinstance(ref0, dict):
            ch0 = ref0.get("charge")
            ch_id = ch0 if isinstance(ch0, str) else (ch0.get("id") if isinstance(ch0, dict) else None)
            if isinstance(ch_id, str) and ch_id.startswith("ch_") and settings.STRIPE_SECRET_KEY:
                try:
                    ch_obj = stripe.Charge.retrieve(ch_id)
                    cus = ch_obj.get("customer") if isinstance(ch_obj, dict) else getattr(ch_obj, "customer", None)
                    if isinstance(cus, dict):
                        cus = cus.get("id")
                    if isinstance(cus, str) and cus.startswith("cus_"):
                        t = db.query(Tenant).filter(Tenant.stripe_customer_id == cus).first()
                        if t:
                            webhook_tenant_hint = t.id
                except Exception as ex:
                    logger.debug("refund.created: could not resolve tenant via Charge.retrieve: %s", ex)

    # Persist webhook payload + handler outcome for admin order logs (own DB session).
    try:
        from app.services.payment_activity_log import record_stripe_webhook_event

        def _event_to_dict(ev):
            if isinstance(ev, dict):
                return ev
            if hasattr(ev, "to_dict"):
                return ev.to_dict()
            try:
                return dict(ev)
            except Exception:
                return {"_repr": str(ev)[:8000]}

        ev_dict = _event_to_dict(event)
        record_stripe_webhook_event(
            ev_dict,
            handler_result={"source": "billing.stripe_webhook", "status": "ok"},
            tenant_id_hint=webhook_tenant_hint,
        )
        try:
            from app.services.order_status_history import sync_refund_order_status_from_stripe_event

            sync_refund_order_status_from_stripe_event(ev_dict, tenant_id_hint=webhook_tenant_hint)
        except Exception as refund_hist_exc:
            logger.warning("Stripe webhook order status history (refund) skipped: %s", refund_hist_exc)
    except Exception as log_exc:
        logger.warning("Stripe webhook activity log skipped: %s", log_exc)

    return {"status": "ok"}


@router.get("/summary")
def get_billing_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get billing summary: spending, balance, auto-renewal from Stripe."""
    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    if not tenant:
        return {"spending": 0, "current_balance": 0, "auto_renewal": False, "next_billing_date": None}

    result = {
        "spending": 0,
        "current_balance": 0,
        "auto_renewal": False,
        "next_billing_date": None,
    }

    if not settings.STRIPE_SECRET_KEY or not tenant.stripe_customer_id:
        return result

    import stripe
    stripe.api_key = settings.STRIPE_SECRET_KEY

    try:
        # Get subscription info
        if tenant.stripe_subscription_id:
            sub = stripe.Subscription.retrieve(tenant.stripe_subscription_id)
            result["auto_renewal"] = sub.get("cancel_at_period_end") is False
            if sub.get("current_period_end"):
                from datetime import datetime
                result["next_billing_date"] = datetime.fromtimestamp(sub["current_period_end"]).strftime("%Y-%m-%d")

        # Upcoming invoice (next charge amount)
        try:
            upcoming = stripe.Invoice.upcoming(customer=tenant.stripe_customer_id)
            result["spending"] = (upcoming.get("amount_due", 0) or 0) / 100
        except stripe.error.InvoiceError:
            pass

        # Customer balance (credits)
        customer = stripe.Customer.retrieve(tenant.stripe_customer_id)
        result["current_balance"] = -(customer.get("balance", 0) or 0) / 100  # Stripe balance is negative for credit
    except Exception as e:
        logger.warning(f"Failed to fetch Stripe billing summary: {e}")

    return result


@router.get("/usage")
def get_usage(
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Get current month usage summary for the tenant."""
    from app.services.usage_service import UsageService
    usage_service = UsageService(db)
    return usage_service.get_usage_summary(tenant_id)
