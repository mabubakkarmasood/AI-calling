"""Record Stripe webhook payloads and billing API traffic per tenant for admin order logs."""
from __future__ import annotations

import json
import logging
from typing import Any, Dict, Optional
from uuid import UUID

from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models.tenant import Tenant
from app.models.tenant_payment_activity_log import TenantPaymentActivityLog

logger = logging.getLogger(__name__)

_MAX_JSON_CHARS = 120_000


def _json_safe(obj: Any, depth: int = 0) -> Any:
    if depth > 24:
        return "<max depth>"
    if obj is None:
        return None
    if isinstance(obj, bool):
        return obj
    if isinstance(obj, (int, float)):
        return obj
    if isinstance(obj, str):
        return obj if len(obj) < 50000 else obj[:50000] + "…"
    if isinstance(obj, dict):
        return {str(k)[:200]: _json_safe(v, depth + 1) for k, v in list(obj.items())[:500]}
    if isinstance(obj, (list, tuple)):
        return [_json_safe(x, depth + 1) for x in list(obj)[:500]]
    if hasattr(obj, "to_dict") and callable(getattr(obj, "to_dict")):
        try:
            return _json_safe(obj.to_dict(), depth + 1)
        except Exception:
            pass
    return str(obj)[:4000]


def _truncate_json(data: Any) -> Any:
    raw = json.dumps(data, default=str)
    if len(raw) <= _MAX_JSON_CHARS:
        return data
    return {"_truncated": True, "preview": raw[: _MAX_JSON_CHARS - 200] + "…"}


def build_stripe_event_audience(event: Dict[str, Any]) -> tuple[str, str]:
    """Plain-language title + description for admin order Log/history."""
    et = str(event.get("type") or "unknown")
    obj = (event.get("data") or {}).get("object") or {}
    meta = obj.get("metadata") or {}
    if not isinstance(meta, dict):
        meta = {}
    plan = (meta.get("plan") or "").strip() or "their selected package"
    bpm = meta.get("billing_period_months")

    if et == "checkout.session.completed":
        title = "Customer finished paying on Stripe"
        parts_plain = [
            f"They completed checkout for {plan}.",
        ]
        if bpm:
            parts_plain.append(f"Billing length: {bpm} month(s) per invoice.")
        if meta.get("promotion_id"):
            parts_plain.append("A package promotion was attached to this purchase (see Discounts on the order).")
        if meta.get("coupon_id"):
            parts_plain.append("An admin coupon was applied (see Discounts on the order).")
        sub = obj.get("subscription")
        if sub:
            parts_plain.append(f"Stripe subscription reference: {sub}.")
        return title, " ".join(parts_plain)

    if et == "invoice.payment_succeeded":
        title = "Stripe collected a subscription payment"
        amt = obj.get("amount_paid")
        cur = (obj.get("currency") or "usd").upper()
        try:
            if amt is not None:
                dollars = float(amt) / 100.0
                desc = f"An invoice was paid successfully for {cur} ${dollars:.2f} (renewal or first charge)."
            else:
                desc = "An invoice was paid successfully."
        except Exception:
            desc = "An invoice was paid successfully."
        return title, desc

    if et == "invoice.payment_failed":
        title = "A subscription payment did not go through"
        return title, "Stripe could not charge the card for an invoice. Stripe may retry; check the customer's card in Stripe."

    if et == "customer.subscription.updated":
        st = (obj.get("status") or "").strip() or "unknown"
        if st == "canceled":
            return (
                "Customer cancelled their subscription",
                "Stripe shows this subscription as canceled. Billing has stopped; your app may move them to the free plan.",
            )
        if st == "active" and obj.get("cancel_at_period_end") is True:
            return (
                "Customer scheduled cancellation (end of period)",
                "They turned off renewal: they keep access until the current billing period ends, then Stripe ends the subscription.",
            )
        title = "The subscription was updated in Stripe"
        return title, f"Stripe reports the subscription status is now “{st}”. Plan metadata may have changed."

    if et == "customer.subscription.deleted":
        return (
            "Customer cancelled their subscription (ended in Stripe)",
            "Stripe removed this subscription (immediate end or period ended). They may be on the free plan in your app and add-ons may follow your release rules.",
        )

    if et == "checkout.session.expired":
        title = "Checkout session expired"
        return title, "The customer opened Stripe Checkout but did not pay before the session timed out."

    if et == "payment_intent.succeeded":
        title = "Card payment succeeded"
        return title, "Stripe confirmed the card payment for this payment intent."

    if et == "payment_intent.payment_failed":
        title = "Card payment failed"
        return title, "The card was declined or the payment could not be completed."

    title = f"Stripe event: {et}"
    return title, "Technical notification from Stripe. Expand “Technical details” below if support needs the raw data."


def narrate_checkout_journey_step(step: str, payload: Dict[str, Any]) -> tuple[str, str]:
    plan = (payload.get("plan_slug") or payload.get("plan") or "").strip() or "a package"
    bp = payload.get("billing_period_months")
    promo = (payload.get("promo_code_preview") or "").strip()
    ppid = (payload.get("package_promotion_id") or "").strip()
    note = (payload.get("note") or "").strip()

    if step == "checkout_opened":
        desc = f"They started reviewing {plan}."
        if bp:
            desc += f" Billing length selected: {bp} month(s) per invoice."
        desc += " They have not paid yet."
        return "Customer opened the checkout page", desc
    if step == "billing_period_changed":
        if bp:
            return "Customer changed billing length", f"They selected {bp} month(s) per invoice for {plan}."
        return "Customer changed billing length", f"They updated billing options for {plan}."
    if step == "promo_applied":
        body = f"They applied a discount code for {plan}."
        if bp:
            body += f" Context: {bp} month(s) per invoice."
        if promo:
            body += f' Code entered: “{promo[:40]}{"…" if len(promo) > 40 else ""}”.'
        if ppid:
            body += " A package promotion id was included."
        return "Customer applied a promo or coupon", body
    if step == "going_to_stripe":
        body = f"They left your site to enter card details on Stripe’s secure page for {plan}."
        if bp:
            body += f" Billing: {bp} month(s) per invoice."
        return "Customer continued to Stripe to pay", body
    if step == "subscribe_started":
        body = f"They submitted card details for {plan} using the embedded form (no Stripe Checkout redirect)."
        if bp:
            body += f" {bp} month(s) per invoice."
        return "Customer paid with card on your site", body
    if step == "checkout_abandoned_hint":
        return (
            "Customer may have left checkout",
            (note or "The tab was closed or they navigated away before paying.") + f" Context: {plan}.",
        )
    return (f"Checkout activity: {step}", note or "Step recorded for this order timeline.")


def classify_stripe_log_kind(event_type: str) -> str:
    et = (event_type or "").strip()
    if et in (
        "checkout.session.completed",
        "invoice.payment_succeeded",
        "payment_intent.succeeded",
        "charge.succeeded",
        "checkout.session.async_payment_succeeded",
    ):
        return "payment_success"
    if et in (
        "invoice.payment_failed",
        "invoice.payment_action_required",
        "payment_intent.payment_failed",
        "charge.failed",
        "checkout.session.async_payment_failed",
        "customer.subscription.payment_failed",
    ):
        return "payment_declined"
    if et in (
        "customer.subscription.deleted",
        "checkout.session.expired",
    ):
        return "payment_leave"
    if et.startswith("customer.subscription.") or et.startswith("invoice.") or et.startswith("payment_intent.") or et.startswith("charge."):
        return "payment_gateway"
    return "payment_gateway"


def _stripe_customer_id_from_object(obj: Dict[str, Any]) -> Optional[str]:
    """Stripe may send customer as cus_xxx string or as an expanded {id: cus_xxx} object."""
    c = obj.get("customer")
    if isinstance(c, str) and c.startswith("cus_"):
        return c
    if isinstance(c, dict):
        cid = c.get("id")
        if isinstance(cid, str) and cid.startswith("cus_"):
            return cid
    return None


def resolve_tenant_id_from_stripe_event(db: Session, event: Dict[str, Any]) -> Optional[UUID]:
    obj = (event.get("data") or {}).get("object") or {}
    meta = obj.get("metadata") or {}
    tid = meta.get("tenant_id")
    if tid:
        try:
            return UUID(str(tid))
        except Exception:
            pass

    sub_id = obj.get("subscription")
    if isinstance(sub_id, str) and sub_id.startswith("sub_"):
        t = db.query(Tenant).filter(Tenant.stripe_subscription_id == sub_id).first()
        if t:
            return t.id

    if obj.get("object") == "subscription" and obj.get("id"):
        t = db.query(Tenant).filter(Tenant.stripe_subscription_id == obj["id"]).first()
        if t:
            return t.id

    # After customer.subscription.deleted handling, stripe_subscription_id may be cleared;
    # resolve by Stripe customer so cancellation still appears in order Log/history.
    cust = _stripe_customer_id_from_object(obj)
    if cust:
        t = db.query(Tenant).filter(Tenant.stripe_customer_id == cust).first()
        if t:
            return t.id

    inv_sub = obj.get("subscription")
    if isinstance(inv_sub, str) and inv_sub.startswith("sub_"):
        t = db.query(Tenant).filter(Tenant.stripe_subscription_id == inv_sub).first()
        if t:
            return t.id

    return None


def record_stripe_webhook_event(
    event: Dict[str, Any],
    *,
    handler_result: Optional[Dict[str, Any]] = None,
    tenant_id_hint: Optional[UUID] = None,
) -> None:
    """Persist full Stripe webhook (truncated) + handler outcome. Uses its own DB session.

    tenant_id_hint: when the webhook handler already resolved the tenant (e.g. subscription.deleted
    after clearing stripe_subscription_id), pass it so the activity row still attaches to the order.
    """
    db = SessionLocal()
    try:
        et = str(event.get("type") or "")
        eid = event.get("id")
        kind = classify_stripe_log_kind(et)
        tenant_id = resolve_tenant_id_from_stripe_event(db, event)
        if not tenant_id and tenant_id_hint:
            tenant_id = tenant_id_hint
        if not tenant_id:
            # Still store unattributed gateway events (admin cannot filter by tenant — skip or use null tenant)
            # We skip rows without tenant to avoid orphan noise; alternatively store tenant_id nullable.
            logger.debug("Stripe event %s not mapped to tenant; skipping DB log", et)
            return

        req = _truncate_json(_json_safe(event))
        resp = _truncate_json(_json_safe(handler_result or {"note": "webhook processed"}))

        summary = f"{et}"
        if eid:
            summary = f"{et} ({eid})"
        aud_title, aud_desc = build_stripe_event_audience(event)

        row = TenantPaymentActivityLog(
            tenant_id=tenant_id,
            log_kind=kind,
            stripe_event_id=str(eid)[:255] if eid else None,
            stripe_event_type=et[:120] if et else None,
            summary=summary[:2000],
            request_body=req if isinstance(req, dict) else {"raw": req},
            response_body=resp if isinstance(resp, dict) else {"raw": resp},
            http_path="/billing/webhook",
            http_status=200,
            error_message=None,
            audience_title=aud_title[:220] if aud_title else None,
            audience_description=aud_desc[:8000] if aud_desc else None,
        )
        db.add(row)
        db.commit()
    except Exception as exc:
        logger.warning("record_stripe_webhook_event failed: %s", exc, exc_info=True)
        db.rollback()
    finally:
        db.close()


def record_billing_api_activity(
    tenant_id: UUID,
    *,
    http_path: str,
    log_kind: str = "billing_api",
    request_body: Optional[Dict[str, Any]] = None,
    response_body: Optional[Dict[str, Any]] = None,
    http_status: Optional[int] = None,
    error_message: Optional[str] = None,
    summary: Optional[str] = None,
    audience_title: Optional[str] = None,
    audience_description: Optional[str] = None,
) -> None:
    """Log internal billing API POST/response (sanitized). Uses its own DB session."""
    db = SessionLocal()
    try:
        req = _truncate_json(_json_safe(request_body or {}))
        resp = _truncate_json(_json_safe(response_body or {}))
        row = TenantPaymentActivityLog(
            tenant_id=tenant_id,
            log_kind=log_kind,
            stripe_event_id=None,
            stripe_event_type=None,
            summary=(summary or http_path)[:2000],
            request_body=req if isinstance(req, dict) else {"raw": str(req)[:_MAX_JSON_CHARS]},
            response_body=resp if isinstance(resp, dict) else {"raw": str(resp)[:_MAX_JSON_CHARS]},
            http_path=http_path[:500] if http_path else None,
            http_status=http_status,
            error_message=(error_message[:8000] if error_message else None),
            audience_title=(audience_title[:220] if audience_title else None),
            audience_description=(audience_description[:8000] if audience_description else None),
        )
        db.add(row)
        db.commit()
    except Exception as exc:
        logger.warning("record_billing_api_activity failed: %s", exc, exc_info=True)
        db.rollback()
    finally:
        db.close()


def list_logs_for_tenant(db: Session, tenant_id: UUID, limit: int = 200):
    return (
        db.query(TenantPaymentActivityLog)
        .filter(TenantPaymentActivityLog.tenant_id == tenant_id)
        .order_by(TenantPaymentActivityLog.created_at.desc())
        .limit(limit)
        .all()
    )
