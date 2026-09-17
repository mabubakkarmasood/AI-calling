"""Admin billing & revenue endpoints."""
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Set
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Request, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import func, cast, String, or_, and_

from app.database import get_db
from app.models.admin_user import AdminUser
from app.models.tenant import Tenant
from app.models.plan import Plan
from app.models.tenant_usage import TenantUsage
from app.models.call import Call
from app.models.user import User
from app.models.audit_log import AuditLog
from app.models.document import Document
from app.models.integration_activity import IntegrationActivity
from app.models.package_promotion import PackagePromotion
from app.models.promo_code import PromoCode
from app.models.tenant_payment_activity_log import TenantPaymentActivityLog
from app.models.tenant_order_status_history import TenantOrderStatusHistory
from app.models.usage_log_order import UsageLogOrder
from app.services.usage_log_order_service import (
    thin_rates_from_catalog_snapshot,
    get_frozen_feature_rates_bundle,
)
from app.services.usage_feature_month_counts import feature_usage_counts_for_tenant_month
from app.services.usage_log_package_pool import package_pool_estimate_for_usage_log
from app.utils.package_promotions import (
    compute_effective_prices_for_list_price,
    infer_package_promotion_for_target_monthly,
    is_promotion_usable,
    utc_now_naive,
)
from app.utils.admin_auth import require_permission
from app.utils.audit import log_admin_action
from app.utils.plan_limits import merge_feature_limits_from_builder, enrich_plan_dict
from app.utils.name_split import split_full_name
from app.config import get_settings
from app.api.admin.payments import subscription_order_transactions_for_tenant
from app.services.order_status_history import (
    charge_allowlist_for_subscription_invoices,
    ensure_refund_order_status_rows_for_tenant,
    order_status_history_row_visible_for_subscription,
)

settings = get_settings()

logger = logging.getLogger(__name__)
router = APIRouter()

# Same labels as admin Payment list filters (AdminPaymentLogs PAYMENT_STATUS_OPTIONS).
_ORDER_PAYMENT_STATUS_LABELS = frozenset(
    (
        "Paid",
        "UnPaid",
        "Pending",
        "Authorized",
        "Refunded",
        "Paid Manually",
        "Cancelled",
        "Cash Refund",
        "Partial Refund",
    )
)

# Legend for the admin "Stripe gateway log" table (order_logs-style columns; Stripe-only stack).
_GATEWAY_TABLE_LEGEND = {
    "column_names_match": "stripe_gateway_order_logs",
    "columns": [
        {"name": "log_id", "description": "Stable unique id for this log row (UUID as text)."},
        {"name": "order_id", "description": "Stripe subscription id when the tenant has one; otherwise the tenant id (same as the Order id shown in admin)."},
        {"name": "customer_id", "description": "Tenant (account) id - the customer record this checkout belongs to."},
        {"name": "category", "description": "Reserved for future use; left empty."},
        {"name": "scope", "description": "Rough channel: stripe_webhook, checkout_client, or an API path fragment."},
        {"name": "method", "description": "Main label: Stripe event type, checkout step name, or API summary."},
        {"name": "url", "description": "Logical endpoint: Stripe event URL, your billing route, or checkout journey path."},
        {"name": "headers", "description": "Not stored today; empty."},
        {"name": "request_data", "description": "JSON sent or received (webhook body, API request, or client checkout step payload)."},
        {"name": "response_data", "description": "JSON outcome (handler result, HTTP response, or Stripe object echo)."},
        {"name": "date_added", "description": "When the row was created."},
        {"name": "date_modified", "description": "Same as date_added (rows are append-only)."},
    ],
    "stripe_checkout_phases": [
        {
            "title": "Start checkout",
            "stripe": "Customer begins on your site; you may create a Stripe Checkout Session or collect card with Elements.",
            "logged_as": "checkout_journey (e.g. checkout_opened, going_to_stripe) and/or billing_api POST /billing/create-checkout.",
        },
        {
            "title": "Return / confirmation",
            "stripe": "After payment, Stripe sends webhooks with session, subscription, invoice, or payment_intent payloads.",
            "logged_as": "scope stripe_webhook; method = event type (e.g. checkout.session.completed).",
        },
        {
            "title": "Charge / subscription active",
            "stripe": "Successful charge and subscription state updates in Stripe.",
            "logged_as": "checkout.session.completed, invoice.payment_succeeded, payment_intent.succeeded; or billing_api subscribe success.",
        },
    ],
}


def _json_cell(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, (dict, list)):
        try:
            return json.dumps(val, default=str)
        except Exception:
            return str(val)
    return str(val)


def _fetch_activity_logs_for_subscription(
    db: Session,
    tenant: Tenant,
    limit: int = 200,
    *,
    stripe_invoice_id: Optional[str] = None,
    subscription_id_for_view: Optional[str] = None,
    plan_slug_for_view: Optional[str] = None,
) -> list:
    """
    Return activity log rows for the admin Order info -> Log/history tab.

    - Default: scope to the tenant's **current** Stripe subscription (existing behaviour).
    - When ``stripe_invoice_id`` is set (``in_...``): scope to that **invoice** and its
      subscription id (for the order row the admin clicked), plus checkout journey
      lines in a short window that mention the **view** plan slug - not the tenant's
      current plan after an upgrade.
    """
    sub_id: Optional[str] = tenant.stripe_subscription_id
    current_plan: Optional[str] = tenant.subscription_plan or ""

    def _jsonb_has(col, needle: str):
        return cast(col, String).contains(needle)

    inv_q = (stripe_invoice_id or "").strip()
    sub_view = (subscription_id_for_view or "").strip()
    slug_for_journey = (plan_slug_for_view or "").strip() or current_plan or ""

    if inv_q.startswith("in_"):
        needles: list = [
            or_(
                _jsonb_has(TenantPaymentActivityLog.request_body, inv_q),
                _jsonb_has(TenantPaymentActivityLog.response_body, inv_q),
            )
        ]
        if sub_view.startswith("sub_"):
            needles.append(
                or_(
                    _jsonb_has(TenantPaymentActivityLog.request_body, sub_view),
                    _jsonb_has(TenantPaymentActivityLog.response_body, sub_view),
                )
            )

        base_matched = (
            db.query(TenantPaymentActivityLog)
            .filter(TenantPaymentActivityLog.tenant_id == tenant.id, or_(*needles))
            .order_by(TenantPaymentActivityLog.created_at.asc())
            .all()
        )

        session_id: Optional[str] = None
        for r in base_matched:
            for blob in (r.request_body, r.response_body):
                if not isinstance(blob, dict):
                    continue
                cs = blob.get("stripe_session_id")
                if isinstance(cs, str) and cs.startswith("cs_"):
                    session_id = cs
                    break
                data_obj = (blob.get("data") or {}).get("object") or {}
                if isinstance(data_obj, dict):
                    obj_id = data_obj.get("id", "")
                    if isinstance(obj_id, str) and obj_id.startswith("cs_"):
                        session_id = obj_id
                        break
            if session_id:
                break

        final_conds: list = list(needles)
        if session_id:
            final_conds.append(
                or_(
                    _jsonb_has(TenantPaymentActivityLog.request_body, session_id),
                    _jsonb_has(TenantPaymentActivityLog.response_body, session_id),
                )
            )

        if base_matched:
            window_start = base_matched[0].created_at - timedelta(hours=4)
            journey_cond = and_(
                TenantPaymentActivityLog.log_kind == "checkout_journey",
                TenantPaymentActivityLog.created_at >= window_start,
            )
            if slug_for_journey and slug_for_journey != "free":
                journey_cond = and_(
                    journey_cond,
                    or_(
                        _jsonb_has(TenantPaymentActivityLog.request_body, slug_for_journey),
                        _jsonb_has(TenantPaymentActivityLog.response_body, slug_for_journey),
                    ),
                )
            final_conds.append(journey_cond)

        rows = (
            db.query(TenantPaymentActivityLog)
            .filter(TenantPaymentActivityLog.tenant_id == tenant.id, or_(*final_conds))
            .order_by(TenantPaymentActivityLog.created_at.desc())
            .limit(limit)
            .all()
        )
        if not rows:
            rows = (
                db.query(TenantPaymentActivityLog)
                .filter(TenantPaymentActivityLog.tenant_id == tenant.id, or_(*needles))
                .order_by(TenantPaymentActivityLog.created_at.desc())
                .limit(limit)
                .all()
            )
        # Invoice-scoped view: do not fall back to unrelated tenant logs.
        return rows

    if not sub_id:
        return (
            db.query(TenantPaymentActivityLog)
            .filter(TenantPaymentActivityLog.tenant_id == tenant.id)
            .order_by(TenantPaymentActivityLog.created_at.desc())
            .limit(limit)
            .all()
        )

    # Step 1 - logs that directly mention the subscription ID anywhere in the body
    sub_id_cond = or_(
        _jsonb_has(TenantPaymentActivityLog.request_body, sub_id),
        _jsonb_has(TenantPaymentActivityLog.response_body, sub_id),
    )
    sub_matched = (
        db.query(TenantPaymentActivityLog)
        .filter(TenantPaymentActivityLog.tenant_id == tenant.id, sub_id_cond)
        .order_by(TenantPaymentActivityLog.created_at.asc())
        .all()
    )

    # Step 2 - extract checkout session ID (cs_xxx) from those logs
    session_id: Optional[str] = None
    for r in sub_matched:
        for blob in (r.request_body, r.response_body):
            if not isinstance(blob, dict):
                continue
            # billing API log style: response_body has stripe_session_id
            cs = blob.get("stripe_session_id")
            if isinstance(cs, str) and cs.startswith("cs_"):
                session_id = cs
                break
            # webhook style: data.object.id is cs_xxx for checkout.session events
            data_obj = (blob.get("data") or {}).get("object") or {}
            if isinstance(data_obj, dict):
                obj_id = data_obj.get("id", "")
                if isinstance(obj_id, str) and obj_id.startswith("cs_"):
                    session_id = obj_id
                    break
        if session_id:
            break

    # Step 3 - build the combined filter
    conditions: list = [sub_id_cond]

    if session_id:
        conditions.append(
            or_(
                _jsonb_has(TenantPaymentActivityLog.request_body, session_id),
                _jsonb_has(TenantPaymentActivityLog.response_body, session_id),
            )
        )

    if sub_matched:
        # window_start: 4 hours before the earliest subscription-linked log
        window_start = sub_matched[0].created_at - timedelta(hours=4)
        journey_cond = and_(
            TenantPaymentActivityLog.log_kind == "checkout_journey",
            TenantPaymentActivityLog.created_at >= window_start,
        )
        # Also narrow by plan slug when we know it, so Package 1 journey steps
        # don't bleed into Package 2's view when both were bought within 4 hours.
        if current_plan and current_plan != "free":
            journey_cond = and_(
                journey_cond,
                or_(
                    _jsonb_has(TenantPaymentActivityLog.request_body, current_plan),
                    _jsonb_has(TenantPaymentActivityLog.response_body, current_plan),
                ),
            )
        conditions.append(journey_cond)

    rows = (
        db.query(TenantPaymentActivityLog)
        .filter(
            TenantPaymentActivityLog.tenant_id == tenant.id,
            or_(*conditions),
        )
        .order_by(TenantPaymentActivityLog.created_at.desc())
        .limit(limit)
        .all()
    )
    # If the tenant has a subscription id but no stored log row mentions it yet (e.g. webhook never
    # reached the app, or create-checkout logged subscription=null while session was still open),
    # the scoped filter returns nothing - fall back to recent tenant-wide logs so admins are not blind.
    if not rows:
        return (
            db.query(TenantPaymentActivityLog)
            .filter(TenantPaymentActivityLog.tenant_id == tenant.id)
            .order_by(TenantPaymentActivityLog.created_at.desc())
            .limit(limit)
            .all()
        )
    return rows


def _stripe_gateway_log_row(
    tenant: Tenant,
    r: TenantPaymentActivityLog,
    *,
    order_id_display: Optional[str] = None,
) -> Dict[str, Any]:
    """One row for the admin Stripe gateway log table (order_logs-style export columns)."""
    hp_raw = r.http_path or ""
    hp = hp_raw.lower()
    st = (r.stripe_event_type or "").strip()
    summ = (r.summary or "").strip()
    base = (settings.WEBHOOK_BASE_URL or "").rstrip("/")

    if hp and "webhook" in hp:
        scope = "stripe_webhook"
        path = hp_raw or "/billing/webhook"
        url = f"{base}{path}" if base else f"POST {path}"
    elif r.log_kind == "checkout_journey":
        scope = "checkout_client"
        path = hp_raw or "/billing/checkout-journey"
        url = f"{base}{path}" if base else f"POST {path}"
    elif hp_raw.strip():
        scope = hp_raw[:500]
        url = f"{base}{hp_raw}" if base else f"POST {hp_raw}"
    else:
        scope = (r.log_kind or "")[:500]
        url = f"{base}/billing" if base else "POST /billing"

    if st:
        method = st[:500]
        if "webhook" not in hp:
            eid = (r.stripe_event_id or "").strip()
            url = "https://api.stripe.com/v1/events" + (f"/{eid}" if eid else "")
    elif summ:
        method = summ[:500]
    else:
        method = (r.log_kind or "log")[:500]

    ca = r.created_at.isoformat() + "Z" if r.created_at else None

    return {
        "log_id": str(r.id),
        "order_id": order_id_display or tenant.stripe_subscription_id or str(tenant.id),
        "customer_id": str(tenant.id),
        "category": "",
        "scope": scope,
        "method": method,
        "url": url,
        "headers": "",
        "request_data": _json_cell(r.request_body),
        "response_data": _json_cell(r.response_body),
        "date_added": ca,
        "date_modified": ca,
    }


def _payment_logs_already_cover_subscription(rows: list, subscription_id: str) -> bool:
    """True if stored webhook-style rows already reference this subscription id."""
    needle = str(subscription_id)
    for row in rows:
        et = str(row.get("stripe_event_type") or "")
        if not et.startswith("customer.subscription."):
            continue
        for blob in (row.get("request_body"), row.get("response_body")):
            if blob is None:
                continue
            if isinstance(blob, dict):
                obj = (blob.get("data") or {}).get("object") or {}
                if str(obj.get("id") or "") == needle:
                    return True
                if str(blob.get("subscription") or "") == needle:
                    return True
            try:
                if needle in json.dumps(blob, default=str):
                    return True
            except Exception:
                pass
    return False


def _stripe_cancel_supplement_rows(
    tenant: Tenant,
    payment_activity_logs: list,
    current_sub_id: Optional[str] = None,
) -> list:
    """
    Log/history is normally fed by Stripe webhooks. If the terminal never shows POST /api/billing/webhook,
    cancellations still exist in Stripe - list canceled subscriptions for this customer and surface them
    here (deduped against rows that already came from webhooks).

    When `current_sub_id` is supplied (the tenant's active subscription), only that subscription is
    considered for supplement rows. This prevents previous/cancelled subscriptions from the same
    Stripe customer bleeding into the current order's log view.
    """
    cid = (tenant.stripe_customer_id or "").strip()
    if not cid or not (settings.STRIPE_SECRET_KEY or "").strip():
        return []
    try:
        import stripe as stripe_lib

        stripe_lib.api_key = settings.STRIPE_SECRET_KEY
        out: list = []
        for sub in stripe_lib.Subscription.list(customer=cid, status="canceled", limit=30).auto_paging_iter():
            if len(out) >= 20:
                break
            sub_d = sub.to_dict() if hasattr(sub, "to_dict") else dict(sub)
            sid = sub_d.get("id")
            if not sid:
                continue
            # Only surface supplement rows for the subscription currently being viewed.
            # Old/previous subscriptions are intentionally excluded - their webhook logs
            # belong to a different order and must not bleed into this one's log view.
            if current_sub_id and str(sid) != str(current_sub_id):
                continue
            if _payment_logs_already_cover_subscription(payment_activity_logs, str(sid)):
                continue
            ended_ts = sub_d.get("ended_at") or sub_d.get("canceled_at")
            if ended_ts:
                ca = datetime.fromtimestamp(int(ended_ts), tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            else:
                ca = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            cap = sub_d.get("cancel_at_period_end")
            st = sub_d.get("status") or "canceled"
            desc_bits = [
                "Stripe shows this subscription as ended. This line was added from a live Stripe lookup while "
                "opening this order, because no webhook log for this subscription id was stored yet.",
            ]
            if cap:
                desc_bits.append("It was scheduled to cancel at period end.")
            desc_bits.append(f"Stripe status: {st}.")
            out.append(
                {
                    "id": f"stripe-live-{sid}",
                    "log_kind": "payment_leave",
                    "stripe_event_id": None,
                    "stripe_event_type": "stripe_api.subscription.canceled",
                    "summary": f"Stripe live: subscription {sid} ({st})",
                    "audience_title": "Subscription canceled (read from Stripe)",
                    "audience_description": " ".join(desc_bits)[:7900],
                    "request_body": {
                        "source": "stripe_subscription_list",
                        "subscription_id": sid,
                        "status": st,
                        "cancel_at_period_end": cap,
                        "canceled_at": sub_d.get("canceled_at"),
                        "ended_at": sub_d.get("ended_at"),
                    },
                    "response_body": None,
                    "http_path": "stripe.Subscription.list(status=canceled)",
                    "http_status": 200,
                    "error_message": None,
                    "created_at": ca,
                }
            )
        return out
    except Exception as ex:
        logger.debug("stripe cancel supplement skipped: %s", ex)
        return []


def _apply_stripe_payment_method_to_result(result: dict, pm: dict) -> None:
    """Merge card + billing fields from a Stripe PaymentMethod, Card, or legacy source dict."""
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


def _fetch_stripe_payment_details(
    stripe_customer_id: Optional[str],
    stripe_subscription_id: Optional[str] = None,
) -> dict:
    """
    Fetch payment method details from Stripe for admin UI (card last4, billing, last invoice).

    Order of resolution:
    1. Customer invoice_settings.default_payment_method and legacy default_source
    2. Subscription default_payment_method (Checkout often sets PM here but not on the customer)
    3. First card PaymentMethod attached to the customer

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
            _apply_stripe_payment_method_to_result(result, pm)

        # Hosted Checkout / subscriptions: PM is often on the subscription only.
        if not result.get("card_last4") and stripe_subscription_id:
            try:
                sub = stripe_lib.Subscription.retrieve(
                    stripe_subscription_id,
                    expand=["default_payment_method"],
                )
                spm = sub.get("default_payment_method")
                if isinstance(spm, str) and spm:
                    spm = stripe_lib.PaymentMethod.retrieve(spm)
                if isinstance(spm, dict):
                    _apply_stripe_payment_method_to_result(result, spm)
            except Exception as sub_exc:
                logger.debug(
                    "Stripe subscription payment method for %s: %s",
                    stripe_subscription_id,
                    sub_exc,
                )

        # Any card attached to the customer (not necessarily default on invoice settings)
        if not result.get("card_last4") and stripe_customer_id:
            try:
                pml = stripe_lib.PaymentMethod.list(customer=stripe_customer_id, type="card", limit=5)
                for row in pml.get("data") or []:
                    if isinstance(row, dict) and row.get("card"):
                        _apply_stripe_payment_method_to_result(result, row)
                        break
            except Exception as pm_exc:
                logger.debug("Stripe PaymentMethod.list for %s: %s", stripe_customer_id, pm_exc)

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


def _fetch_stripe_subscription_summary(stripe_subscription_id: Optional[str]) -> Optional[dict]:
    """Current billing period end and optional active Stripe coupon on the subscription."""
    if not stripe_subscription_id or not settings.STRIPE_SECRET_KEY:
        return None
    try:
        import stripe as stripe_lib
        stripe_lib.api_key = settings.STRIPE_SECRET_KEY
        sub = stripe_lib.Subscription.retrieve(
            stripe_subscription_id,
            expand=["discount.coupon"],
        )
        out: dict = {
            "status": sub["status"],
            "current_period_start": sub["current_period_start"],
            "current_period_end": sub["current_period_end"],
            "cancel_at_period_end": bool(sub["cancel_at_period_end"]),
            "discount_coupon": None,
        }
        disc = sub.get("discount")
        if isinstance(disc, dict):
            coup = disc.get("coupon")
            if isinstance(coup, dict):
                out["discount_coupon"] = {
                    "id": coup.get("id"),
                    "name": coup.get("name"),
                    "percent_off": coup.get("percent_off"),
                    "amount_off": coup.get("amount_off"),
                    "currency": (coup.get("currency") or "usd").upper(),
                }
        return out
    except Exception as exc:
        logger.warning("Stripe subscription fetch failed for %s: %s", stripe_subscription_id, exc)
        return None


def _fetch_stripe_invoice_history(stripe_customer_id: Optional[str], limit: int = 24) -> list:
    """Recent paid/open invoices for admin payment history."""
    if not stripe_customer_id or not settings.STRIPE_SECRET_KEY:
        return []
    try:
        from app.api.admin.payments import (
            _build_charge_refund_totals,
            _normalise_invoice_status,
            _stripe_obj_to_dict,
        )

        import stripe as stripe_lib
        stripe_lib.api_key = settings.STRIPE_SECRET_KEY
        refund_by_charge = _build_charge_refund_totals(stripe_lib)
        invoices = stripe_lib.Invoice.list(customer=stripe_customer_id, limit=limit)
        out = []
        for inv_obj in invoices.get("data", []) or []:
            inv = inv_obj if isinstance(inv_obj, dict) else _stripe_obj_to_dict(inv_obj)
            tda = inv.get("total_discount_amounts") or []
            disc_cents = 0
            if isinstance(tda, list):
                for row in tda:
                    if isinstance(row, dict):
                        disc_cents += int(row.get("amount") or 0)
            discount_total = round(disc_cents / 100.0, 2) if disc_cents else None
            pay_label = (_normalise_invoice_status(inv, refund_by_charge) or "UnPaid").strip() or "UnPaid"
            out.append({
                "id": inv.get("id"),
                "number": inv.get("number"),
                "amount_paid": (inv.get("amount_paid") or 0) / 100.0,
                "currency": (inv.get("currency") or "usd").upper(),
                "status": inv.get("status"),
                "payment_status": pay_label,
                "created": inv.get("created"),
                "hosted_invoice_url": inv.get("hosted_invoice_url"),
                "discount_total": discount_total,
            })
        return out
    except Exception as exc:
        from app.api.admin.payments import _is_stripe_missing_customer_error, _mark_stripe_customer_missing

        if _is_stripe_missing_customer_error(exc):
            _mark_stripe_customer_missing(stripe_customer_id or "")
            logger.debug("Stripe customer missing for invoice history: %s", stripe_customer_id)
        else:
            logger.warning("Stripe invoice list failed for %s: %s", stripe_customer_id, exc)
        return []


def _invoice_history_row_from_stripe_dict(inv: Dict[str, Any]) -> Dict[str, Any]:
    """Build one ``invoice_history`` element from a Stripe invoice dict (same shape as list fetch)."""
    from app.api.admin.payments import _build_charge_refund_totals, _normalise_invoice_status

    if not (settings.STRIPE_SECRET_KEY or "").strip():
        return {}
    try:
        import stripe as stripe_lib
        stripe_lib.api_key = settings.STRIPE_SECRET_KEY
        refund_by_charge = _build_charge_refund_totals(stripe_lib)
        tda = inv.get("total_discount_amounts") or []
        disc_cents = 0
        if isinstance(tda, list):
            for row in tda:
                if isinstance(row, dict):
                    disc_cents += int(row.get("amount") or 0)
        discount_total = round(disc_cents / 100.0, 2) if disc_cents else None
        pay_label = (_normalise_invoice_status(inv, refund_by_charge) or "UnPaid").strip() or "UnPaid"
        return {
            "id": inv.get("id"),
            "number": inv.get("number"),
            "amount_paid": (inv.get("amount_paid") or 0) / 100.0,
            "currency": (inv.get("currency") or "usd").upper(),
            "status": inv.get("status"),
            "payment_status": pay_label,
            "created": inv.get("created"),
            "hosted_invoice_url": inv.get("hosted_invoice_url"),
            "discount_total": discount_total,
        }
    except Exception as exc:
        logger.warning("invoice history row from dict failed: %s", exc)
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


def plan_purchased_usage_for_tenant(
    db: Session,
    tenant: Tenant,
    *,
    snapshot_override: Optional[Dict[str, Any]] = None,
    for_usage_log: bool = False,
    entitlement_id_override: Optional[UUID] = None,
    package_status: Optional[str] = None,
) -> dict:
    """Plan snapshot + merged builder lines + monthly usage (admin tenant & subscription detail)."""
    snap_use = snapshot_override if isinstance(snapshot_override, dict) else None
    if snap_use is None and isinstance(tenant.subscription_plan_snapshot, dict):
        snap_use = tenant.subscription_plan_snapshot
    slug = (snap_use or {}).get("plan_slug") if snap_use else None
    slug = ((slug or tenant.subscription_plan or "") or "").strip() or "free"
    plan = db.query(Plan).filter(Plan.slug == slug).first()
    now = datetime.utcnow()
    current_month = now.strftime("%Y-%m")

    from app.services.feature_usage_registry import FeatureUsageRegistry

    reg = FeatureUsageRegistry(db)
    active_eid = reg.active_entitlement_id(tenant)
    use_historical = False
    if entitlement_id_override is not None:
        if active_eid is None or entitlement_id_override != active_eid:
            use_historical = True
        elif package_status == "suspended":
            use_historical = True
    if use_historical:
        usage_agg = reg.get_usage_aggregates_for_entitlement_id(tenant, entitlement_id_override)
    else:
        usage_agg = reg.get_usage_aggregates(tenant)
    current_usage = db.query(TenantUsage).filter(
        TenantUsage.tenant_id == tenant.id, TenantUsage.month_year == current_month
    ).first()

    snap = snap_use
    live_builder: list = []
    live_fl: dict = {}
    if plan:
        live_builder = plan.builder_line_items or []
        live_fl = plan.feature_limits or {}

    snap_builder = (snap or {}).get("builder_line_items") or []
    snap_fl = (snap or {}).get("feature_limits") or {}
    if not isinstance(snap_fl, dict):
        snap_fl = {}

    # When the subscription snapshot includes package builder lines, that is the full entitlement
    # (do not merge in live catalog lines the customer did not purchase).
    if isinstance(snap_builder, list) and len(snap_builder) > 0:
        merged_builder = snap_builder
        merged_feature_limits = merge_feature_limits_from_builder(snap_builder, snap_fl)
    elif for_usage_log:
        # Usage log must reflect the frozen snapshot only - never fill from live Plan.builder_line_items.
        merged_builder = list(snap_builder) if isinstance(snap_builder, list) else []
        merged_feature_limits = merge_feature_limits_from_builder(merged_builder, snap_fl)
    else:
        merged_builder = _merge_builder_snap_live(snap_builder, live_builder)
        combined_fl = {**(live_fl or {}), **(snap_fl or {})}
        merged_feature_limits = merge_feature_limits_from_builder(merged_builder, combined_fl)

    snap_features_raw = (snap or {}).get("features") if snap else None
    if isinstance(snap_features_raw, list) and len(snap_features_raw) > 0:
        plan_features_out = [str(x).strip() for x in snap_features_raw if str(x).strip()]
    else:
        plan_features_out = list(plan.features) if plan else []

    price = plan.price_monthly if plan else 0
    plan_payload = {
        "id": str(plan.id) if plan else None,
        "slug": plan.slug if plan else slug,
        "name": plan.name if plan else slug,
        "price_monthly": price,
        "max_calls_per_month": plan.max_calls_per_month if plan else int((snap or {}).get("max_calls_per_month") or 0),
        "max_documents": plan.max_documents if plan else int((snap or {}).get("max_documents") or 0),
        "features": plan_features_out,
    }
    if for_usage_log:
        enriched = enrich_plan_dict(
            {
                "features": plan_features_out,
                "feature_limits": dict(merged_feature_limits) if isinstance(merged_feature_limits, dict) else {},
                "builder_line_items": merged_builder,
                "max_calls_per_month": plan_payload["max_calls_per_month"],
                "max_documents": plan_payload["max_documents"],
            }
        )
        plan_payload["feature_limits"] = enriched.get("feature_limits") or {}
        plan_payload["builder_line_items"] = enriched.get("builder_line_items") or []
        if enriched.get("max_calls_per_month") is not None:
            plan_payload["max_calls_per_month"] = int(enriched["max_calls_per_month"])
        if enriched.get("max_documents") is not None:
            plan_payload["max_documents"] = int(enriched["max_documents"])
    elif plan:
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

    purchased = {
        "snapshot": snap,
        "builder_line_items": merged_builder,
        "feature_limits": merged_feature_limits,
        "billing_period_months": (snap or {}).get("billing_period_months"),
    }

    calls_cap = int(plan_payload.get("max_calls_per_month") or 0)
    docs_cap = int(plan_payload.get("max_documents") or 0)

    cu = {
        "month": current_month,
        "calls_used": int(usage_agg.get("calls_used") or 0),
        "calls_limit": calls_cap,
        "calls_remaining": max(calls_cap - int(usage_agg.get("calls_used") or 0), 0),
        "documents_used": int(usage_agg.get("documents_used") or 0),
        "documents_limit": docs_cap,
        "documents_remaining": max(docs_cap - int(usage_agg.get("documents_used") or 0), 0),
        "tokens_used": int(usage_agg.get("tokens_used") or 0),
        "entitlement_id": usage_agg.get("entitlement_id"),
        "period_started_at": usage_agg.get("period_started_at"),
        "period_ends_at": usage_agg.get("period_ends_at"),
        "usage_frozen": bool(usage_agg.get("usage_frozen")),
        "package_status": package_status or ("suspended" if use_historical else "active"),
    }

    plan_feature_keys: set[str] = set()
    for f in plan_features_out or []:
        s = str(f).strip()
        if s:
            plan_feature_keys.add(s)
    for item in merged_builder or []:
        if not isinstance(item, dict):
            continue
        fk = item.get("feature_key")
        if fk:
            plan_feature_keys.add(str(fk).strip())
    fl_for_keys = plan_payload.get("feature_limits") or {}
    if isinstance(fl_for_keys, dict):
        for fk in fl_for_keys.keys():
            if fk:
                plan_feature_keys.add(str(fk).strip())

    if for_usage_log and not use_historical:
        if calls_cap > 0 and not any(k in ("outbound_calling", "inbound_calling") for k in plan_feature_keys):
            plan_feature_keys.add("outbound_calling")
        if docs_cap > 0 and not any(k in ("knowledge_base_calling", "knowledge_base_chat") for k in plan_feature_keys):
            plan_feature_keys.add("knowledge_base_calling")
        us_calls = int(usage_agg.get("calls_used") or 0)
        us_docs = int(usage_agg.get("documents_used") or 0)
        us_tok = int(usage_agg.get("tokens_used") or 0)
        if us_calls > 0:
            plan_feature_keys.add("outbound_calling")
        if us_docs > 0:
            plan_feature_keys.add("knowledge_base_calling")
        if us_tok > 0:
            plan_feature_keys.add("knowledge_base_calling")
    elif for_usage_log and use_historical:
        us_calls = int(usage_agg.get("calls_used") or 0)
        us_docs = int(usage_agg.get("documents_used") or 0)
        feats_hist = usage_agg.get("features") or {}
        if us_calls > 0:
            plan_feature_keys.add("outbound_calling")
        if us_docs > 0:
            plan_feature_keys.add("knowledge_base_calling")
        for fk, val in feats_hist.items():
            if int(val or 0) > 0:
                plan_feature_keys.add(str(fk))

    plan_features_sorted = sorted(k for k in plan_feature_keys if k)
    if for_usage_log:
        plan_payload["features"] = plan_features_sorted

    cu["features"] = dict(usage_agg.get("features") or {})

    return {
        "plan": plan_payload,
        "purchased": purchased,
        "current_usage": cu,
    }


def _subscription_list_rows(db: Session) -> List[Dict[str, Any]]:
    """One row per tenant - current subscription snapshot (admin Subscriptions tab)."""
    tenants = db.query(Tenant).order_by(Tenant.created_at.desc()).all()
    plans = {p.slug: p for p in db.query(Plan).all()}
    now = datetime.utcnow()
    current_month = now.strftime("%Y-%m")

    tenant_ids = [t.id for t in tenants]
    primary_raw: dict = {}
    if tenant_ids:
        admins = (
            db.query(User)
            .filter(User.tenant_id.in_(tenant_ids), User.role == "admin")
            .order_by(User.tenant_id, User.created_at.asc())
            .all()
        )
        for u in admins:
            if u.tenant_id not in primary_raw:
                primary_raw[u.tenant_id] = u.full_name

    result: List[Dict[str, Any]] = []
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
        raw_name = primary_raw.get(t.id) or t.name
        first_name, last_name = split_full_name(raw_name)
        snap_name = (snap or {}).get("plan_name") if snap else None
        if isinstance(snap_name, str):
            snap_name = snap_name.strip() or None
        slug = (t.subscription_plan or "").strip()
        # DB default is often "free" with no Plan row - do not surface as a named package in admin lists.
        if not plan and not snap_name and slug in ("", "free"):
            display_plan_name = "-"
        else:
            display_plan_name = (plan.name if plan else None) or snap_name or slug or "-"
        raw_pm = (snap or {}).get("price_monthly") if snap else None
        snap_price = float(raw_pm) if isinstance(raw_pm, (int, float)) else None
        if plan is not None:
            list_price = float(plan.price_monthly or 0)
        elif snap_price is not None:
            list_price = snap_price
        else:
            list_price = 0.0
        tid = str(t.id)
        if t.stripe_subscription_id and (t.subscription_plan or "").strip() not in ("", "free"):
            pay_st, inv_st = "Paid", "paid"
        elif (t.subscription_plan or "").strip() not in ("", "free"):
            pay_st, inv_st = "UnPaid", "open"
        else:
            pay_st, inv_st = "UnPaid", "draft"
        result.append({
            "id": tid,
            "tenant_id": tid,
            "order_id": t.stripe_subscription_id or tid,
            "plan_id": pid,
            "name": t.name,
            "first_name": first_name,
            "last_name": last_name,
            "subscription_plan": t.subscription_plan,
            "plan_name": display_plan_name,
            "price": list_price,
            "stripe_customer_id": t.stripe_customer_id,
            "stripe_subscription_id": t.stripe_subscription_id,
            "payment_method": payment_method,
            "is_active": t.is_active,
            "invoice_status": inv_st,
            "payment_status": pay_st,
            "calls_used": usage.calls_count if usage else 0,
            "calls_limit": plan.max_calls_per_month if plan else 0,
            "docs_used": usage.documents_count if usage else 0,
            "docs_limit": plan.max_documents if plan else 0,
            "tokens_used": usage.tokens_used if usage else 0,
            "created_at": t.created_at.isoformat() if t.created_at else None,
        })
    return result


def _usage_log_order_rows_from_db(db: Session) -> List[Dict[str, Any]]:
    """Fast usage-log list from persisted ``usage_log_orders`` (no Stripe round-trip)."""
    orders = db.query(UsageLogOrder).order_by(UsageLogOrder.occurred_at.desc()).all()
    if not orders:
        return []

    tenant_ids = list({o.tenant_id for o in orders})
    tenants_by_id = {t.id: t for t in db.query(Tenant).filter(Tenant.id.in_(tenant_ids)).all()}
    plans = {p.slug: p for p in db.query(Plan).all()}

    primary_raw: Dict[Any, str] = {}
    admins = (
        db.query(User)
        .filter(User.tenant_id.in_(tenant_ids), User.role == "admin")
        .order_by(User.tenant_id, User.created_at.asc())
        .all()
    )
    for u in admins:
        primary_raw.setdefault(u.tenant_id, u.full_name)

    result: List[Dict[str, Any]] = []
    for o in orders:
        t = tenants_by_id.get(o.tenant_id)
        frozen = o.frozen_plan_snapshot if isinstance(o.frozen_plan_snapshot, dict) else {}
        plan_slug = (
            (frozen.get("plan_slug") or frozen.get("slug") or "").strip()
            or ((t.subscription_plan or "").strip() if t else "")
            or "free"
        )
        pl = plans.get(plan_slug)
        snap_name = (frozen.get("plan_name") or "").strip() if frozen else ""
        display_plan = snap_name or (pl.name if pl else None) or plan_slug or "-"
        raw_name = primary_raw.get(o.tenant_id) or (t.name if t else "") or "-"
        first_name, last_name = split_full_name(raw_name)
        inv_id = (o.stripe_invoice_id or "").strip()
        order_id_display = (o.order_label or "").strip() or inv_id or str(o.id)
        amount_usd = round((o.amount_cents or 0) / 100.0, 2) if o.amount_cents is not None else None
        created_iso = o.occurred_at.isoformat() if o.occurred_at else None

        result.append({
            "id": inv_id or str(o.id),
            "tenant_id": str(o.tenant_id),
            "order_id": order_id_display,
            "stripe_invoice_id": inv_id or None,
            "usage_log_order_id": str(o.id),
            "invoice_number": None,
            "plan_id": str(pl.id) if pl else (frozen.get("plan_id") if frozen else None),
            "name": t.name if t else raw_name,
            "first_name": first_name,
            "last_name": last_name,
            "subscription_plan": plan_slug,
            "plan_name": display_plan,
            "price": amount_usd,
            "stripe_customer_id": (t.stripe_customer_id if t else None),
            "stripe_subscription_id": o.stripe_subscription_id or (t.stripe_subscription_id if t else None),
            "payment_method": "stripe",
            "is_active": (o.status or "").lower() == "active",
            "invoice_status": "paid",
            "payment_status": "Paid",
            "calls_used": 0,
            "calls_limit": 0,
            "docs_used": 0,
            "docs_limit": 0,
            "tokens_used": 0,
            "created_at": created_iso,
        })
    return result


def _stripe_invoice_order_rows_internal(db: Session) -> Optional[List[Dict[str, Any]]]:
    """
    One row per Stripe invoice for known tenants (same shape as admin Orders list rows).
    Returns None when Stripe is unavailable or listing fails (caller falls back to tenants).
    """
    from app.api.admin.payments import (
        _build_charge_refund_totals,
        _build_tenant_index,
        collect_invoices_all_tenants,
        _normalise_invoice_status,
        _to_iso_from_unix,
    )

    if not settings.STRIPE_SECRET_KEY:
        return None

    tenant_idx = _build_tenant_index(db)
    if not tenant_idx:
        return None

    plans = {p.slug: p for p in db.query(Plan).all()}
    tenants_by_id = {str(t.id): t for t in db.query(Tenant).all()}

    try:
        import stripe as stripe_lib
        stripe_lib.api_key = settings.STRIPE_SECRET_KEY
    except Exception as exc:
        logger.warning("stripe import failed for invoice rows: %s", exc)
        return None

    raw: List[Dict[str, Any]] = []
    refund_by_charge: Dict[str, int] = {}
    try:
        refund_by_charge = _build_charge_refund_totals(stripe_lib)
        raw = collect_invoices_all_tenants(
            stripe_lib,
            list(tenant_idx.keys()),
            limit=40,
            max_pages=1,
        )
    except Exception as exc:
        logger.warning("Stripe Invoice.list (usage log source) failed: %s", exc)
        return None

    result: List[Dict[str, Any]] = []
    for inv in raw:
        cust_id = inv.get("customer")
        if isinstance(cust_id, dict):
            cust_id = cust_id.get("id")
        tinfo = tenant_idx.get(cust_id) if cust_id else None
        if not tinfo:
            continue

        status = (inv.get("status") or "").lower()
        amount_paid = int(inv.get("amount_paid") or 0)
        total_cents = int(inv.get("total") or 0)
        amt_due = int(inv.get("amount_due") or 0)
        status_label = ((_normalise_invoice_status(inv, refund_by_charge) or "UnPaid").strip() or "UnPaid")
        display_cents = amount_paid if (status == "paid" and amount_paid > 0) else max(total_cents, amt_due)

        tenant_id = tinfo["tenant_id"]
        trow = tenants_by_id.get(tenant_id)
        tenant_plan = (trow.subscription_plan if trow else "") or (tinfo.get("subscription_plan") or "") or "free"
        plan_slug = _invoice_plan_slug_guess(inv, tenant_plan)
        pl = plans.get(plan_slug)
        snap_name = None
        if trow and isinstance(trow.subscription_plan_snapshot, dict):
            snap_name = (trow.subscription_plan_snapshot.get("plan_name") or "").strip() or None
        line_label = _invoice_lines_package_label(inv)
        if line_label != "-":
            display_plan = line_label
        elif pl:
            display_plan = pl.name
        elif snap_name:
            display_plan = snap_name
        else:
            display_plan = plan_slug or "-"

        st = inv.get("status_transitions") or {}
        paid_at = st.get("paid_at") if isinstance(st, dict) else None
        created_iso = _to_iso_from_unix(paid_at) if (paid_at and status == "paid") else _to_iso_from_unix(inv.get("created"))

        price = round(display_cents / 100.0, 2)
        inv_id = inv.get("id") or ""
        inv_num = inv.get("number")
        order_id_display = str(inv_num).strip() if inv_num else inv_id
        sub_from_inv = _invoice_subscription_id(inv)

        result.append({
            "id": inv_id,
            "tenant_id": tenant_id,
            "order_id": order_id_display,
            "stripe_invoice_id": inv_id,
            "invoice_number": inv_num,
            "plan_id": str(pl.id) if pl else None,
            "name": tinfo["name"],
            "first_name": tinfo.get("first_name"),
            "last_name": tinfo.get("last_name"),
            "subscription_plan": plan_slug,
            "plan_name": display_plan,
            "price": price,
            "stripe_customer_id": cust_id,
            "stripe_subscription_id": sub_from_inv or tinfo.get("stripe_subscription_id"),
            "payment_method": "stripe",
            "is_active": status == "paid" and amount_paid > 0,
            "invoice_status": status,
            "payment_status": status_label,
            "calls_used": 0,
            "calls_limit": 0,
            "docs_used": 0,
            "docs_limit": 0,
            "tokens_used": 0,
            "created_at": created_iso,
        })

    result.sort(key=lambda r: (r.get("created_at") or ""), reverse=True)

    # Attach usage_log_order_id so the frontend can link directly to the frozen per-order view.
    inv_ids_res = [r["stripe_invoice_id"] for r in result if r.get("stripe_invoice_id")]
    if inv_ids_res:
        ulo_map: Dict[str, str] = {}
        for ulo in db.query(UsageLogOrder).filter(UsageLogOrder.stripe_invoice_id.in_(inv_ids_res)).all():
            if ulo.stripe_invoice_id:
                ulo_map[ulo.stripe_invoice_id] = str(ulo.id)
        for r in result:
            r["usage_log_order_id"] = ulo_map.get(r.get("stripe_invoice_id") or "", None)

    return result


def _reconcile_frozen_snapshot_with_stripe_invoice(
    db: Session,
    ulo: UsageLogOrder,
    frozen: Optional[Dict[str, Any]],
    *,
    expect_customer_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    If ``usage_log_orders.frozen_plan_snapshot`` was written from the tenant's *current* row after a
    later upgrade, it can disagree with this invoice's Stripe line items. Prefer invoice-derived
    snapshot when slug or effective monthly price clearly disagrees (read-time repair; no DB write).
    """
    out: Dict[str, Any] = dict(frozen) if isinstance(frozen, dict) else {}
    if not out:
        return out
    inv_id = ulo.stripe_invoice_id
    if not isinstance(inv_id, str) or not inv_id.startswith("in_"):
        return out
    try:
        from app.services.stripe_tenant_sync import frozen_plan_snapshot_from_stripe_invoice

        inv_snap = frozen_plan_snapshot_from_stripe_invoice(
            db, {"id": inv_id}, expect_customer_id=expect_customer_id
        )
        if not isinstance(inv_snap, dict) or not inv_snap:
            return out
        slug_db = (out.get("plan_slug") or "").strip().lower()
        slug_iv = (inv_snap.get("plan_slug") or "").strip().lower()
        try:
            pm_db = float(out.get("price_monthly") or 0)
        except (TypeError, ValueError):
            pm_db = 0.0
        try:
            pm_iv = float(inv_snap.get("price_monthly") or 0)
        except (TypeError, ValueError):
            pm_iv = 0.0
        prefer = False
        if slug_iv and slug_db and slug_iv != slug_db:
            prefer = True
        elif slug_iv and slug_iv == slug_db and pm_iv > 0 and pm_db > 0:
            mx = max(pm_db, pm_iv)
            if mx > 0 and abs(pm_iv - pm_db) / mx > 0.10:
                prefer = True
        elif slug_iv and not slug_db:
            prefer = True
        if prefer:
            return dict(inv_snap)
    except Exception as ex:
        logger.debug("reconcile frozen snapshot with Stripe invoice skipped: %s", ex)
    return out


@router.get("/usage-log")
def list_usage_log(
    q: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    refresh_stripe: bool = Query(
        False,
        description="When true, rebuild the list from Stripe invoices (slow). Default uses DB usage_log_orders.",
    ),
    admin: AdminUser = Depends(require_permission("billing")),
    db: Session = Depends(get_db),
):
    """
    Admin Usage log: one row per commercial order.

    Default: persisted ``usage_log_orders`` (fast, no per-tenant Stripe calls).
    Pass ``refresh_stripe=true`` to rebuild from Stripe invoices (same as Orders).
    Falls back to one row per tenant when neither source is available.
    """
    needle = (q or "").strip().lower()
    raw_rows: List[Dict[str, Any]] = []
    list_source = "tenants_fallback"

    if not refresh_stripe:
        db_rows = _usage_log_order_rows_from_db(db)
        if db_rows:
            raw_rows = db_rows
            list_source = "usage_log_orders"

    if not raw_rows:
        inv_src = _stripe_invoice_order_rows_internal(db)
        if inv_src:
            raw_rows = inv_src
            list_source = "stripe_invoices"
        else:
            raw_rows = _subscription_list_rows(db)
            list_source = "tenants_fallback"

    rows_out: List[Dict[str, Any]] = []
    inv_ids = [r.get("stripe_invoice_id") for r in raw_rows if r.get("stripe_invoice_id")]
    id_map: Dict[str, UUID] = {}
    ulo_by_inv: Dict[str, UsageLogOrder] = {}
    if inv_ids:
        for ol in db.query(UsageLogOrder).filter(UsageLogOrder.stripe_invoice_id.in_(inv_ids)).all():
            if ol.stripe_invoice_id:
                id_map[ol.stripe_invoice_id] = ol.id
                ulo_by_inv[ol.stripe_invoice_id] = ol

    tenant_ids = list({UUID(str(r["tenant_id"])) for r in raw_rows if r.get("tenant_id")})
    tenants_by_id: Dict[UUID, Tenant] = {}
    if tenant_ids:
        for t in db.query(Tenant).filter(Tenant.id.in_(tenant_ids)).all():
            tenants_by_id[t.id] = t

    from app.services.usage_log_order_service import resolve_package_status_for_order

    for r in raw_rows:
        fn = (r.get("first_name") or "").strip()
        ln = (r.get("last_name") or "").strip()
        client_display = (f"{fn} {ln}").strip() or (r.get("name") or "").strip() or "-"
        inv_key = r.get("stripe_invoice_id") or ""
        oid = str(r.get("order_id") or r.get("id") or "")
        pkg = (r.get("plan_name") or "") or ""
        pslug = (r.get("subscription_plan") or "") or ""
        if needle:
            hay = [
                r.get("tenant_id") or "",
                oid,
                inv_key,
                r.get("name") or "",
                fn,
                ln,
                pkg,
                pslug,
            ]
            if not any(needle in str(x).lower() for x in hay):
                continue
        ul_oid = id_map.get(inv_key) if inv_key else None
        ulo = ulo_by_inv.get(inv_key) if inv_key else None
        tid_uuid = UUID(str(r["tenant_id"])) if r.get("tenant_id") else None
        trow = tenants_by_id.get(tid_uuid) if tid_uuid else None
        pkg_status = None
        if ulo and trow:
            pkg_status = resolve_package_status_for_order(ulo, trow.subscription_entitlement_id)
        elif trow and trow.subscription_entitlement_id:
            pkg_status = "active"
        rows_out.append({
            "usage_log_order_id": str(ul_oid) if ul_oid else None,
            "tenant_id": r["tenant_id"],
            "client_display": client_display,
            "order_id": oid,
            "package_name": pkg or pslug or "-",
            "plan_slug": pslug,
            "occurred_at": r.get("created_at"),
            "amount_usd": r.get("price"),
            "package_status": pkg_status,
        })

    total = len(rows_out)
    start = (page - 1) * page_size
    page_rows = rows_out[start : start + page_size]
    return {
        "page": page,
        "page_size": page_size,
        "total": total,
        "rows": page_rows,
        "list_source": list_source,
    }


@router.get("/usage-log/order/{order_id}")
def usage_log_order_detail(
    order_id: str,
    admin: AdminUser = Depends(require_permission("billing")),
    db: Session = Depends(get_db),
):
    """Usage log detail for one **persisted** order row (frozen snapshot + catalog rates at purchase)."""
    try:
        oid = UUID(order_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid order id")
    row = db.query(UsageLogOrder).filter(UsageLogOrder.id == oid).first()
    if not row:
        raise HTTPException(status_code=404, detail="Order not found")

    tenant = db.query(Tenant).filter(Tenant.id == row.tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    frozen = row.frozen_plan_snapshot if isinstance(row.frozen_plan_snapshot, dict) else {}
    frozen = _reconcile_frozen_snapshot_with_stripe_invoice(
        db,
        row,
        frozen,
        expect_customer_id=(tenant.stripe_customer_id or "").strip() or None,
    )
    from app.services.usage_log_order_service import (
        entitlement_id_from_snapshot,
        resolve_package_status_for_order,
    )

    order_eid = row.entitlement_id or entitlement_id_from_snapshot(frozen)
    pkg_status = resolve_package_status_for_order(row, tenant.subscription_entitlement_id)
    from app.services.feature_usage_registry import FeatureUsageRegistry

    reg = FeatureUsageRegistry(db)
    pu = plan_purchased_usage_for_tenant(
        db,
        tenant,
        snapshot_override=frozen,
        for_usage_log=True,
        entitlement_id_override=order_eid,
        package_status=pkg_status,
    )

    primary_admin = (
        db.query(User)
        .filter(User.tenant_id == tenant.id, User.role == "admin")
        .order_by(User.created_at.asc())
        .first()
    )
    raw_client_name = primary_admin.full_name if primary_admin else tenant.name
    client_first, client_last = split_full_name(raw_client_name)
    client_email = primary_admin.email if primary_admin else None

    plan_payload = pu["plan"]
    snap = frozen
    plan_id_str = (snap or {}).get("plan_id") or (plan_payload.get("id") or None)
    package_name = (snap or {}).get("plan_name") or plan_payload.get("name") or tenant.subscription_plan

    list_m = snap.get("list_price_monthly")
    eff_m = snap.get("price_monthly")
    cat_snap = (
        row.feature_module_catalog_snapshot
        if isinstance(getattr(row, "feature_module_catalog_snapshot", None), dict)
        else None
    )
    has_full_cat = bool(thin_rates_from_catalog_snapshot(cat_snap)) if cat_snap else False
    rates_for_pool: Dict[str, Any] = {}
    if cat_snap:
        from_cat = thin_rates_from_catalog_snapshot(cat_snap)
        if from_cat:
            rates_for_pool = from_cat
    if not rates_for_pool and isinstance(row.feature_rates_snapshot, dict):
        rates_for_pool = dict(row.feature_rates_snapshot)
    package_pool_estimate = package_pool_estimate_for_usage_log(pu, rates_for_pool)
    monthly_slices: list = []
    term_commitments: list = []
    bpm = int(snap.get("billing_period_months") or 1) if isinstance(snap, dict) else 1
    if bpm > 1 and order_eid:
        from copy import deepcopy

        from app.services.monthly_usage_buckets import (
            billing_period_months_from_snap,
            enrich_snapshot_feature_limits,
            list_monthly_slices_for_entitlement,
            term_commitment_summary,
        )

        snap_slices = deepcopy(frozen) if isinstance(frozen, dict) else {}
        if not snap_slices.get("limits_are_monthly"):
            snap_slices = enrich_snapshot_feature_limits(snap_slices)
        ent_row = reg.get_entitlement_usage_row(tenant.id, order_eid)
        if ent_row and billing_period_months_from_snap(snap_slices) > 1:
            monthly_slices = list_monthly_slices_for_entitlement(
                ent_row,
                snap_slices,
                include_open_month=pkg_status == "active",
                tenant=tenant,
                registry=reg,
                usage_frozen=pkg_status == "suspended",
            )
        fl = (snap_slices.get("feature_limits") or {}) if isinstance(snap_slices.get("feature_limits"), dict) else {}
        for fk in sorted(fl.keys()):
            tc = term_commitment_summary(snap_slices, fk)
            if tc:
                term_commitments.append(tc)
    from app.services.addon_entitlement_usage import build_entitlement_addon_usage_panel

    addon_usage = build_entitlement_addon_usage_panel(db, tenant, order_eid)
    return {
        "tenant": {
            "id": str(tenant.id),
            "name": tenant.name,
            "is_active": tenant.is_active,
            "created_at": tenant.created_at.isoformat() if tenant.created_at else None,
        },
        "client": {
            "first_name": client_first,
            "last_name": client_last,
            "email": client_email,
        },
        "order": {
            "order_id": row.order_label or row.stripe_invoice_id or str(row.id),
            "plan_id": plan_id_str,
            "package_name": package_name,
            "usage_log_order_id": str(row.id),
            "stripe_invoice_id": row.stripe_invoice_id,
            "source": row.source,
            "occurred_at": row.occurred_at.isoformat() if row.occurred_at else None,
            "amount_usd": round((row.amount_cents or 0) / 100.0, 2) if row.amount_cents is not None else None,
            "package_status": pkg_status,
            "ended_at": row.ended_at.isoformat() if row.ended_at else None,
            "entitlement_id": str(order_eid) if order_eid else None,
        },
        "pricing_at_purchase": {
            "list_price_monthly": float(list_m) if isinstance(list_m, (int, float)) else None,
            "effective_price_monthly": float(eff_m) if isinstance(eff_m, (int, float)) else None,
            "billing_period_months": snap.get("billing_period_months"),
            "currency": (row.currency or "usd").upper(),
        },
        "feature_rates_at_purchase": row.feature_rates_snapshot if isinstance(row.feature_rates_snapshot, dict) else {},
        "feature_module_catalog_snapshot": cat_snap,
        "feature_module_rates_frozen_meta": {
            "source": "recorded_payment",
            "usage_log_order_id": str(row.id),
            "frozen_at": row.occurred_at.isoformat() if row.occurred_at else None,
            "stripe_invoice_id": row.stripe_invoice_id,
            "has_full_catalog_snapshot": has_full_cat,
        },
        "plan": plan_payload,
        "purchased": pu["purchased"],
        "current_usage": pu["current_usage"],
        "package_pool_estimate": package_pool_estimate,
        "monthly_slices": monthly_slices,
        "term_commitments": term_commitments,
        "limits_are_monthly": bool(snap.get("limits_are_monthly")) if isinstance(snap, dict) else False,
        "addon_usage": addon_usage,
    }


@router.get("/usage-log/{tenant_id}")
def usage_log_detail(
    tenant_id: str,
    admin: AdminUser = Depends(require_permission("billing")),
    db: Session = Depends(get_db),
):
    """Purchased package, plan, and per-feature limits vs this month’s usage (no subscription-dashboard extras)."""
    try:
        tid = UUID(tenant_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid tenant id")
    tenant = db.query(Tenant).filter(Tenant.id == tid).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    if tenant.stripe_customer_id and (
        (tenant.subscription_plan or "free") == "free"
        or tenant.subscription_plan_snapshot is None
        or not tenant.stripe_subscription_id
    ):
        try:
            from app.services.stripe_tenant_sync import sync_tenant_plan_from_stripe

            if sync_tenant_plan_from_stripe(db, tenant):
                db.refresh(tenant)
        except Exception as ex:
            logger.warning("stripe_tenant_sync on usage_log_detail: %s", ex)

    pu = plan_purchased_usage_for_tenant(db, tenant, for_usage_log=True)
    plan_payload = pu["plan"]
    purchased_payload = pu["purchased"]
    current_usage_dict = pu["current_usage"]

    primary_admin = (
        db.query(User)
        .filter(User.tenant_id == tenant.id, User.role == "admin")
        .order_by(User.created_at.asc())
        .first()
    )
    raw_client_name = primary_admin.full_name if primary_admin else tenant.name
    client_first, client_last = split_full_name(raw_client_name)
    client_email = primary_admin.email if primary_admin else None

    snap = tenant.subscription_plan_snapshot if isinstance(tenant.subscription_plan_snapshot, dict) else None
    plan_id_str = (snap or {}).get("plan_id") or (plan_payload.get("id") or None)
    package_name = (snap or {}).get("plan_name") or plan_payload.get("name") or tenant.subscription_plan

    list_m = (snap or {}).get("list_price_monthly")
    eff_m = (snap or {}).get("price_monthly")

    # Module catalog for usage log: full catalog snapshot on order > thin rates on order > tenant snapshot > live catalog.
    feature_module_rates, rates_frozen_meta, _economics_note, feature_module_catalog_snapshot = get_frozen_feature_rates_bundle(
        db, tenant
    )

    rates_for_pool: Dict[str, Any] = dict(feature_module_rates or {})
    if isinstance(feature_module_catalog_snapshot, dict):
        from_cat = thin_rates_from_catalog_snapshot(feature_module_catalog_snapshot)
        if from_cat:
            rates_for_pool = from_cat
    package_pool_estimate = package_pool_estimate_for_usage_log(pu, rates_for_pool)

    from app.services.addon_entitlement_usage import build_entitlement_addon_usage_panel

    addon_usage = build_entitlement_addon_usage_panel(db, tenant, tenant.subscription_entitlement_id)

    return {
        "tenant": {
            "id": str(tenant.id),
            "name": tenant.name,
            "is_active": tenant.is_active,
            "created_at": tenant.created_at.isoformat() if tenant.created_at else None,
        },
        "client": {
            "first_name": client_first,
            "last_name": client_last,
            "email": client_email,
        },
        "order": {
            "order_id": tenant.stripe_subscription_id or str(tenant.id),
            "plan_id": plan_id_str,
            "package_name": package_name,
        },
        "pricing_from_snapshot": {
            "list_price_monthly": float(list_m) if isinstance(list_m, (int, float)) else None,
            "effective_price_monthly": float(eff_m) if isinstance(eff_m, (int, float)) else None,
            "billing_period_months": (snap or {}).get("billing_period_months"),
            "currency": "USD",
        },
        "feature_module_rates": feature_module_rates,
        "feature_module_catalog_snapshot": feature_module_catalog_snapshot,
        "feature_module_rates_frozen_meta": rates_frozen_meta,
        "plan": plan_payload,
        "purchased": purchased_payload,
        "current_usage": current_usage_dict,
        "package_pool_estimate": package_pool_estimate,
        "addon_usage": addon_usage,
    }


# Stripe subscription invoice lines often look like:
# "1 × AI Caller - st (at $242.95 / every 3 months)" - admin Orders only needs the product title.
_STRIPE_LINE_QTY_PREFIX = re.compile(r"^\s*\d+\s*[×x]\s*", re.IGNORECASE)
_STRIPE_LINE_AT_SUFFIX = re.compile(r"\s*\(\s*at\s+\$[^)]+\)\s*$", re.IGNORECASE)


def _simplify_stripe_invoice_line_description(text: str) -> str:
    if not text or not str(text).strip():
        return ""
    t = str(text).strip()
    t = _STRIPE_LINE_AT_SUFFIX.sub("", t).strip()
    t = _STRIPE_LINE_QTY_PREFIX.sub("", t).strip()
    return t


def _invoice_lines_package_label(inv: Dict[str, Any]) -> str:
    lines = inv.get("lines")
    if not isinstance(lines, dict):
        return "-"
    data = lines.get("data") or []
    parts: List[str] = []
    for line in data[:12]:
        if not isinstance(line, dict):
            continue
        d = (line.get("description") or "").strip()
        if not d:
            continue
        simp = _simplify_stripe_invoice_line_description(d)
        if simp:
            parts.append(simp)
    # De-duplicate identical lines (e.g. proration + main line sharing same title after simplify)
    seen = set()
    uniq: List[str] = []
    for p in parts:
        if p not in seen:
            seen.add(p)
            uniq.append(p)
    return " · ".join(uniq) if uniq else "-"


def _invoice_plan_slug_guess(inv: Dict[str, Any], tenant_plan: str) -> str:
    """Use Price metadata when present so package filter matches historical lines."""
    lines = inv.get("lines")
    data = (lines.get("data") or []) if isinstance(lines, dict) else []
    for line in data:
        if not isinstance(line, dict):
            continue
        price = line.get("price")
        if isinstance(price, dict):
            meta = price.get("metadata") or {}
            if isinstance(meta, dict):
                slug = (meta.get("plan_slug") or meta.get("slug") or "").strip()
                if slug:
                    return slug
    return (tenant_plan or "").strip() or "free"


def _invoice_subscription_id(inv: Dict[str, Any]) -> Optional[str]:
    sub = inv.get("subscription")
    if isinstance(sub, dict):
        return sub.get("id")
    if isinstance(sub, str):
        return sub
    return None


@router.get("/subscriptions")
def list_subscriptions(
    admin: AdminUser = Depends(require_permission("billing")),
    db: Session = Depends(get_db),
):
    return _subscription_list_rows(db)


@router.get("/orders")
def list_orders(
    admin: AdminUser = Depends(require_permission("billing")),
    db: Session = Depends(get_db),
):
    """
    Sales **Orders** list: Stripe subscription invoices plus one-time **add-on** purchases.
    """
    from app.services.addon_order_service import list_addon_orders_for_admin

    inv = _stripe_invoice_order_rows_internal(db)
    if inv is not None:
        sub_rows = inv
    else:
        sub_rows = _subscription_list_rows(db)
    for r in sub_rows:
        r.setdefault("order_type", "subscription")

    addon_rows = list_addon_orders_for_admin(db)
    merged = sub_rows + addon_rows
    merged.sort(key=lambda r: (r.get("created_at") or ""), reverse=True)
    return merged


@router.get("/addon-orders/{order_id}")
def get_addon_order_detail(
    order_id: str,
    admin: AdminUser = Depends(require_permission("billing")),
    db: Session = Depends(get_db),
):
    """Detail for a one-time add-on purchase (not subscription usage log)."""
    from uuid import UUID

    from app.services.addon_order_service import build_addon_order_detail

    try:
        oid = UUID(order_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid add-on order id")

    payload = build_addon_order_detail(db, oid)
    if not payload:
        raise HTTPException(status_code=404, detail="Add-on order not found")
    return payload


def _algebraic_split_package_promo_vs_coupon(
    db: Session,
    snap: Optional[Dict[str, Any]],
    list_m: float,
    bpm: int,
    cycle_disc: float,
) -> Optional[tuple[float, float, Optional[str], Optional[str]]]:
    """
    Snapshot has an admin coupon id but no package promotion id/name (common after Stripe-only sync).
    Checkout applies the coupon to the invoice total *after* package promotions; invert that rule to
    recover how much of cycle_disc is package vs coupon so admin Totals / Discounts stay accurate.

    Returns (promotion_discount_cycle, coupon_discount_cycle, inferred_promo_id, inferred_promo_name).
    """
    cid = (snap or {}).get("checkout_coupon_id")
    if not cid or not str(cid).strip():
        return None
    try:
        coupon = db.query(PromoCode).filter(PromoCode.id == UUID(str(cid).strip())).first()
    except Exception:
        return None
    if not coupon or coupon.discount_value is None:
        return None

    months_i = max(1, int(bpm))
    try:
        cycle_list_f = round(float(list_m) * months_i, 2)
        cd = round(float(cycle_disc), 2)
    except (TypeError, ValueError):
        return None
    if cd <= 0.02:
        return None

    cycle_eff_f = round(cycle_list_f - cd, 2)
    if cycle_eff_f < -0.02:
        return None
    cycle_eff_f = max(0.0, cycle_eff_f)

    dv = float(coupon.discount_value)
    dt = (coupon.discount_type or "percent").strip().lower()

    if dt in ("percent", "percentage", "pct"):
        if not (0 < dv < 100):
            return None
        factor = 1.0 - dv / 100.0
        if factor < 1e-6:
            return None
        post_promo_cycle = cycle_eff_f / factor
    else:
        off = dv * float(months_i)
        post_promo_cycle = cycle_eff_f + off

    if post_promo_cycle > cycle_list_f + 0.05:
        return None
    promo_part = max(0.0, round(cycle_list_f - post_promo_cycle, 2))
    coupon_part = max(0.0, round(cd - promo_part, 2))
    if promo_part < 0.02 or coupon_part < 0.02:
        return None

    inf_id: Optional[str] = None
    inf_name: Optional[str] = None
    pid = (snap or {}).get("plan_id")
    if pid:
        try:
            plan_row = db.query(Plan).filter(Plan.id == UUID(str(pid))).first()
        except Exception:
            plan_row = None
        if plan_row:
            post_m = post_promo_cycle / float(months_i)
            try:
                from app.api.billing import _get_plans_dict, _sale_price_for_checkout_interval

                plans_blob = _get_plans_dict(db)
                pdata = plans_blob.get(plan_row.slug) if plans_blob else None
                sale_cap = (
                    float(_sale_price_for_checkout_interval(pdata, months_i))
                    if pdata is not None
                    else float(list_m)
                )
                prx = infer_package_promotion_for_target_monthly(
                    db, plan_row, months_i, float(list_m), sale_cap, post_m
                )
                if prx:
                    inf_id = str(prx.id)
                    inf_name = ((prx.name or "").strip() or None)
            except Exception:
                logger.debug("infer package promotion after algebraic split failed", exc_info=True)

    if not inf_name:
        inf_name = "Package promotion"

    return (promo_part, coupon_part, inf_id, inf_name)


def _subscription_totals_discount_breakdown(
    db: Session,
    snap: Optional[Dict[str, Any]],
    list_m: float,
    bpm: int,
    cycle_disc: float,
) -> Dict[str, Any]:
    """
    Split per-invoice cycle discount into package promotion vs coupon code for the admin Totals UI.
    Falls back to a single "other" bucket when the snapshot has no promo/coupon metadata.
    """
    promo_raw = (snap or {}).get("checkout_package_promotion_name")
    promo_name = (str(promo_raw).strip() if promo_raw is not None else "") or None
    promo_id = (snap or {}).get("checkout_package_promotion_id")
    if not promo_name and promo_id:
        try:
            prow = db.query(PackagePromotion).filter(PackagePromotion.id == UUID(str(promo_id))).first()
            if prow and (prow.name or "").strip():
                promo_name = prow.name.strip()
        except Exception:
            logger.debug("Could not resolve package promotion name from id for totals", exc_info=True)
    coupon_code = (snap or {}).get("checkout_coupon_code")
    promo_entered = (snap or {}).get("checkout_promo_code_entered")
    coupon_id_raw = (snap or {}).get("checkout_coupon_id")
    has_verified_admin_coupon = bool(coupon_id_raw and str(coupon_id_raw).strip())

    # Label for Totals "coupon" row: only when an admin promo_codes row was applied (id on snapshot).
    # Do NOT treat checkout_promo_code_entered alone as a coupon - it may be a typo, plan slug, or
    # package-promo name attempt, and would wrongly attribute 100% of cycle discount to "coupon".
    coupon_label: Optional[str] = None
    if has_verified_admin_coupon:
        if coupon_code and str(coupon_code).strip():
            coupon_label = str(coupon_code).strip()
        elif promo_entered and str(promo_entered).strip():
            coupon_label = str(promo_entered).strip()

    cd = round(float(cycle_disc), 2)
    base = {
        "promotion_name": promo_name,
        "promotion_discount_cycle": None,
        "coupon_label": coupon_label,
        "coupon_discount_cycle": None,
        "other_discount_cycle": None,
    }
    if cd <= 0.0:
        return base

    # Treat as package-promo order when id or name exists (name alone failed when coupon path omitted frozen name).
    has_promo = bool((promo_name or "").strip()) or bool(promo_id and str(promo_id).strip())
    has_coupon = has_verified_admin_coupon

    promo_disc: Optional[float] = None
    coupon_disc: Optional[float] = None
    inferred_promo_id: Optional[str] = None
    inferred_promo_name: Optional[str] = None

    if has_promo and not has_coupon:
        promo_disc = cd
    elif has_coupon and not has_promo:
        alt = _algebraic_split_package_promo_vs_coupon(db, snap, list_m, bpm, cd)
        if alt:
            promo_disc, coupon_disc, inferred_promo_id, inferred_promo_name = alt
        else:
            coupon_disc = cd
    elif has_promo and has_coupon:
        sale_after_promo = float(list_m)
        if promo_id:
            try:
                pr = db.query(PackagePromotion).filter(PackagePromotion.id == UUID(str(promo_id))).first()
                if pr:
                    sale_after_promo = float(
                        compute_effective_prices_for_list_price(pr, float(list_m), str(bpm))
                    )
            except Exception:
                logger.debug("Package promotion id invalid for totals breakdown", exc_info=True)
        promo_part = max(0.0, round((float(list_m) - sale_after_promo) * bpm, 2))
        coupon_part = max(0.0, round(cd - promo_part, 2))
        if promo_part < 1e-6 and cd > 1e-6:
            promo_part = round(cd / 2.0, 2)
            coupon_part = round(cd - promo_part, 2)
        promo_disc = promo_part
        coupon_disc = coupon_part
    else:
        base["other_discount_cycle"] = cd
        return base

    attributed = round((promo_disc or 0.0) + (coupon_disc or 0.0), 2)
    other: Optional[float] = None
    if cd - attributed > 0.02:
        other = round(cd - attributed, 2)

    out = {
        **base,
        "promotion_discount_cycle": round(promo_disc, 2) if promo_disc is not None and promo_disc > 1e-6 else None,
        "coupon_discount_cycle": round(coupon_disc, 2) if coupon_disc is not None and coupon_disc > 1e-6 else None,
        "other_discount_cycle": other,
    }
    if inferred_promo_id or inferred_promo_name:
        out["inferred_package_promotion_id"] = inferred_promo_id
        out["inferred_package_promotion_name"] = inferred_promo_name
    # Totals UI requires a label whenever we attribute $ to package promotion.
    if out.get("promotion_discount_cycle") and not (out.get("promotion_name") or "").strip():
        out["promotion_name"] = ((promo_name or "").strip() or (inferred_promo_name or "").strip() or "Package promotion")
    return out


def _package_promotion_admin_dict(pr: PackagePromotion) -> Dict[str, Any]:
    """Serialize a PackagePromotion for admin Discounts UI (rules, not purchase proof)."""
    return {
        "id": str(pr.id),
        "name": pr.name,
        "discount_mode": pr.discount_mode,
        "discount_percent_monthly": pr.discount_percent_monthly,
        "discount_percent_annually": pr.discount_percent_annually,
        "discount_amount_monthly": pr.discount_amount_monthly,
        "discount_amount_annually": pr.discount_amount_annually,
        "promo_price_monthly": pr.promo_price_monthly,
        "promo_price_annually": pr.promo_price_annually,
        "period_discounts": pr.period_discounts if isinstance(pr.period_discounts, dict) else None,
    }


@router.get("/subscriptions/{tenant_id}")
def subscription_detail(
    tenant_id: str,
    order_id: Optional[str] = Query(None, description="usage_log_orders.id - when set, use frozen snapshot for this historical order"),
    invoice: Optional[str] = Query(None, description="Stripe invoice id in_... - ties the page to that invoice even without a usage_log_orders row"),
    admin: AdminUser = Depends(require_permission("billing")),
    db: Session = Depends(get_db),
):
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(404, "Tenant not found")

    # When viewing a historical order, load its frozen snapshot instead of the tenant's current one.
    historical_snapshot: Optional[Dict[str, Any]] = None
    ulo_for_order: Optional[UsageLogOrder] = None
    inv_param = (invoice or "").strip() if invoice else ""
    expect_cust = (tenant.stripe_customer_id or "").strip() or None

    if inv_param.startswith("in_"):
        ulo_for_order = (
            db.query(UsageLogOrder)
            .filter(
                UsageLogOrder.stripe_invoice_id == inv_param,
                UsageLogOrder.tenant_id == tenant.id,
            )
            .first()
        )
        if ulo_for_order and isinstance(ulo_for_order.frozen_plan_snapshot, dict) and ulo_for_order.frozen_plan_snapshot:
            historical_snapshot = dict(ulo_for_order.frozen_plan_snapshot)
        elif expect_cust:
            from app.services.stripe_tenant_sync import frozen_plan_snapshot_from_stripe_invoice

            historical_snapshot = frozen_plan_snapshot_from_stripe_invoice(
                db, {"id": inv_param}, expect_customer_id=expect_cust
            )
    elif order_id:
        try:
            ulo_for_order = db.query(UsageLogOrder).filter(
                UsageLogOrder.id == UUID(order_id.strip()),
                UsageLogOrder.tenant_id == tenant.id,
            ).first()
            if ulo_for_order and isinstance(ulo_for_order.frozen_plan_snapshot, dict) and ulo_for_order.frozen_plan_snapshot:
                historical_snapshot = ulo_for_order.frozen_plan_snapshot
        except Exception as _ex:
            logger.warning("subscription_detail: failed to load historical snapshot for order %s: %s", order_id, _ex)

    if ulo_for_order and historical_snapshot:
        historical_snapshot = _reconcile_frozen_snapshot_with_stripe_invoice(
            db,
            ulo_for_order,
            historical_snapshot,
            expect_customer_id=expect_cust,
        )

    # If Stripe has paid subscriptions but DB never got checkout.webhook (wrong URL/secret) or apply failed,
    # rebuild plan + snapshot from Stripe so Order info / Totals / Discounts match invoices.
    if historical_snapshot is None and tenant.stripe_customer_id and (
        (tenant.subscription_plan or "free") == "free"
        or tenant.subscription_plan_snapshot is None
        or not tenant.stripe_subscription_id
    ):
        try:
            from app.services.stripe_tenant_sync import sync_tenant_plan_from_stripe

            if sync_tenant_plan_from_stripe(db, tenant):
                db.refresh(tenant)
        except Exception as ex:
            logger.warning("stripe_tenant_sync on subscription_detail: %s", ex)

    pu = plan_purchased_usage_for_tenant(db, tenant, snapshot_override=historical_snapshot)
    plan_payload = pu["plan"]
    purchased_payload = pu["purchased"]
    current_usage_dict = pu["current_usage"]

    snap = historical_snapshot if historical_snapshot else (
        tenant.subscription_plan_snapshot if isinstance(tenant.subscription_plan_snapshot, dict) else None
    )
    plan_id_str = (snap or {}).get("plan_id") or (plan_payload.get("id") or None)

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

    # Prefer purchase-time amount from snapshot (post-promo per billing period), not live catalog price.
    raw_snap_price = (snap or {}).get("price_monthly") if snap else None
    if isinstance(raw_snap_price, (int, float)):
        price = float(raw_snap_price)
    else:
        price = float(plan_payload.get("price_monthly") or 0)
    months_active = len(all_usage) if all_usage else 1
    total_spent = round(price * months_active, 2)

    payment_method = "none"
    if tenant.stripe_subscription_id:
        payment_method = "stripe"
    elif tenant.stripe_customer_id:
        payment_method = "stripe"

    primary_admin = (
        db.query(User)
        .filter(User.tenant_id == tenant.id, User.role == "admin")
        .order_by(User.created_at.asc())
        .first()
    )
    raw_client_name = primary_admin.full_name if primary_admin else tenant.name
    client_first, client_last = split_full_name(raw_client_name)
    client_email = primary_admin.email if primary_admin else None

    stripe_view_inv_dict: Optional[Dict[str, Any]] = None
    view_sub_from_invoice: Optional[str] = None
    if inv_param.startswith("in_") and (settings.STRIPE_SECRET_KEY or "").strip():
        try:
            import stripe as stripe_mod

            stripe_mod.api_key = settings.STRIPE_SECRET_KEY
            inv_live = stripe_mod.Invoice.retrieve(inv_param)
            stripe_view_inv_dict = inv_live.to_dict() if hasattr(inv_live, "to_dict") else dict(inv_live)
            sv = stripe_view_inv_dict.get("subscription")
            if isinstance(sv, dict):
                sv = sv.get("id")
            if isinstance(sv, str) and sv.startswith("sub_"):
                view_sub_from_invoice = sv
        except Exception as _inv_ex:
            logger.debug("subscription_detail: Stripe invoice %s for view scope: %s", inv_param, _inv_ex)

    invoice_history = _fetch_stripe_invoice_history(tenant.stripe_customer_id)
    if inv_param.startswith("in_"):
        invoice_history = [x for x in invoice_history if x.get("id") == inv_param]
        if not invoice_history and stripe_view_inv_dict:
            one = _invoice_history_row_from_stripe_dict(stripe_view_inv_dict)
            if one:
                invoice_history = [one]

    plan_slug_for_logs: Optional[str] = None
    if isinstance(snap, dict):
        ps = snap.get("plan_slug")
        if isinstance(ps, str) and ps.strip():
            plan_slug_for_logs = ps.strip()

    sub_for_stripe_summary = view_sub_from_invoice or tenant.stripe_subscription_id
    stripe_subscription = _fetch_stripe_subscription_summary(sub_for_stripe_summary)

    order_display_for_gateway = (
        (str(invoice_history[0].get("number")).strip() if invoice_history and invoice_history[0].get("number") else None)
        or view_sub_from_invoice
        or tenant.stripe_subscription_id
        or str(tenant.id)
    )

    list_m = float((snap or {}).get("list_price_monthly") or plan_payload.get("price_monthly") or 0)
    eff_m = float((snap or {}).get("price_monthly") or plan_payload.get("price_monthly") or 0)
    bpm = int((snap or {}).get("billing_period_months") or purchased_payload.get("billing_period_months") or 1)
    if bpm < 1:
        bpm = 1
    cycle_list = round(list_m * bpm, 2)
    cycle_eff = round(eff_m * bpm, 2)
    cycle_disc = round(max(0.0, cycle_list - cycle_eff), 2)

    _bd = _subscription_totals_discount_breakdown(db, snap, list_m, bpm, cycle_disc)
    inf_pid = _bd.pop("inferred_package_promotion_id", None)
    inf_pname = _bd.pop("inferred_package_promotion_name", None)
    totals = {
        "list_price_monthly": round(list_m, 4),
        "effective_price_monthly": round(eff_m, 4),
        "billing_period_months": bpm,
        "cycle_list_total": cycle_list,
        "cycle_effective_total": cycle_eff,
        "cycle_discount_total": cycle_disc,
        "currency": "USD",
        **_bd,
    }

    purchase_discounts = {
        "billing_mode_label": f"Every {bpm} month(s) per invoice",
        "checkout_promo_code_entered": (snap or {}).get("checkout_promo_code_entered"),
        "checkout_coupon_code": (snap or {}).get("checkout_coupon_code"),
        "checkout_coupon_id": (snap or {}).get("checkout_coupon_id"),
        "checkout_package_promotion_name": (snap or {}).get("checkout_package_promotion_name"),
        "checkout_package_promotion_id": (snap or {}).get("checkout_package_promotion_id"),
        "snapshot_captured_at": (snap or {}).get("captured_at"),
        # When snapshot has no frozen promo name, show which promotions exist on the package in admin (catalog).
        "catalog_promotion_names_hint": [],
        "snapshot_list_price_monthly": None,
        "snapshot_effective_price_monthly": None,
        "snapshot_billing_period_months": bpm,
        "discount_attribution_note": None,
        "frozen_package_promotion": None,
        "catalog_promotions_detail": [],
    }
    sl = (snap or {}).get("list_price_monthly")
    se = (snap or {}).get("price_monthly")
    if isinstance(sl, (int, float)):
        purchase_discounts["snapshot_list_price_monthly"] = float(sl)
    elif sl is not None:
        try:
            purchase_discounts["snapshot_list_price_monthly"] = float(sl)
        except (TypeError, ValueError):
            pass
    if isinstance(se, (int, float)):
        purchase_discounts["snapshot_effective_price_monthly"] = float(se)
    elif se is not None:
        try:
            purchase_discounts["snapshot_effective_price_monthly"] = float(se)
        except (TypeError, ValueError):
            pass

    snap_plan_nm = (snap or {}).get("plan_name")
    if isinstance(snap_plan_nm, str) and snap_plan_nm.strip():
        purchase_discounts["snapshot_plan_name"] = snap_plan_nm.strip()[:300]

    coup_id_raw = (snap or {}).get("checkout_coupon_id")
    if coup_id_raw and str(coup_id_raw).strip():
        try:
            coup_row = db.query(PromoCode).filter(PromoCode.id == UUID(str(coup_id_raw).strip())).first()
            if coup_row:
                dn = (coup_row.name or "").strip()
                purchase_discounts["checkout_coupon_display_name"] = dn or None
                purchase_discounts["checkout_coupon_discount_type"] = (coup_row.discount_type or "percent").strip().lower()
                dv = coup_row.discount_value
                purchase_discounts["checkout_coupon_discount_value"] = float(dv) if dv is not None else None
        except Exception:
            logger.debug("Enrich checkout coupon for subscription_detail failed", exc_info=True)

    if inf_pid or inf_pname:
        purchase_discounts["package_promotion_inferred"] = {"id": inf_pid, "name": inf_pname}
        if not ((snap or {}).get("checkout_package_promotion_id") or "").strip() and inf_pid:
            purchase_discounts["checkout_package_promotion_id"] = str(inf_pid)
        if not ((snap or {}).get("checkout_package_promotion_name") or "").strip() and inf_pname:
            purchase_discounts["checkout_package_promotion_name"] = str(inf_pname).strip()[:300]
        if not ((snap or {}).get("checkout_package_promotion_id") or "").strip():
            purchase_discounts["discount_attribution_note"] = (
                "Package promotion id/name were inferred from list price, coupon rule, and effective total "
                "(snapshot lacked checkout_package_promotion_id)."
            )

    if not ((snap or {}).get("checkout_package_promotion_name") or "").strip():
        pid = (snap or {}).get("plan_id")
        if pid:
            try:
                prow = db.query(PackagePromotion).filter(
                    PackagePromotion.plan_id == UUID(str(pid)),
                    PackagePromotion.is_active == True,
                ).all()
                now = utc_now_naive()
                names = [p.name for p in prow if is_promotion_usable(p, now) and (p.name or "").strip()]
                purchase_discounts["catalog_promotion_names_hint"] = names[:12]
            except Exception:
                pass

    has_frozen_name = bool((purchase_discounts.get("checkout_package_promotion_name") or "").strip())
    verified_coupon = bool((purchase_discounts.get("checkout_coupon_id") or "").strip())
    if verified_coupon and not has_frozen_name:
        purchase_discounts["discount_attribution_note"] = (
            "Checkout matched the admin coupon (right column). No package promotion name was frozen on the snapshot "
            "because coupon codes are applied first; catalog promos below are for reference only."
        )
    elif (
        not verified_coupon
        and (purchase_discounts.get("checkout_promo_code_entered") or "").strip()
    ):
        purchase_discounts["discount_attribution_note"] = (
            "Something was typed in the checkout promo/coupon field, but it did not resolve to an admin coupon "
            "(no coupon id on the snapshot). Any discount vs list is from package billing prices or a package promotion "
            "not recorded with name/id here - check Totals and catalog promos below."
        )

    fpp_id = (snap or {}).get("checkout_package_promotion_id") or inf_pid
    if fpp_id:
        try:
            fp = db.query(PackagePromotion).filter(PackagePromotion.id == UUID(str(fpp_id))).first()
            if fp:
                purchase_discounts["frozen_package_promotion"] = _package_promotion_admin_dict(fp)
                if not (purchase_discounts.get("checkout_package_promotion_name") or "").strip() and (fp.name or "").strip():
                    purchase_discounts["checkout_package_promotion_name"] = (fp.name or "").strip()[:300]
        except Exception:
            pass

    hint_names = purchase_discounts.get("catalog_promotion_names_hint") or []
    pid_snap = (snap or {}).get("plan_id")
    if pid_snap and hint_names:
        try:
            puid = UUID(str(pid_snap))
            for nm in hint_names:
                if not (nm or "").strip():
                    continue
                fp = (
                    db.query(PackagePromotion)
                    .filter(PackagePromotion.plan_id == puid)
                    .filter(func.lower(PackagePromotion.name) == (nm or "").strip().lower())
                    .first()
                )
                if fp:
                    row = _package_promotion_admin_dict(fp)
                    row["is_catalog_reference"] = True
                    purchase_discounts["catalog_promotions_detail"].append(row)
        except Exception:
            logger.debug("catalog_promotions_detail enrich failed", exc_info=True)

    tid_str = str(tenant.id)
    audit_rows = (
        db.query(AuditLog)
        .filter(AuditLog.target_type == "tenant", AuditLog.target_id == tid_str)
        .order_by(AuditLog.created_at.desc())
        .limit(40)
        .all()
    )
    audit_log = [{
        "id": str(r.id),
        "admin_email": r.admin_email,
        "action": r.action,
        "target_type": r.target_type,
        "target_id": r.target_id,
        "details": r.details,
        "created_at": r.created_at.isoformat() if r.created_at else None,
    } for r in audit_rows]

    def _err_row(title: str, msg: Optional[str], cat: str, created):
        return {
            "category": cat,
            "title": title,
            "message": (msg or "")[:800],
            "created_at": created.isoformat() if created else None,
        }

    failed_calls = (
        db.query(Call)
        .filter(Call.tenant_id == tenant.id, Call.status == "failed")
        .order_by(Call.created_at.desc())
        .limit(25)
        .all()
    )
    err_calls = [_err_row("Call failed", getattr(c, "summary", None) or c.status, "call", c.created_at) for c in failed_calls]

    failed_docs = (
        db.query(Document)
        .filter(Document.tenant_id == tenant.id, Document.status == "failed")
        .order_by(Document.created_at.desc())
        .limit(15)
        .all()
    )
    err_docs = [_err_row("Document failed", d.error_message or d.original_filename, "document", d.created_at) for d in failed_docs]

    failed_int = (
        db.query(IntegrationActivity)
        .filter(IntegrationActivity.tenant_id == tenant.id, IntegrationActivity.status == "failed")
        .order_by(IntegrationActivity.created_at.desc())
        .limit(15)
        .all()
    )
    err_int = [_err_row(f"{i.integration} sync", i.details or i.action, "integration", i.created_at) for i in failed_int]

    pay_rows = _fetch_activity_logs_for_subscription(
        db,
        tenant,
        stripe_invoice_id=inv_param if inv_param.startswith("in_") else None,
        subscription_id_for_view=view_sub_from_invoice,
        plan_slug_for_view=plan_slug_for_logs,
    )
    payment_activity_logs = [
        {
            "id": str(r.id),
            "log_kind": r.log_kind,
            "stripe_event_id": r.stripe_event_id,
            "stripe_event_type": r.stripe_event_type,
            "summary": r.summary,
            "audience_title": getattr(r, "audience_title", None),
            "audience_description": getattr(r, "audience_description", None),
            "request_body": r.request_body,
            "response_body": r.response_body,
            "http_path": r.http_path,
            "http_status": r.http_status,
            "error_message": r.error_message,
            "created_at": r.created_at.isoformat() + "Z" if r.created_at else None,
        }
        for r in pay_rows
    ]

    supplement = _stripe_cancel_supplement_rows(
        tenant,
        payment_activity_logs,
        current_sub_id=sub_for_stripe_summary or None,
    )
    if supplement:
        payment_activity_logs = sorted(
            payment_activity_logs + supplement,
            key=lambda r: (r.get("created_at") or ""),
            reverse=True,
        )

    order_logs = {
        "stripe_payment_events": invoice_history,
        "payment_activity_logs": payment_activity_logs,
        "gateway_order_logs": [
            _stripe_gateway_log_row(
                tenant,
                r,
                order_id_display=order_display_for_gateway,
            )
            for r in pay_rows
        ],
        "gateway_table_legend": _GATEWAY_TABLE_LEGEND,
        "audit_log": audit_log,
        "errors": {
            "calls": err_calls,
            "documents": err_docs,
            "integrations": err_int,
        },
    }

    # Fire-and-forget: sync any missed Stripe refund rows without blocking the response.
    try:
        from concurrent.futures import ThreadPoolExecutor

        class _TenantProxy:
            def __init__(self, tid, cid, stripe_subscription_id=None):
                self.id = tid
                self.stripe_customer_id = cid
                self.stripe_subscription_id = stripe_subscription_id

        _proxy = _TenantProxy(
            tenant.id,
            tenant.stripe_customer_id,
            tenant.stripe_subscription_id,
        )

        ThreadPoolExecutor(max_workers=1).submit(
            ensure_refund_order_status_rows_for_tenant, None, _proxy
        )
    except Exception as ex:
        logger.warning("refund order status backfill (bg): %s", ex)

    hist_sub_for_allowlist = (
        view_sub_from_invoice
        if inv_param.startswith("in_") and view_sub_from_invoice
        else tenant.stripe_subscription_id
    )
    hist_charge_allowlist: Optional[Set[str]] = None
    if (
        (tenant.stripe_customer_id or "").startswith("cus_")
        and (hist_sub_for_allowlist or "").startswith("sub_")
        and (settings.STRIPE_SECRET_KEY or "").strip()
    ):
        try:
            import stripe as stripe_mod

            stripe_mod.api_key = settings.STRIPE_SECRET_KEY
            hist_charge_allowlist = charge_allowlist_for_subscription_invoices(
                stripe_mod,
                tenant.stripe_customer_id,
                hist_sub_for_allowlist,
            )
        except Exception as ex:
            logger.warning("order status history charge allowlist: %s", ex)

    hist_rows = (
        db.query(TenantOrderStatusHistory)
        .filter(TenantOrderStatusHistory.tenant_id == tenant.id)
        .order_by(TenantOrderStatusHistory.created_at.desc())
        .limit(200)
        .all()
    )
    order_status_history = [
        {
            "id": str(r.id),
            "date_added": r.created_at.isoformat() + "Z" if r.created_at else None,
            "payment_status": r.payment_status,
            "comment": (r.comment or "")[:8000],
            "admin_email": r.admin_email,
        }
        for r in hist_rows
        if order_status_history_row_visible_for_subscription(
            admin_email=r.admin_email,
            comment=r.comment,
            charge_allowlist=hist_charge_allowlist,
        )
    ]

    order_display_id = order_display_for_gateway
    order_transactions = subscription_order_transactions_for_tenant(
        tenant,
        order_display_id=order_display_id,
        only_stripe_invoice_id=inv_param if inv_param.startswith("in_") else None,
    )

    return {
        "tenant": {
            "id": str(tenant.id),
            "name": tenant.name,
            "domain": tenant.domain,
            "is_active": tenant.is_active,
            "created_at": tenant.created_at.isoformat() if tenant.created_at else None,
        },
        "client": {
            "first_name": client_first,
            "last_name": client_last,
            "email": client_email,
            "contact_phone": tenant.contact_phone,
            "billing_address_line1": tenant.billing_address_line1,
            "billing_address_city": tenant.billing_address_city,
            "billing_address_state": tenant.billing_address_state,
            "billing_address_postal_code": tenant.billing_address_postal_code,
            "billing_address_country": tenant.billing_address_country,
        },
        "order": {
            "order_id": order_display_for_gateway,
            "plan_id": plan_id_str,
            "package_name": (snap or {}).get("plan_name") or plan_payload.get("name") or tenant.subscription_plan,
        },
        "purchased": purchased_payload,
        "plan": plan_payload,
        "payment": {
            "method": payment_method,
            "stripe_customer_id": tenant.stripe_customer_id,
            "stripe_subscription_id": sub_for_stripe_summary or tenant.stripe_subscription_id,
            "total_spent_estimate": total_spent,
            "months_subscribed": months_active,
            "stripe_details": _fetch_stripe_payment_details(
                tenant.stripe_customer_id,
                tenant.stripe_subscription_id,
            ),
            "invoice_history": invoice_history,
        },
        "stripe_subscription": stripe_subscription,
        "current_usage": current_usage_dict,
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
        "totals": totals,
        "purchase_discounts": purchase_discounts,
        "order_logs": order_logs,
        "order_status_history": order_status_history,
        "order_transactions": order_transactions,
    }


class AddOrderStatusHistoryBody(BaseModel):
    payment_status: str
    comment: str = ""


@router.post("/subscriptions/{tenant_id}/order-status-history")
def add_subscription_order_status_history(
    tenant_id: str,
    body: AddOrderStatusHistoryBody,
    request: Request,
    admin: AdminUser = Depends(require_permission("billing")),
    db: Session = Depends(get_db),
):
    try:
        tid = UUID(tenant_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid tenant id")
    ps = (body.payment_status or "").strip()
    if ps not in _ORDER_PAYMENT_STATUS_LABELS:
        raise HTTPException(status_code=400, detail="Invalid payment_status")
    comment = (body.comment or "").strip()
    if len(comment) > 8000:
        raise HTTPException(status_code=400, detail="Comment too long (max 8000 characters)")

    tenant = db.query(Tenant).filter(Tenant.id == tid).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    row = TenantOrderStatusHistory(
        tenant_id=tenant.id,
        payment_status=ps,
        comment=comment or None,
        admin_user_id=admin.id,
        admin_email=(admin.email or "")[:255] or None,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    log_admin_action(
        db,
        admin.id,
        admin.email,
        "billing.order_status_history_add",
        "tenant",
        str(tenant.id),
        {"payment_status": ps, "order_status_history_id": str(row.id)},
        request.client.host if request.client else None,
    )
    return {
        "id": str(row.id),
        "date_added": row.created_at.isoformat() + "Z" if row.created_at else None,
        "payment_status": row.payment_status,
        "comment": row.comment or "",
        "admin_email": row.admin_email,
    }


@router.get("/revenue")
def revenue_overview(
    admin: AdminUser = Depends(require_permission("billing")),
    db: Session = Depends(get_db),
):
    from app.services.admin_revenue_service import build_revenue_overview

    return build_revenue_overview(db)


@router.get("/revenue/packages/{plan_slug}/tenants")
def revenue_package_tenants(
    plan_slug: str,
    admin: AdminUser = Depends(require_permission("billing")),
    db: Session = Depends(get_db),
):
    from app.services.admin_revenue_service import list_package_tenants

    return list_package_tenants(db, plan_slug)


@router.get("/revenue/customers")
def revenue_customers(
    limit: Optional[int] = Query(None, ge=1, le=500),
    admin: AdminUser = Depends(require_permission("billing")),
    db: Session = Depends(get_db),
):
    from app.services.admin_revenue_service import list_revenue_customers

    return list_revenue_customers(db, limit=limit)


@router.get("/revenue/customers/{tenant_id}")
def revenue_customer_detail(
    tenant_id: str,
    admin: AdminUser = Depends(require_permission("billing")),
    db: Session = Depends(get_db),
):
    from app.services.admin_revenue_service import get_revenue_customer_detail

    try:
        tid = UUID(tenant_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid tenant id")

    payload = get_revenue_customer_detail(db, tid)
    if not payload:
        raise HTTPException(status_code=404, detail="Tenant not found")
    return payload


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
