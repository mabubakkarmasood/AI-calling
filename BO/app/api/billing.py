"""
Stripe billing endpoints for SaaS subscription management.
"""
import logging
import re
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Set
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
    promotion_matches_entered_code,
    package_promotion_block_reason,
    resolve_checkout_package_promotion,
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
    """True if this login email may activate plans without Stripe (see BILLING_BYPASS_EMAILS).

    Off unless the deployment sets ALLOW_EMAIL_ACCESS_OVERRIDES, so a leaked or
    stale env list cannot hand out paid plans in production.
    """
    if not email or not isinstance(email, str):
        return False
    if email.strip().lower() not in _subscription_bypass_emails():
        return False
    from app.utils.full_platform import email_overrides_enabled

    if not email_overrides_enabled():
        logger.warning(
            "Ignoring BILLING_BYPASS_EMAILS for %s: set ALLOW_EMAIL_ACCESS_OVERRIDES=true to allow it.",
            email,
        )
        return False
    return True


def _checkout_subscription_line_item(
    *,
    plan_slug: str,
    plan_name: str,
    features: list,
    unit_amount_cents: int,
    interval_count: int,
) -> Dict[str, Any]:
    """
    One Checkout ``line_items`` entry with inline ``price_data`` for subscription mode.

    Avoids separate ``Product.create`` + ``Price.create`` calls: Stripe creates the Product and
    Price implicitly when the Checkout Session is created (one round-trip fewer to Stripe).
    """
    desc = ", ".join(str(x) for x in (features or [])[:8])
    if len(desc) > 500:
        desc = desc[:497] + "..."
    item: Dict[str, Any] = {
        "quantity": 1,
        "price_data": {
            "currency": "usd",
            "unit_amount": int(unit_amount_cents),
            "recurring": {
                "interval": "month",
                "interval_count": int(interval_count),
            },
            "product_data": {
                "name": f"AI Caller - {plan_name}",
                "metadata": {"plan": str(plan_slug)},
            },
        },
    }
    if desc:
        item["price_data"]["product_data"]["description"] = desc
    return item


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

    if not applied_coupon and plan_row:
        applied_promo, _ = resolve_checkout_package_promotion(
            db,
            plan_row,
            plan_data,
            interval_count,
            float(list_row),
            float(sale_row),
            float(sale_row),
            raw_promo=promo_code,
            explicit_id=package_promotion_id or "",
        )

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
    Pre-discount list $/mo for this billing length - must match GET /billing/plans ``period_list_prices``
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
    Admin -> Promotions -> Coupon codes (promo_codes table).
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
    from app.utils.checkout_coupon import apply_admin_coupon_to_post_promo_cycle_total

    return apply_admin_coupon_to_post_promo_cycle_total(
        coupon, post_promo_cycle_total, billing_period_months
    )


def _effective_monthly_after_admin_coupon_on_promo_total(
    coupon,
    list_m: float,
    sale_m: float,
    months: int,
) -> tuple[float, float, float]:
    from app.utils.checkout_coupon import effective_monthly_after_admin_coupon_on_promo_total

    return effective_monthly_after_admin_coupon_on_promo_total(coupon, list_m, sale_m, months)


def _billing_periods_offered_from_bpp(bpp: dict, db: Session) -> list[int]:
    """
    Which renewal lengths the package sells (admin Packages -> billing lengths checkboxes).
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
    """Active packages from DB only. Returns {} if none - no hardcoded Starter/Pro/Enterprise."""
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
            # List (pre-promo) per billing length - for UI: compare vs period_prices (sale)
            base["period_list_prices"] = {str(k): float(v) for k, v in list_period.items()}
            # Hero price on cards = 1-month billing only (matches "1 month" row; not min across 3/9/12)
            base["price_monthly"] = float(base["period_prices"].get("1", eff_m))
            base["regular_price_monthly"] = float(base["period_list_prices"].get("1", regular_m))
            base["billing_periods_offered"] = _billing_periods_offered_from_bpp(bpp, db)
            result[p.slug] = base
        return result
    # No active packages in admin - do not inject hardcoded Starter/Pro/Enterprise. Billing UI can show Free only.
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


@router.post("/create-addon-checkout")
async def create_addon_checkout_session(
    addon_slug: str = Query(..., min_length=1),
    qty: int = Query(1, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Stripe one-time checkout for chat token addon packs."""
    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    try:
        from app.services.chat_token_billing import create_addon_checkout_session as _create

        result = _create(db, tenant, addon_slug, qty=qty, user_email=current_user.email)
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error("addon checkout failed: %s", e, exc_info=True)
        raise HTTPException(status_code=400, detail="Could not start addon checkout")


@router.post("/verify-addon-checkout")
async def verify_addon_checkout_session(
    session_id: str = Query(..., min_length=4, max_length=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Verify a paid addon checkout and credit tokens (fallback if webhook is delayed)."""
    if not settings.STRIPE_SECRET_KEY:
        raise HTTPException(status_code=500, detail="Stripe not configured")
    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    import stripe

    stripe.api_key = settings.STRIPE_SECRET_KEY
    sid = session_id.strip()
    if not sid.startswith("cs_"):
        raise HTTPException(status_code=400, detail="Invalid session id")

    try:
        session = stripe.checkout.Session.retrieve(sid)
    except Exception as exc:
        raise HTTPException(status_code=404, detail="Checkout session not found") from exc

    sess_d = session.to_dict() if hasattr(session, "to_dict") else dict(session)
    meta = sess_d.get("metadata") or {}
    if meta.get("checkout_type") != "addon":
        raise HTTPException(status_code=400, detail="Not an addon checkout session")
    if (sess_d.get("payment_status") or "").lower() != "paid":
        raise HTTPException(status_code=402, detail="Payment not confirmed yet")

    sess_cust = sess_d.get("customer")
    if isinstance(sess_cust, dict):
        sess_cust = sess_cust.get("id")
    if tenant.stripe_customer_id and sess_cust != tenant.stripe_customer_id:
        raise HTTPException(status_code=403, detail="Session does not belong to your account")

    from app.services.chat_token_billing import apply_addon_checkout_session

    result = apply_addon_checkout_session(db, tenant, sess_d, meta)
    return {"status": "ok", **result}


@router.post("/create-checkout")
async def create_checkout_session(
    plan: str,
    billing_period_months: int | None = Query(None, description="1, 3, 9, or 12 - must be offered for this package"),
    promo_code: str | None = Query(None, description="Admin coupon code or package promotion name (same as /subscribe)"),
    package_promotion_id: str | None = Query(
        None,
        description="Optional UUID of a package promotion on this plan (stored in Stripe metadata when valid)",
    ),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Create a Stripe-hosted Checkout session (customer pays on stripe.com - no card fields on our site)."""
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

    if not applied_coupon and plan_row:
        from app.utils.package_promotions import compute_effective_prices_for_list_price

        applied_promo, promo_id = resolve_checkout_package_promotion(
            db,
            plan_row,
            plan_data,
            interval_count,
            float(list_row),
            float(sale_row),
            float(price_monthly),
            raw_promo=raw_promo,
            explicit_id=package_promotion_id or "",
        )
        if applied_promo:
            price_monthly = min(
                float(
                    compute_effective_prices_for_list_price(
                        applied_promo, list_row, str(interval_count)
                    )
                ),
                float(sale_row),
            )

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
        md["package_promotion_id"] = promo_id
    if applied_coupon:
        md["coupon_id"] = str(applied_coupon.id)
    if raw_promo:
        md["promo_code_entered"] = raw_promo[:500]

    subscription_line_item = _checkout_subscription_line_item(
        plan_slug=plan,
        plan_name=plan_data["name"],
        features=list(plan_data.get("features") or []),
        unit_amount_cents=int(round(cycle_total_checkout * 100)),
        interval_count=interval_count,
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
            line_items=[subscription_line_item],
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
                summary="GET /billing/create-checkout - Stripe session error",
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
                    "line_items": [
                        {
                            "price_data": {
                                "currency": "usd",
                                "unit_amount_cents": int(round(cycle_total_checkout * 100)),
                                "recurring_interval": "month",
                                "recurring_interval_count": int(interval_count),
                                "product_name": f"AI Caller - {plan_data.get('name') or plan}",
                            }
                        }
                    ],
                },
            },
            response_body={
                "stripe_session_id": session.id,
                "stripe_customer_id": tenant.stripe_customer_id,
                "subscription": session.get("subscription") if isinstance(session, dict) else getattr(session, "subscription", None),
                "checkout_url": session.url[:500] + ("..." if len(session.url) > 500 else ""),
                "expires_at": session.get("expires_at") if isinstance(session, dict) else getattr(session, "expires_at", None),
                "payment_status": session.get("payment_status") if isinstance(session, dict) else getattr(session, "payment_status", None),
                "status": session.get("status") if isinstance(session, dict) else getattr(session, "status", None),
                "amount_total": session.get("amount_total") if isinstance(session, dict) else getattr(session, "amount_total", None),
                "currency": session.get("currency") if isinstance(session, dict) else getattr(session, "currency", None),
            },
            http_status=200,
            summary="POST /billing/create-checkout - Stripe session created",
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

    Returns 4xx for sessions that are not paid / not yours / expired - the frontend will
    show an error rather than letting the user into the app.
    """
    from app.services.payment_activity_log import record_billing_api_activity
    from app.services.plan_snapshot import apply_subscription_snapshot
    from app.services.checkout_promo_redemption import consume_from_checkout_metadata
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

    # Journey: verifying - we are about to ask Stripe for the session
    try:
        from app.services.payment_activity_log import narrate_checkout_journey_step
        _vt, _vd = narrate_checkout_journey_step("verifying", {"stripe_session_id": sid})
        record_billing_api_activity(
            tenant.id,
            http_path="/billing/verify-checkout-session",
            log_kind="checkout_journey",
            request_body={**safe_req, "step": "verifying", "stripe_api": "stripe.checkout.Session.retrieve"},
            response_body={},
            http_status=200,
            summary="POST /billing/verify-checkout-session - verifying (contacting Stripe)",
            audience_title=_vt,
            audience_description=_vd,
        )
    except Exception:
        pass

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
                summary="POST /billing/verify-checkout-session - Stripe lookup failed",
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

    # Journey: session_retrieved - Stripe returned data
    try:
        from app.services.payment_activity_log import narrate_checkout_journey_step as _njs
        _rt_payload = {
            "stripe_session_id": sess_d.get("id") or sid,
            "status": (sess_d.get("status") or ""),
            "payment_status": (sess_d.get("payment_status") or ""),
        }
        _rt, _rd = _njs("session_retrieved", _rt_payload)
        record_billing_api_activity(
            tenant.id,
            http_path="/billing/verify-checkout-session",
            log_kind="checkout_journey",
            request_body={
                **safe_req,
                "step": "session_retrieved",
                "stripe_api": "stripe.checkout.Session.retrieve",
                "stripe_api_path": "GET https://api.stripe.com/v1/checkout/sessions/:id",
            },
            response_body={
                "stripe_session_id": sess_d.get("id"),
                "status": sess_d.get("status"),
                "payment_status": sess_d.get("payment_status"),
                "amount_total": sess_d.get("amount_total"),
                "currency": (sess_d.get("currency") or "").upper() or None,
                "subscription": sess_d.get("subscription"),
            },
            http_status=200,
            summary=f"POST /billing/verify-checkout-session - session retrieved (status={sess_d.get('status')}, payment_status={sess_d.get('payment_status')})",
            audience_title=_rt,
            audience_description=_rd,
        )
    except Exception:
        pass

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
                summary=f"POST /billing/verify-checkout-session - rejected ({reason})",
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

    checkout_type = (sess_meta.get("checkout_type") or "").strip()
    if checkout_type == "addon":
        from app.services.chat_token_billing import apply_addon_checkout_session

        result = apply_addon_checkout_session(db, tenant, sess_d, sess_meta)
        return {
            "status": "ok",
            "checkout_type": "addon",
            "verified": True,
            **result,
        }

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

    checkout_sid_for_redemption = str(sess_d.get("id") or sid).strip()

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
        consume_from_checkout_metadata(db, checkout_sid_for_redemption, sess_meta)
        db.commit()
        db.refresh(tenant)
        try:
            inv_v = sess_d.get("invoice")
            if isinstance(inv_v, dict):
                inv_v = inv_v.get("id")
            if isinstance(inv_v, str) and inv_v.startswith("in_") and isinstance(
                tenant.subscription_plan_snapshot, dict
            ):
                from app.services.usage_log_order_service import (
                    build_feature_module_catalog_snapshot,
                    build_feature_rates_snapshot,
                    record_usage_log_order,
                )

                at_c = None
                try:
                    at_c = int(sess_d.get("amount_total") or 0)
                except (TypeError, ValueError):
                    pass
                sub_v = new_sub_id if isinstance(new_sub_id, str) else None
                record_usage_log_order(
                    db,
                    tenant_id=tenant.id,
                    frozen_plan_snapshot=dict(tenant.subscription_plan_snapshot),
                    feature_rates_snapshot=build_feature_rates_snapshot(db),
                    feature_module_catalog_snapshot=build_feature_module_catalog_snapshot(db),
                    source="verify_checkout",
                    stripe_invoice_id=inv_v,
                    stripe_subscription_id=sub_v,
                    order_label=None,
                    amount_cents=at_c,
                    currency=str(sess_d.get("currency") or "usd").lower()[:8],
                    occurred_at=datetime.utcnow(),
                )
                db.commit()
        except Exception as vx:
            logger.warning("usage_log_order (verify-checkout): %s", vx)
        logger.info(
            "verify-checkout-session: tenant %s upgraded to %s (session %s) ahead of webhook",
            tenant.id,
            meta_plan,
            sess_d.get("id"),
        )
        # Journey: package_assigned - plan is now active in our DB (browser path)
        try:
            from app.services.payment_activity_log import narrate_checkout_journey_step as _njs2
            _pa_payload = {
                "plan": meta_plan,
                "billing_period_months": bpm_i,
                "source": "browser",
                "subscription_id": new_sub_id or "",
                "stripe_session_id": sess_d.get("id") or sid,
            }
            _pa_t, _pa_d = _njs2("package_assigned", _pa_payload)
            record_billing_api_activity(
                tenant.id,
                http_path="/billing/verify-checkout-session",
                log_kind="checkout_journey",
                request_body={**safe_req, "step": "package_assigned", "source": "browser"},
                response_body={
                    "plan": meta_plan,
                    "billing_period_months": bpm_i,
                    "subscription_id": new_sub_id,
                    "stripe_session_id": sess_d.get("id") or sid,
                },
                http_status=200,
                summary=f"POST /billing/verify-checkout-session - package assigned (plan={meta_plan}, source=browser)",
                audience_title=_pa_t,
                audience_description=_pa_d,
            )
        except Exception:
            pass
    else:
        # Webhook may have applied the tenant first; still record promo/coupon usage once per session.
        consume_from_checkout_metadata(db, checkout_sid_for_redemption, sess_meta)
        db.commit()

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
            summary="POST /billing/verify-checkout-session - paid and verified",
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
            "STRIPE_PUBLISHABLE_KEY does not match expected pk_(test|live)_... (alphanumeric suffix). "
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
    Activate a subscription for accounts in BILLING_BYPASS_EMAILS (no Stripe charge).
    Body: { plan, billing_period_months, promo_code?, package_promotion_id? }
    Regular paid accounts must use /create-checkout (Stripe Hosted Checkout).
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

    if not plan_slug:
        raise HTTPException(status_code=400, detail="plan is required")

    if not email_has_subscription_bypass(current_user.email):
        raise HTTPException(
            status_code=403,
            detail="Paid subscriptions require Stripe Hosted Checkout (/billing/create-checkout).",
        )

    plans = _get_plans_dict(db)
    if plan_slug not in plans:
        raise HTTPException(status_code=400, detail=f"Invalid plan: {plan_slug}")

    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    promo_code = str(body.get("promo_code") or "").strip()
    package_promotion_id = str(body.get("package_promotion_id") or "").strip() or None

    result = _apply_subscription_without_stripe(
        db,
        current_user,
        tenant,
        plan_slug,
        billing_period,
        promo_code,
        plans,
        package_promotion_id=package_promotion_id,
    )
    return {"status": "active", **result}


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
                summary="POST /billing/validate-promo - admin coupon accepted",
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

    pkg_block = package_promotion_block_reason(
        db,
        promo_code,
        plan_row=plan_row,
        billing_period_months=billing_period,
    )
    if pkg_block:
        return {"valid": False, "message": pkg_block}

    now = utc_now_naive()
    promos = (
        db.query(PackagePromotion)
        .filter(PackagePromotion.plan_id == plan_row.id, PackagePromotion.is_active == True)
        .order_by(PackagePromotion.starts_at.desc())
        .all()
    )

    for pr in promos:
        if not is_promotion_usable(pr, now):
            continue
        if promotion_matches_entered_code(pr, promo_code):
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
                    summary="POST /billing/validate-promo - package promotion matched",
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

    # Tenant we already matched in this request - ensures activity logs (e.g. cancel) attach after DB changes.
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

        checkout_type = (meta.get("checkout_type") or "").strip()

        if tenant_uuid and checkout_type == "addon":
            tenant_addon = db.query(Tenant).filter(Tenant.id == tenant_uuid).first()
            if tenant_addon:
                webhook_tenant_hint = tenant_addon.id
                try:
                    from app.services.chat_token_billing import apply_addon_checkout_session

                    apply_addon_checkout_session(db, tenant_addon, session, meta)
                    logger.info(
                        "Addon checkout credited for tenant %s session %s",
                        tenant_addon.id,
                        session.get("id"),
                    )
                except Exception as exc:
                    logger.error("addon webhook credit failed: %s", exc, exc_info=True)

        if tenant_uuid and plan:
            tenant = db.query(Tenant).filter(Tenant.id == tenant_uuid).first()
            if tenant:
                webhook_tenant_hint = tenant.id

                # Journey: webhook_received - server received and matched this event to a tenant
                try:
                    from app.services.payment_activity_log import record_billing_api_activity as _rba_wh, narrate_checkout_journey_step as _njs_wh
                    _wh_eid = event.get("id") or ""
                    _wh_t, _wh_d = _njs_wh("webhook_received", {
                        "plan": plan,
                        "event_type": "checkout.session.completed",
                        "stripe_event_id": _wh_eid,
                    })
                    _rba_wh(
                        tenant.id,
                        http_path="/billing/webhook",
                        log_kind="checkout_journey",
                        request_body={
                            "step": "webhook_received",
                            "stripe_event_id": _wh_eid,
                            "stripe_event_type": "checkout.session.completed",
                            "stripe_session_id": str(session.get("id") or ""),
                            "plan": plan,
                            "tenant_id": str(tenant.id),
                            "source": "webhook",
                        },
                        response_body={},
                        http_status=200,
                        summary=f"Stripe webhook: checkout.session.completed received ({_wh_eid})",
                        audience_title=_wh_t,
                        audience_description=_wh_d,
                    )
                except Exception:
                    pass

                from app.models.plan import Plan as PlanModel
                from app.services.plan_snapshot import apply_subscription_snapshot
                from app.models.package_promotion import PackagePromotion
                from app.models.promo_code import PromoCode

                if not db.query(PlanModel).filter(PlanModel.slug == plan).first():
                    logger.error(
                        "checkout.session.completed: unknown plan slug %r - tenant %s not updated. Add a Plan with this slug in Admin -> Packages.",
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
                    from app.services.checkout_promo_redemption import consume_from_checkout_metadata

                    consume_from_checkout_metadata(
                        db,
                        str(session.get("id") or "").strip(),
                        meta,
                    )
                    db.flush()
                    inv_w = session.get("invoice")
                    if isinstance(inv_w, dict):
                        inv_w = inv_w.get("id")
                    if isinstance(inv_w, str) and inv_w.startswith("in_") and isinstance(
                        tenant.subscription_plan_snapshot, dict
                    ):
                        try:
                            from app.services.usage_log_order_service import (
                                build_feature_module_catalog_snapshot,
                                build_feature_rates_snapshot,
                                record_usage_log_order,
                            )

                            at_cents = None
                            try:
                                at_cents = int(session.get("amount_total") or 0)
                            except (TypeError, ValueError):
                                pass
                            sub_s = session.get("subscription")
                            if isinstance(sub_s, dict):
                                sub_s = sub_s.get("id")
                            record_usage_log_order(
                                db,
                                tenant_id=tenant.id,
                                frozen_plan_snapshot=dict(tenant.subscription_plan_snapshot),
                                feature_rates_snapshot=build_feature_rates_snapshot(db),
                                feature_module_catalog_snapshot=build_feature_module_catalog_snapshot(db),
                                source="stripe_checkout",
                                stripe_invoice_id=inv_w,
                                stripe_subscription_id=str(sub_s) if isinstance(sub_s, str) else None,
                                order_label=None,
                                amount_cents=at_cents,
                                currency=str(session.get("currency") or "usd").lower()[:8],
                                occurred_at=datetime.utcnow(),
                            )
                        except Exception as ul_ex:
                            logger.warning("usage_log_order (checkout webhook): %s", ul_ex)
                    db.commit()

                    # Journey: paid + package_assigned - webhook confirmed payment and applied plan
                    try:
                        from app.services.payment_activity_log import record_billing_api_activity as _rba_wh2, narrate_checkout_journey_step as _njs_wh2
                        _wh_eid2 = event.get("id") or ""
                        _bpm_wh = bpm_i if bpm_i is not None else None
                        _amt_usd = None
                        try:
                            _amt_raw = session.get("amount_total")
                            if isinstance(_amt_raw, (int, float)):
                                _amt_usd = float(_amt_raw) / 100.0
                        except Exception:
                            pass
                        _sub_id_wh = str(session.get("subscription") or "")

                        _pd_t, _pd_d = _njs_wh2("paid", {
                            "plan": plan,
                            "billing_period_months": _bpm_wh,
                            "source": "webhook",
                            "amount_total_usd": _amt_usd,
                        })
                        _rba_wh2(
                            tenant.id,
                            http_path="/billing/webhook",
                            log_kind="checkout_journey",
                            request_body={
                                "step": "paid",
                                "stripe_event_id": _wh_eid2,
                                "stripe_session_id": str(session.get("id") or ""),
                                "plan": plan,
                                "source": "webhook",
                            },
                            response_body={
                                "plan": plan,
                                "billing_period_months": _bpm_wh,
                                "amount_total_usd": _amt_usd,
                                "subscription_id": _sub_id_wh,
                            },
                            http_status=200,
                            summary=f"Stripe webhook: checkout.session.completed - paid (plan={plan})",
                            audience_title=_pd_t,
                            audience_description=_pd_d,
                        )

                        _pa_t2, _pa_d2 = _njs_wh2("package_assigned", {
                            "plan": plan,
                            "billing_period_months": _bpm_wh,
                            "source": "webhook",
                            "subscription_id": _sub_id_wh,
                        })
                        _rba_wh2(
                            tenant.id,
                            http_path="/billing/webhook",
                            log_kind="checkout_journey",
                            request_body={
                                "step": "package_assigned",
                                "stripe_event_id": _wh_eid2,
                                "plan": plan,
                                "source": "webhook",
                            },
                            response_body={
                                "plan": plan,
                                "subscription_id": _sub_id_wh,
                                "billing_period_months": _bpm_wh,
                            },
                            http_status=200,
                            summary=f"Stripe webhook: package assigned - plan={plan} (source=webhook)",
                            audience_title=_pa_t2,
                            audience_description=_pa_d2,
                        )
                    except Exception:
                        pass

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
            tenant.feature_module_rates_snapshot = None
            tenant.feature_module_rates_captured_at = None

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
                    tenant.feature_module_rates_snapshot = None
                    tenant.feature_module_rates_captured_at = None
                    logger.info(f"Tenant {tenant.id} subscription canceled, phone number will be released after grace period")
            
            db.commit()
    
    elif event["type"] == "invoice.payment_succeeded":
        inv_obj = event["data"]["object"]
        subscription = inv_obj.get("subscription")
        if isinstance(subscription, dict):
            subscription = subscription.get("id")
        cust_id = inv_obj.get("customer")
        if isinstance(cust_id, dict):
            cust_id = cust_id.get("id")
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
            sub_norm = subscription
            if isinstance(sub_norm, dict):
                sub_norm = sub_norm.get("id")
            tenant = db.query(Tenant).filter(
                Tenant.stripe_subscription_id == sub_norm
            ).first()
            if tenant:
                webhook_tenant_hint = tenant.id
                logger.info(f"Tenant {tenant.id} subscription renewed successfully")
        try:
            if isinstance(inv_obj, dict):
                inv_id_r = inv_obj.get("id")
                if isinstance(inv_id_r, str) and inv_id_r.startswith("in_"):
                    sub_key = inv_obj.get("subscription")
                    if isinstance(sub_key, dict):
                        sub_key = sub_key.get("id")
                    cust_key = inv_obj.get("customer")
                    if isinstance(cust_key, dict):
                        cust_key = cust_key.get("id")
                    t_rec = None
                    if isinstance(sub_key, str):
                        t_rec = db.query(Tenant).filter(Tenant.stripe_subscription_id == sub_key).first()
                    if not t_rec and isinstance(cust_key, str):
                        t_rec = db.query(Tenant).filter(Tenant.stripe_customer_id == cust_key).first()
                    if t_rec:
                        from app.services.stripe_tenant_sync import frozen_plan_snapshot_from_stripe_invoice
                        from app.services.usage_log_order_service import (
                            build_feature_module_catalog_snapshot,
                            build_feature_rates_snapshot,
                            record_usage_log_order,
                        )

                        snap_for_log: Optional[Dict[str, Any]] = None
                        inv_snap = frozen_plan_snapshot_from_stripe_invoice(db, inv_obj)
                        if isinstance(inv_snap, dict) and inv_snap:
                            snap_for_log = inv_snap

                        if snap_for_log is None and not isinstance(t_rec.subscription_plan_snapshot, dict):
                            # Snapshot missing - webhook arrived before checkout completed or re-subscription.
                            # Attempt a live sync from Stripe so the usage log row can still be written.
                            try:
                                from app.services.stripe_tenant_sync import sync_tenant_plan_from_stripe

                                sync_tenant_plan_from_stripe(
                                    db, t_rec,
                                    prefer_subscription_id=sub_key if isinstance(sub_key, str) else None,
                                )
                                db.refresh(t_rec)
                            except Exception as _snap_ex:
                                logger.warning(
                                    "invoice.payment_succeeded: snapshot sync fallback failed for tenant %s: %s",
                                    t_rec.id,
                                    _snap_ex,
                                )

                        if snap_for_log is None and isinstance(t_rec.subscription_plan_snapshot, dict):
                            snap_for_log = dict(t_rec.subscription_plan_snapshot)

                        if snap_for_log:
                            ap = int(inv_obj.get("amount_paid") or 0)
                            cr = inv_obj.get("created")
                            try:
                                occ = datetime.utcfromtimestamp(int(cr)) if cr is not None else datetime.utcnow()
                            except (TypeError, ValueError, OSError):
                                occ = datetime.utcnow()
                            inv_num = inv_obj.get("number")
                            record_usage_log_order(
                                db,
                                tenant_id=t_rec.id,
                                frozen_plan_snapshot=snap_for_log,
                                feature_rates_snapshot=build_feature_rates_snapshot(db),
                                feature_module_catalog_snapshot=build_feature_module_catalog_snapshot(db),
                                source="stripe_invoice",
                                stripe_invoice_id=inv_id_r,
                                stripe_subscription_id=str(sub_key) if isinstance(sub_key, str) else None,
                                order_label=str(inv_num).strip() if inv_num is not None else None,
                                amount_cents=ap,
                                currency=str(inv_obj.get("currency") or "usd").lower()[:8],
                                occurred_at=occ,
                            )
        except Exception as iex:
            logger.warning("usage_log_order (invoice.payment_succeeded): %s", iex)
    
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

    try:
        from app.services.stripe_tenant_sync import maybe_reconcile_missed_checkout_completion

        if maybe_reconcile_missed_checkout_completion(db, tenant):
            db.refresh(tenant)
    except Exception as ex:
        logger.warning("GET /billing/summary: Stripe reconcile skipped: %s", ex)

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


@router.get("/orders")
def list_my_orders(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """All commercial orders for the logged-in tenant (usage_log_orders)."""
    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    from app.services.tenant_billing_views import list_tenant_orders

    return list_tenant_orders(db, tenant)


@router.get("/orders/{order_id}")
def get_my_order_detail(
    order_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Frozen package + usage for one order (tenant must own the row)."""
    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    try:
        oid = UUID(order_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid order id")

    from app.services.tenant_billing_views import build_tenant_order_detail, build_tenant_addon_order_detail

    payload = build_tenant_order_detail(db, tenant, oid)
    if payload:
        return payload
    payload = build_tenant_addon_order_detail(db, tenant, oid)
    if not payload:
        raise HTTPException(status_code=404, detail="Order not found")
    return payload


@router.get("/current-usage")
def get_current_package_usage(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Active entitlement usage + limits for the Usage page gauges."""
    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    from app.services.tenant_billing_views import build_tenant_current_usage

    return build_tenant_current_usage(db, tenant)
