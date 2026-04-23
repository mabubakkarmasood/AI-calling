"""Freeze plan definition onto a tenant when they subscribe (Stripe / manual)."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.models.plan import Plan
from app.models.tenant import Tenant
from app.utils.plan_limits import merge_feature_limits_from_builder

_CHECKOUT_SNAPSHOT_KEYS = (
    "checkout_promo_code_entered",
    "checkout_coupon_id",
    "checkout_coupon_code",
    "checkout_package_promotion_id",
    "checkout_package_promotion_name",
)


def _merge_checkout_fields_from_previous_snapshot(
    new_snap: Dict[str, Any],
    previous: Optional[Dict[str, Any]],
) -> None:
    """
    When the snapshot is rebuilt (e.g. Stripe subscription.updated with only plan slug),
    preserve purchase-time promo/coupon fields so admin Discounts / totals stay correct.
    New explicit values from build_plan_snapshot_dict always win when truthy.
    """
    if not previous or not isinstance(previous, dict):
        return
    for k in _CHECKOUT_SNAPSHOT_KEYS:
        cur = new_snap.get(k)
        if cur is not None and str(cur).strip():
            continue
        old_v = previous.get(k)
        if old_v is not None and str(old_v).strip():
            new_snap[k] = old_v


def build_plan_snapshot_dict(
    db: Session,
    plan_slug: str,
    *,
    price_monthly_effective: Optional[float] = None,
    list_price_monthly: Optional[float] = None,
    billing_period_months: Optional[int] = None,
    checkout_promo_code_entered: Optional[str] = None,
    checkout_coupon_id: Optional[str] = None,
    checkout_coupon_code: Optional[str] = None,
    checkout_package_promotion_id: Optional[str] = None,
    checkout_package_promotion_name: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """
    Freeze plan definition + purchase pricing onto a tenant.

    ``price_monthly`` in the snapshot is the Stripe recurring **unit amount** (per invoice period),
    i.e. what the customer was charged after promos — not necessarily the catalog ``Plan.price_monthly``.
    ``list_price_monthly`` is the list price for that billing period before discounts, when known.
    """
    plan = db.query(Plan).filter(Plan.slug == plan_slug).first()
    if not plan:
        return None
    eid = str(uuid.uuid4())
    bpm = billing_period_months if billing_period_months is not None else (getattr(plan, "billing_period_months", None) or 1)
    eff = float(price_monthly_effective) if price_monthly_effective is not None else float(plan.price_monthly or 0)
    lst = float(list_price_monthly) if list_price_monthly is not None else float(plan.price_monthly or 0)
    bl = list(plan.builder_line_items or [])
    fl_src = dict(plan.feature_limits or {})
    merged_fl = merge_feature_limits_from_builder(bl, fl_src)
    if bl:
        feat_keys: list[str] = []
        seen: set[str] = set()
        for item in bl:
            fk = item.get("feature_key")
            if isinstance(fk, str) and fk and fk not in seen:
                seen.add(fk)
                feat_keys.append(fk)
        features_list = feat_keys
    else:
        features_list = list(plan.features or [])

    out: Dict[str, Any] = {
        "entitlement_id": eid,
        "plan_slug": plan.slug,
        "plan_id": str(plan.id),
        "plan_name": plan.name,
        "captured_at": datetime.utcnow().isoformat() + "Z",
        "price_monthly": eff,
        "list_price_monthly": lst,
        "price_annually": plan.price_annually,
        "billing_period_months": bpm,
        "max_calls_per_month": plan.max_calls_per_month,
        "max_documents": plan.max_documents,
        "features": features_list,
        "feature_limits": merged_fl,
        "builder_line_items": bl,
    }
    if checkout_promo_code_entered and str(checkout_promo_code_entered).strip():
        out["checkout_promo_code_entered"] = str(checkout_promo_code_entered).strip()[:500]
    if checkout_coupon_id and str(checkout_coupon_id).strip():
        out["checkout_coupon_id"] = str(checkout_coupon_id).strip()[:80]
    if checkout_coupon_code and str(checkout_coupon_code).strip():
        out["checkout_coupon_code"] = str(checkout_coupon_code).strip()[:80]
    if checkout_package_promotion_id and str(checkout_package_promotion_id).strip():
        out["checkout_package_promotion_id"] = str(checkout_package_promotion_id).strip()[:80]
    if checkout_package_promotion_name and str(checkout_package_promotion_name).strip():
        out["checkout_package_promotion_name"] = str(checkout_package_promotion_name).strip()[:300]
    return out


def apply_subscription_snapshot(
    db: Session,
    tenant: Tenant,
    plan_slug: str,
    *,
    price_monthly_effective: Optional[float] = None,
    list_price_monthly: Optional[float] = None,
    billing_period_months: Optional[int] = None,
    checkout_promo_code_entered: Optional[str] = None,
    checkout_coupon_id: Optional[str] = None,
    checkout_coupon_code: Optional[str] = None,
    checkout_package_promotion_id: Optional[str] = None,
    checkout_package_promotion_name: Optional[str] = None,
) -> None:
    snap = build_plan_snapshot_dict(
        db,
        plan_slug,
        price_monthly_effective=price_monthly_effective,
        list_price_monthly=list_price_monthly,
        billing_period_months=billing_period_months,
        checkout_promo_code_entered=checkout_promo_code_entered,
        checkout_coupon_id=checkout_coupon_id,
        checkout_coupon_code=checkout_coupon_code,
        checkout_package_promotion_id=checkout_package_promotion_id,
        checkout_package_promotion_name=checkout_package_promotion_name,
    )
    if not snap:
        return
    prev = tenant.subscription_plan_snapshot if isinstance(tenant.subscription_plan_snapshot, dict) else None
    _merge_checkout_fields_from_previous_snapshot(snap, prev)
    tenant.subscription_entitlement_id = uuid.UUID(snap["entitlement_id"])
    tenant.subscription_plan_snapshot = snap
    tenant.subscription_plan = plan_slug
