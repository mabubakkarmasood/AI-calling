"""Admin billing & revenue endpoints."""
import logging
from datetime import datetime
from typing import Optional
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Request, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.database import get_db
from app.models.admin_user import AdminUser
from app.models.tenant import Tenant
from app.models.plan import Plan
from app.models.tenant_usage import TenantUsage
from app.models.call import Call
from app.models.user import User
from app.utils.admin_auth import require_permission
from app.utils.audit import log_admin_action
from app.utils.plan_limits import merge_feature_limits_from_builder, enrich_plan_dict
from app.config import get_settings

settings = get_settings()

logger = logging.getLogger(__name__)
router = APIRouter()


def _fetch_stripe_payment_details(stripe_customer_id: Optional[str]) -> dict:
    """
    Fetch the default payment method from Stripe for a customer.
    Returns a dict with card details, billing address, etc.
    Returns an empty dict if Stripe is not configured or the call fails.
    """
    if not stripe_customer_id or not settings.STRIPE_SECRET_KEY:
        return {}
    try:
        import stripe as stripe_lib
        stripe_lib.api_key = settings.STRIPE_SECRET_KEY

        customer = stripe_lib.Customer.retrieve(
            stripe_customer_id,
            expand=["default_source", "invoice_settings.default_payment_method"],
        )

        pm = None
        # Prefer invoice_settings.default_payment_method (modern)
        pm_obj = customer.get("invoice_settings", {}).get("default_payment_method")
        if pm_obj and isinstance(pm_obj, dict):
            pm = pm_obj
        elif isinstance(pm_obj, str) and pm_obj:
            pm = stripe_lib.PaymentMethod.retrieve(pm_obj)

        # Fall back to default_source (legacy card)
        if pm is None:
            src = customer.get("default_source")
            if src and isinstance(src, dict):
                pm = src

        result: dict = {
            "customer_email": customer.get("email"),
            "customer_name": customer.get("name"),
        }

        if pm:
            pm_type = pm.get("type", pm.get("object", "card"))
            result["type"] = pm_type
            card = pm.get("card") or (pm if pm.get("brand") else {})
            if card:
                result["card_brand"] = card.get("brand")
                result["card_last4"] = card.get("last4")
                result["card_exp_month"] = card.get("exp_month")
                result["card_exp_year"] = card.get("exp_year")
                result["card_funding"] = card.get("funding")
                result["card_country"] = card.get("country")
                result["card_network"] = card.get("networks", {}).get("preferred") if isinstance(card.get("networks"), dict) else None
                result["card_checks"] = card.get("checks") or {}
            billing = pm.get("billing_details") or {}
            result["billing_name"] = billing.get("name")
            result["billing_email"] = billing.get("email")
            result["billing_phone"] = billing.get("phone")
            addr = billing.get("address") or {}
            result["billing_address"] = {
                "line1": addr.get("line1"),
                "line2": addr.get("line2"),
                "city": addr.get("city"),
                "state": addr.get("state"),
                "postal_code": addr.get("postal_code"),
                "country": addr.get("country"),
            }

        # Fetch last invoice for billing date and amount
        try:
            invoices = stripe_lib.Invoice.list(customer=stripe_customer_id, limit=1)
            inv_data = invoices.get("data", [])
            if inv_data:
                inv = inv_data[0]
                result["last_invoice_amount"] = (inv.get("amount_paid") or 0) / 100.0
                result["last_invoice_currency"] = (inv.get("currency") or "usd").upper()
                result["last_invoice_status"] = inv.get("status")
                result["last_invoice_date"] = inv.get("created")
                result["last_invoice_url"] = inv.get("hosted_invoice_url")
        except Exception:
            pass

        return result
    except Exception as exc:
        logger.warning("Stripe payment detail fetch failed for %s: %s", stripe_customer_id, exc)
        return {}


def _merge_builder_snap_live(snap_lines: list, live_lines: list) -> list:
    """Merge package builder lines: snapshot wins, fill missing data_limit from live plan."""
    snap_lines = snap_lines or []
    live_lines = live_lines or []
    live_by = {x.get("feature_key"): x for x in live_lines if x.get("feature_key")}
    snap_by = {x.get("feature_key"): x for x in snap_lines if x.get("feature_key")}
    keys = set(live_by) | set(snap_by)
    out: list = []
    for fk in sorted(keys):
        L = dict(live_by.get(fk) or {})
        S = dict(snap_by.get(fk) or {})
        merged = {**L, **S}
        dl = merged.get("data_limit")
        if dl in (None, 0) and L.get("data_limit"):
            merged["data_limit"] = L["data_limit"]
        out.append(merged)
    return out


@router.get("/subscriptions")
def list_subscriptions(
    admin: AdminUser = Depends(require_permission("billing")),
    db: Session = Depends(get_db),
):
    tenants = db.query(Tenant).order_by(Tenant.created_at.desc()).all()
    plans = {p.slug: p for p in db.query(Plan).all()}
    now = datetime.utcnow()
    current_month = now.strftime("%Y-%m")

    result = []
    for t in tenants:
        plan = plans.get(t.subscription_plan)
        usage = db.query(TenantUsage).filter(
            TenantUsage.tenant_id == t.id, TenantUsage.month_year == current_month
        ).first()

        payment_method = "none"
        if t.stripe_subscription_id:
            payment_method = "stripe"
        elif t.stripe_customer_id:
            payment_method = "stripe"

        snap = t.subscription_plan_snapshot if isinstance(t.subscription_plan_snapshot, dict) else None
        pid = (snap or {}).get("plan_id") if snap else None
        if not pid and plan:
            pid = str(plan.id)
        result.append({
            "id": str(t.id),
            "order_id": t.stripe_subscription_id or str(t.id),
            "plan_id": pid,
            "name": t.name,
            "subscription_plan": t.subscription_plan,
            "plan_name": plan.name if plan else t.subscription_plan,
            "price": plan.price_monthly if plan else 0,
            "stripe_customer_id": t.stripe_customer_id,
            "stripe_subscription_id": t.stripe_subscription_id,
            "payment_method": payment_method,
            "is_active": t.is_active,
            "calls_used": usage.calls_count if usage else 0,
            "calls_limit": plan.max_calls_per_month if plan else 0,
            "docs_used": usage.documents_count if usage else 0,
            "docs_limit": plan.max_documents if plan else 0,
            "tokens_used": usage.tokens_used if usage else 0,
            "created_at": t.created_at.isoformat() if t.created_at else None,
        })
    return result


@router.get("/subscriptions/{tenant_id}")
def subscription_detail(
    tenant_id: str,
    admin: AdminUser = Depends(require_permission("billing")),
    db: Session = Depends(get_db),
):
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(404, "Tenant not found")

    plan = db.query(Plan).filter(Plan.slug == tenant.subscription_plan).first()
    now = datetime.utcnow()
    current_month = now.strftime("%Y-%m")
    current_usage = db.query(TenantUsage).filter(
        TenantUsage.tenant_id == tenant.id, TenantUsage.month_year == current_month
    ).first()

    all_usage = db.query(TenantUsage).filter(
        TenantUsage.tenant_id == tenant.id
    ).order_by(TenantUsage.month_year.desc()).limit(12).all()

    total_calls_ever = db.query(func.count(Call.id)).filter(Call.tenant_id == tenant.id).scalar() or 0
    total_calls_completed = db.query(func.count(Call.id)).filter(
        Call.tenant_id == tenant.id, Call.status == "completed"
    ).scalar() or 0
    total_inbound = db.query(func.count(Call.id)).filter(
        Call.tenant_id == tenant.id, Call.direction == "inbound"
    ).scalar() or 0

    user_count = db.query(func.count(User.id)).filter(User.tenant_id == tenant.id).scalar() or 0

    price = plan.price_monthly if plan else 0
    months_active = len(all_usage) if all_usage else 1
    total_spent = round(price * months_active, 2)

    payment_method = "none"
    if tenant.stripe_subscription_id:
        payment_method = "stripe"
    elif tenant.stripe_customer_id:
        payment_method = "stripe"

    snap = tenant.subscription_plan_snapshot if isinstance(tenant.subscription_plan_snapshot, dict) else None
    plan_id_str = (snap or {}).get("plan_id") or (str(plan.id) if plan else None)

    live_builder: list = []
    live_fl: dict = {}
    if plan:
        live_builder = plan.builder_line_items or []
        live_fl = plan.feature_limits or {}

    snap_builder = (snap or {}).get("builder_line_items") or []
    snap_fl = (snap or {}).get("feature_limits") or {}
    if not isinstance(snap_fl, dict):
        snap_fl = {}

    merged_builder = _merge_builder_snap_live(snap_builder, live_builder)
    combined_fl = {**(live_fl or {}), **(snap_fl or {})}
    merged_feature_limits = merge_feature_limits_from_builder(merged_builder, combined_fl)

    plan_payload = {
        "id": str(plan.id) if plan else None,
        "slug": plan.slug if plan else tenant.subscription_plan,
        "name": plan.name if plan else tenant.subscription_plan,
        "price_monthly": price,
        "max_calls_per_month": plan.max_calls_per_month if plan else 0,
        "max_documents": plan.max_documents if plan else 0,
        "features": plan.features if plan else [],
    }
    if plan:
        enriched = enrich_plan_dict(
            {
                "features": plan.features or [],
                "feature_limits": plan.feature_limits or {},
                "builder_line_items": plan.builder_line_items or [],
                "max_calls_per_month": plan.max_calls_per_month,
                "max_documents": plan.max_documents,
            }
        )
        plan_payload["feature_limits"] = enriched.get("feature_limits") or {}
        plan_payload["builder_line_items"] = enriched.get("builder_line_items") or []
    else:
        plan_payload["feature_limits"] = {}
        plan_payload["builder_line_items"] = []

    return {
        "tenant": {
            "id": str(tenant.id),
            "name": tenant.name,
            "domain": tenant.domain,
            "is_active": tenant.is_active,
            "created_at": tenant.created_at.isoformat() if tenant.created_at else None,
        },
        "order": {
            "order_id": tenant.stripe_subscription_id or str(tenant.id),
            "plan_id": plan_id_str,
            "package_name": (snap or {}).get("plan_name") or (plan.name if plan else tenant.subscription_plan),
        },
        "purchased": {
            "snapshot": snap,
            "builder_line_items": merged_builder,
            "feature_limits": merged_feature_limits,
            "billing_period_months": (snap or {}).get("billing_period_months"),
        },
        "plan": plan_payload,
        "payment": {
            "method": payment_method,
            "stripe_customer_id": tenant.stripe_customer_id,
            "stripe_subscription_id": tenant.stripe_subscription_id,
            "total_spent_estimate": total_spent,
            "months_subscribed": months_active,
            "stripe_details": _fetch_stripe_payment_details(tenant.stripe_customer_id),
        },
        "current_usage": {
            "month": current_month,
            "calls_used": current_usage.calls_count if current_usage else 0,
            "calls_limit": plan.max_calls_per_month if plan else 0,
            "calls_remaining": max((plan.max_calls_per_month if plan else 0) - (current_usage.calls_count if current_usage else 0), 0),
            "documents_used": current_usage.documents_count if current_usage else 0,
            "documents_limit": plan.max_documents if plan else 0,
            "documents_remaining": max((plan.max_documents if plan else 0) - (current_usage.documents_count if current_usage else 0), 0),
            "tokens_used": current_usage.tokens_used if current_usage else 0,
        },
        "lifetime_stats": {
            "total_calls": total_calls_ever,
            "completed_calls": total_calls_completed,
            "inbound_calls": total_inbound,
            "user_count": user_count,
        },
        "usage_history": [{
            "month": u.month_year,
            "calls": u.calls_count,
            "documents": u.documents_count,
            "tokens": u.tokens_used,
        } for u in all_usage],
    }


@router.get("/revenue")
def revenue_overview(
    admin: AdminUser = Depends(require_permission("billing")),
    db: Session = Depends(get_db),
):
    plan_prices = {p.slug: p.price_monthly or 0 for p in db.query(Plan).all()}
    plan_distribution = db.query(
        Tenant.subscription_plan, func.count(Tenant.id)
    ).filter(Tenant.is_active == True).group_by(Tenant.subscription_plan).all()

    mrr = sum(plan_prices.get(slug, 0) * cnt for slug, cnt in plan_distribution)
    total_tenants = sum(cnt for _, cnt in plan_distribution)
    churned = db.query(func.count(Tenant.id)).filter(Tenant.is_active == False).scalar() or 0

    return {
        "mrr": round(mrr, 2),
        "arr": round(mrr * 12, 2),
        "total_active_tenants": total_tenants,
        "churned_tenants": churned,
        "churn_rate": round(churned / max(total_tenants + churned, 1) * 100, 1),
        "plan_distribution": [{"plan": slug, "count": cnt, "revenue": round(plan_prices.get(slug, 0) * cnt, 2)} for slug, cnt in plan_distribution],
    }


class ForcePlanChange(BaseModel):
    tenant_id: str
    new_plan: str


@router.post("/force-plan-change")
def force_plan_change(
    data: ForcePlanChange,
    request: Request,
    admin: AdminUser = Depends(require_permission("billing")),
    db: Session = Depends(get_db),
):
    tenant = db.query(Tenant).filter(Tenant.id == data.tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    old_plan = tenant.subscription_plan
    from app.services.plan_snapshot import apply_subscription_snapshot
    apply_subscription_snapshot(db, tenant, data.new_plan)
    db.commit()
    log_admin_action(db, admin.id, admin.email, "billing.force_plan_change", "tenant", data.tenant_id,
                     {"old_plan": old_plan, "new_plan": data.new_plan}, request.client.host if request.client else None)
    return {"status": "ok", "old_plan": old_plan, "new_plan": data.new_plan}
