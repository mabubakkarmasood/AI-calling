"""
Reconcile tenant subscription_plan + snapshot from Stripe when the DB drifted
(e.g. checkout.session.completed webhook missed, wrong webhook secret, or unknown plan slug on first apply).
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.plan import Plan
from app.models.tenant import Tenant
from app.services.plan_snapshot import apply_subscription_snapshot

logger = logging.getLogger(__name__)


def _plan_slug_from_subscription(sub: Dict[str, Any]) -> str:
    md = sub.get("metadata") or {}
    slug = (md.get("plan") or "").strip()
    if slug:
        return slug
    items = (sub.get("items") or {}).get("data") or []
    for it in items:
        price = it.get("price") or {}
        prod = price.get("product")
        if isinstance(prod, dict):
            pmeta = prod.get("metadata") or {}
            slug = (pmeta.get("plan") or "").strip()
            if slug:
                return slug
    return ""


def _amounts_from_subscription_metadata(md: Dict[str, Any]) -> tuple[Optional[float], Optional[float], Optional[int]]:
    eff_f: Optional[float] = None
    lst_f: Optional[float] = None
    bpm_i: Optional[int] = None
    try:
        if md.get("price_monthly_effective") is not None:
            eff_f = float(md["price_monthly_effective"])
    except (TypeError, ValueError):
        pass
    try:
        if md.get("list_price_monthly") is not None:
            lst_f = float(md["list_price_monthly"])
    except (TypeError, ValueError):
        pass
    try:
        if md.get("billing_period_months") is not None:
            bpm_i = int(md["billing_period_months"])
    except (TypeError, ValueError):
        pass
    return eff_f, lst_f, bpm_i


def _amounts_from_stripe_price(price: Dict[str, Any]) -> tuple[Optional[float], Optional[int]]:
    """Derive effective $/mo and billing months from Stripe Price when metadata is missing."""
    unit_amount = price.get("unit_amount")
    rec = price.get("recurring") or {}
    interval = rec.get("interval") or "month"
    interval_count = int(rec.get("interval_count") or 1)
    if unit_amount is None:
        return None, interval_count if interval_count >= 1 else 1
    total = float(unit_amount) / 100.0
    if interval == "month":
        eff = total / float(max(1, interval_count))
        return eff, max(1, interval_count)
    if interval == "year":
        eff = total / 12.0
        return eff, 12
    return total, max(1, interval_count)


def sync_tenant_plan_from_stripe(
    db: Session,
    tenant: Tenant,
    *,
    prefer_subscription_id: Optional[str] = None,
) -> bool:
    """
    If Stripe shows an active/trialing subscription for this tenant's customer but the DB is missing
    plan/snapshot, rebuild from Stripe metadata + Plan catalog.

    Returns True if the tenant row was updated and committed.
    """
    settings = get_settings()
    if not (settings.STRIPE_SECRET_KEY or "").strip():
        return False
    cid = tenant.stripe_customer_id
    if not cid:
        return False

    import stripe

    stripe.api_key = settings.STRIPE_SECRET_KEY

    candidates: List[Dict[str, Any]] = []

    def _collect(status: str) -> None:
        try:
            lst = stripe.Subscription.list(customer=cid, status=status, limit=20)
            for s in lst.data or []:
                if isinstance(s, dict):
                    candidates.append(s)
                else:
                    candidates.append(s.to_dict() if hasattr(s, "to_dict") else dict(s))
        except Exception as ex:
            logger.warning("Stripe Subscription.list failed (%s): %s", status, ex)

    if prefer_subscription_id:
        try:
            sub = stripe.Subscription.retrieve(
                prefer_subscription_id,
                expand=["items.data.price.product"],
            )
            sd = sub.to_dict() if hasattr(sub, "to_dict") else dict(sub)
            st = sd.get("status") or ""
            if st in ("active", "trialing"):
                candidates.append(sd)
        except Exception as ex:
            logger.warning("Stripe Subscription.retrieve %s failed: %s", prefer_subscription_id, ex)

    _collect("active")
    _collect("trialing")

    if not candidates:
        return False

    def _created(s: Dict[str, Any]) -> int:
        try:
            return int(s.get("created") or 0)
        except (TypeError, ValueError):
            return 0

    seen_ids: set[str] = set()
    deduped: List[Dict[str, Any]] = []
    for s in candidates:
        sid = s.get("id")
        if not sid or sid in seen_ids:
            continue
        seen_ids.add(sid)
        deduped.append(s)
    deduped.sort(key=_created, reverse=True)

    for sub in deduped:
        sub_id = sub.get("id")
        if not sub_id:
            continue
        sub_data = sub
        plan_slug = _plan_slug_from_subscription(sub_data)
        if not plan_slug:
            try:
                full = stripe.Subscription.retrieve(sub_id, expand=["items.data.price.product"])
                sub_data = full.to_dict() if hasattr(full, "to_dict") else dict(full)
                plan_slug = _plan_slug_from_subscription(sub_data)
            except Exception as ex:
                logger.warning("Could not expand subscription %s: %s", sub_id, ex)
        if not plan_slug or plan_slug.lower() == "free":
            continue

        plan_row = db.query(Plan).filter(Plan.slug == plan_slug).first()
        if not plan_row:
            logger.warning(
                "Stripe subscription %s references unknown plan slug %r — add Plan row or fix Stripe metadata",
                sub_id,
                plan_slug,
            )
            continue

        md = sub_data.get("metadata") or {}
        eff_f, lst_f, bpm_i = _amounts_from_subscription_metadata(md)

        if eff_f is None:
            items = (sub_data.get("items") or {}).get("data") or []
            if items:
                price = items[0].get("price") or {}
                eff_f, inferred_bpm = _amounts_from_stripe_price(price)
                if bpm_i is None:
                    bpm_i = inferred_bpm
        if lst_f is None and eff_f is not None:
            lst_f = eff_f

        co_entered = (md.get("promo_code_entered") or "").strip() or None
        promo_id_str = (md.get("promotion_id") or "").strip() or None
        coupon_id_str = (md.get("coupon_id") or "").strip() or None

        co_ccode = None
        co_pname = None
        coupon_row = None
        if coupon_id_str:
            try:
                from uuid import UUID
                from app.models.promo_code import PromoCode

                coupon_row = db.query(PromoCode).filter(PromoCode.id == UUID(coupon_id_str)).first()
                if coupon_row:
                    co_ccode = coupon_row.code
            except Exception:
                coupon_row = None
        if promo_id_str:
            try:
                from uuid import UUID
                from app.models.package_promotion import PackagePromotion

                pr0 = db.query(PackagePromotion).filter(PackagePromotion.id == UUID(promo_id_str)).first()
                if pr0:
                    co_pname = pr0.name
            except Exception:
                pass

        if (
            not promo_id_str
            and plan_row
            and eff_f is not None
            and lst_f is not None
            and bpm_i is not None
        ):
            try:
                from app.api.billing import _get_plans_dict, _sale_price_for_checkout_interval
                from app.utils.package_promotions import infer_package_promotion_for_target_monthly

                plans_blob = _get_plans_dict(db)
                pdata = plans_blob.get(plan_slug) if plans_blob else None
                sale_cap = (
                    float(_sale_price_for_checkout_interval(pdata, int(bpm_i)))
                    if pdata is not None
                    else float(lst_f)
                )
                target_m = float(eff_f)
                if coupon_row is not None and coupon_row.discount_value is not None:
                    dv = float(coupon_row.discount_value)
                    dty = (coupon_row.discount_type or "percent").strip().lower()
                    if dty in ("percent", "percentage", "pct") and 0 < dv < 100:
                        target_m = float(eff_f) / (1.0 - dv / 100.0)
                    elif dty not in ("percent", "percentage", "pct"):
                        target_m = float(eff_f) + float(dv)
                prx = infer_package_promotion_for_target_monthly(
                    db, plan_row, int(bpm_i), float(lst_f), sale_cap, target_m
                )
                if prx:
                    promo_id_str = str(prx.id)
                    co_pname = prx.name
            except Exception:
                logger.debug("stripe sync: infer package promotion failed", exc_info=True)

        apply_subscription_snapshot(
            db,
            tenant,
            plan_slug,
            price_monthly_effective=eff_f,
            list_price_monthly=lst_f,
            billing_period_months=bpm_i,
            checkout_promo_code_entered=co_entered,
            checkout_coupon_id=coupon_id_str or None,
            checkout_coupon_code=co_ccode,
            checkout_package_promotion_id=promo_id_str or None,
            checkout_package_promotion_name=co_pname,
        )
        tenant.stripe_subscription_id = sub_id
        db.commit()
        logger.info(
            "Synced tenant %s from Stripe subscription %s → plan %s",
            tenant.id,
            sub_id,
            plan_slug,
        )
        return True

    return False
