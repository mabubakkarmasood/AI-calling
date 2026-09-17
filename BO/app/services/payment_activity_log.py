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
        return obj if len(obj) < 50000 else obj[:50000] + "..."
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
    return {"_truncated": True, "preview": raw[: _MAX_JSON_CHARS - 200] + "..."}


def _stripe_amount_dollars(obj: Dict[str, Any], *keys: str) -> Optional[float]:
    """Return the first non-null amount field as USD dollars (Stripe stores cents)."""
    for k in keys:
        v = obj.get(k)
        if isinstance(v, (int, float)):
            try:
                return float(v) / 100.0
            except (TypeError, ValueError):
                continue
    return None


def _stripe_currency(obj: Dict[str, Any]) -> str:
    cur = (obj.get("currency") or "usd")
    return str(cur).upper()


def _stripe_card_label(obj: Dict[str, Any]) -> Optional[str]:
    """Try to read brand/last4 from a Charge or PaymentIntent payload."""
    pmd = obj.get("payment_method_details") or {}
    if isinstance(pmd, dict):
        card = pmd.get("card") if isinstance(pmd.get("card"), dict) else None
        if card:
            brand = (card.get("brand") or "").strip().title()
            last4 = (card.get("last4") or "").strip()
            if brand and last4:
                return f"{brand} •••• {last4}"
            if last4:
                return f"Card •••• {last4}"
    charges = ((obj.get("charges") or {}).get("data") or [])
    if charges and isinstance(charges[0], dict):
        return _stripe_card_label(charges[0])
    return None


def _stripe_period_label(line: Dict[str, Any]) -> Optional[str]:
    """`YYYY-MM-DD -> YYYY-MM-DD` from a Stripe invoice line item period."""
    if not isinstance(line, dict):
        return None
    p = line.get("period") if isinstance(line.get("period"), dict) else None
    if not p:
        return None
    try:
        s_ts = int(p.get("start") or 0)
        e_ts = int(p.get("end") or 0)
    except (TypeError, ValueError):
        return None
    if s_ts <= 0 or e_ts <= 0:
        return None
    from datetime import datetime, timezone

    try:
        s = datetime.fromtimestamp(s_ts, tz=timezone.utc).strftime("%b %d, %Y")
        e = datetime.fromtimestamp(e_ts, tz=timezone.utc).strftime("%b %d, %Y")
        return f"{s} - {e}"
    except Exception:
        return None


def _stripe_invoice_billing_reason(obj: Dict[str, Any]) -> Optional[str]:
    """Return human label for invoice.billing_reason."""
    br = (obj.get("billing_reason") or "").strip().lower()
    mapping = {
        "subscription_create": "first payment for this subscription",
        "subscription_cycle": "automatic renewal of this subscription",
        "subscription_update": "subscription change (upgrade / downgrade)",
        "subscription_threshold": "usage-threshold invoice",
        "manual": "manual invoice from Stripe Dashboard",
        "upcoming": "upcoming renewal preview",
        "subscription": "subscription invoice",
    }
    return mapping.get(br) if br in mapping else (br or None)


def _stripe_decline_reason(obj: Dict[str, Any]) -> Optional[str]:
    """Best human-readable decline message from Charge / PaymentIntent webhooks."""
    out = (obj.get("failure_message") or "").strip()
    if out:
        return out
    outcome = obj.get("outcome") if isinstance(obj.get("outcome"), dict) else None
    if outcome:
        sm = (outcome.get("seller_message") or "").strip()
        if sm:
            return sm
    lpe = obj.get("last_payment_error") if isinstance(obj.get("last_payment_error"), dict) else None
    if lpe:
        msg = (lpe.get("message") or "").strip()
        if msg:
            return msg
        code = (lpe.get("decline_code") or lpe.get("code") or "").strip()
        if code:
            return f"Stripe decline code: {code}"
    return None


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
        title = "Customer finished paying on Stripe - money collected"
        bits = [f"They completed checkout for {plan}."]
        if bpm:
            bits.append(f"Billing length: {bpm} month(s) per invoice.")
        amt_total = _stripe_amount_dollars(obj, "amount_total", "amount_subtotal")
        cur = _stripe_currency(obj)
        ps = (obj.get("payment_status") or "").strip().lower()
        if amt_total is not None:
            if ps in ("paid", "no_payment_required"):
                bits.append(f"Money received by Stripe: {cur} ${amt_total:.2f} (will settle to your Stripe balance).")
            elif ps == "unpaid":
                bits.append(f"Stripe accepted the checkout but no payment of {cur} ${amt_total:.2f} has cleared yet.")
            else:
                bits.append(f"Total on this checkout: {cur} ${amt_total:.2f} (status: {ps or 'unknown'}).")
        if meta.get("promotion_id"):
            bits.append("A package promotion was attached to this purchase (see Discounts on the order).")
        if meta.get("coupon_id"):
            bits.append("An admin coupon was applied (see Discounts on the order).")
        sub = obj.get("subscription")
        if sub:
            bits.append(f"Stripe subscription reference: {sub}.")
        return title, " ".join(bits)

    if et == "invoice.payment_succeeded":
        title = "Money received - invoice paid"
        amt_paid = _stripe_amount_dollars(obj, "amount_paid")
        amt_due = _stripe_amount_dollars(obj, "amount_due", "total")
        cur = _stripe_currency(obj)
        reason = _stripe_invoice_billing_reason(obj)
        inv_no = (obj.get("number") or "").strip()
        hosted = (obj.get("hosted_invoice_url") or "").strip()
        receipt = (obj.get("receipt_url") or "").strip()
        lines = ((obj.get("lines") or {}).get("data") or [])
        period = _stripe_period_label(lines[0]) if lines else None
        bits = []
        if amt_paid is not None:
            bits.append(f"Money received: {cur} ${amt_paid:.2f}.")
        elif amt_due is not None:
            bits.append(f"Invoice paid for {cur} ${amt_due:.2f}.")
        else:
            bits.append("An invoice was paid successfully.")
        if reason:
            bits.append(f"This was the {reason}.")
        if period:
            bits.append(f"Service period: {period}.")
        if inv_no:
            bits.append(f"Invoice number: {inv_no}.")
        if hosted:
            bits.append(f"Hosted invoice: {hosted}")
        if receipt and receipt != hosted:
            bits.append(f"Customer receipt: {receipt}")
        bits.append("Funds will appear in your Stripe balance and pay out on your next schedule (Stripe -> Payouts).")
        return title, " ".join(bits)

    if et == "invoice.payment_failed":
        title = "A subscription payment did not go through"
        amt = _stripe_amount_dollars(obj, "amount_due", "amount_remaining")
        cur = _stripe_currency(obj)
        reason = _stripe_decline_reason(obj)
        bits = ["Stripe could not charge the card for an invoice."]
        if amt is not None:
            bits.append(f"Invoice amount: {cur} ${amt:.2f}.")
        if reason:
            bits.append(f"Stripe reason: {reason}")
        bits.append("Stripe may retry automatically over the next few days; ask the customer to update their card on the billing portal.")
        return title, " ".join(bits)

    if et == "invoice.payment_action_required":
        title = "Card needs extra verification (3DS / SCA)"
        return title, (
            "Stripe is asking the customer to confirm this payment with their bank (3D Secure / SCA). "
            "Until they approve it the invoice stays unpaid."
        )

    if et == "charge.failed":
        title = "Card was declined"
        cur = _stripe_currency(obj)
        amt = _stripe_amount_dollars(obj, "amount")
        card = _stripe_card_label(obj)
        reason = _stripe_decline_reason(obj)
        bits = []
        if amt is not None:
            bits.append(f"Stripe attempted a {cur} ${amt:.2f} charge")
        else:
            bits.append("Stripe attempted a charge")
        if card:
            bits.append(f"on {card}")
        bits.append("but the issuing bank declined it.")
        if reason:
            bits.append(f"Stripe reason: {reason}")
        bits.append("No money moved. Ask the customer to retry with a different card or update billing details.")
        return title, " ".join(bits)

    if et == "charge.succeeded":
        title = "Money received - card charged"
        amt = _stripe_amount_dollars(obj, "amount_captured", "amount")
        cur = _stripe_currency(obj)
        card = _stripe_card_label(obj)
        receipt = (obj.get("receipt_url") or "").strip()
        bits = []
        if amt is not None:
            bits.append(f"Stripe captured {cur} ${amt:.2f}")
        else:
            bits.append("Stripe successfully captured a card charge")
        if card:
            bits.append(f"on {card}.")
        else:
            bits.append("for this customer.")
        if receipt:
            bits.append(f"Receipt: {receipt}")
        bits.append("These funds are now in your Stripe balance.")
        return title, " ".join(bits)

    if et == "charge.refunded":
        title = "Refund issued in Stripe"
        amt = _stripe_amount_dollars(obj, "amount_refunded")
        cur = _stripe_currency(obj)
        if amt is not None:
            return title, f"Stripe refunded {cur} ${amt:.2f} for this customer’s charge."
        return title, "Stripe refunded an earlier charge for this customer."

    if et == "charge.dispute.created":
        title = "Customer disputed a charge"
        amt = _stripe_amount_dollars(obj, "amount")
        cur = _stripe_currency(obj)
        bits = ["Stripe received a chargeback / dispute on this account."]
        if amt is not None:
            bits.append(f"Disputed amount: {cur} ${amt:.2f}.")
        bits.append("Respond from Stripe Dashboard before the deadline or the funds will be reversed.")
        return title, " ".join(bits)

    if et == "checkout.session.async_payment_failed":
        title = "Bank payment for this checkout did not clear"
        return title, (
            "Stripe started this checkout with a delayed payment (e.g. bank debit). "
            "The bank later rejected it, so the subscription was not activated."
        )

    if et == "checkout.session.async_payment_succeeded":
        title = "Bank payment for this checkout cleared"
        return title, "A delayed payment for the Stripe checkout (e.g. bank debit) finally cleared and the subscription is now active."

    if et == "customer.subscription.created":
        st = (obj.get("status") or "").strip() or "unknown"
        title = "Subscription created in Stripe"
        return title, f"Stripe created a new subscription for this customer; current status: “{st}”."

    if et == "customer.subscription.trial_will_end":
        title = "Free trial is ending soon"
        return title, "Stripe will stop the free trial within ~3 days and start charging the customer’s card on file."

    if et == "setup_intent.setup_failed":
        title = "Card could not be saved"
        reason = _stripe_decline_reason(obj)
        bits = ["The customer tried to save a payment method, but Stripe rejected it."]
        if reason:
            bits.append(f"Stripe reason: {reason}")
        return title, " ".join(bits)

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
        return title, "The customer opened Stripe Checkout but did not pay before the session timed out, so the subscription was not created."

    if et == "payment_intent.succeeded":
        title = "Card payment succeeded"
        amt = _stripe_amount_dollars(obj, "amount_received", "amount")
        cur = _stripe_currency(obj)
        if amt is not None:
            return title, f"Stripe confirmed a {cur} ${amt:.2f} card payment for this customer."
        return title, "Stripe confirmed the card payment for this payment intent."

    if et == "payment_intent.payment_failed":
        title = "Card payment failed"
        reason = _stripe_decline_reason(obj)
        amt = _stripe_amount_dollars(obj, "amount")
        cur = _stripe_currency(obj)
        bits = []
        if amt is not None:
            bits.append(f"Stripe tried a {cur} ${amt:.2f} card payment")
        else:
            bits.append("Stripe tried to take a card payment")
        bits.append("but it did not go through.")
        if reason:
            bits.append(f"Stripe reason: {reason}")
        bits.append("No subscription change. The customer can retry from billing.")
        return title, " ".join(bits)

    if et == "invoice.created":
        title = "New invoice created in Stripe"
        amt = _stripe_amount_dollars(obj, "amount_due", "total")
        cur = _stripe_currency(obj)
        reason = _stripe_invoice_billing_reason(obj)
        bits = ["Stripe drafted a new invoice for this subscription"]
        if reason:
            bits.append(f"({reason})")
        bits.append(".")
        if amt is not None:
            bits.append(f"Amount due: {cur} ${amt:.2f}.")
        bits.append("Payment will be attempted automatically once Stripe finalises the invoice.")
        return title, " ".join(bits)

    if et == "invoice.finalized":
        title = "Invoice finalised - payment will be attempted"
        amt = _stripe_amount_dollars(obj, "amount_due", "total")
        cur = _stripe_currency(obj)
        hosted = (obj.get("hosted_invoice_url") or "").strip()
        bits = ["Stripe locked in the invoice and will charge the saved card next."]
        if amt is not None:
            bits.append(f"Amount: {cur} ${amt:.2f}.")
        if hosted:
            bits.append(f"Hosted invoice: {hosted}")
        return title, " ".join(bits)

    if et == "invoice.upcoming":
        title = "Renewal invoice preview"
        amt = _stripe_amount_dollars(obj, "amount_due", "total")
        cur = _stripe_currency(obj)
        bits = ["Stripe sent the upcoming-renewal preview for this subscription (charge has NOT happened yet)."]
        if amt is not None:
            bits.append(f"Estimated charge: {cur} ${amt:.2f}.")
        return title, " ".join(bits)

    if et == "invoice.voided":
        title = "Invoice voided in Stripe"
        return title, "An invoice was voided. No money is owed for it; if it was already paid, look for a separate refund event."

    if et == "invoice.marked_uncollectible":
        title = "Invoice marked uncollectible"
        return (
            title,
            "Stripe gave up trying to collect this invoice (after retries) and marked it as a write-off. "
            "Customer access usually moves to the free plan unless you reinstate manually.",
        )

    if et == "payment_method.attached":
        title = "Customer added a card to their account"
        card = _stripe_card_label(obj) or "a new payment method"
        return title, f"Stripe saved {card} for this customer. They can use it on the next renewal or self-service billing portal."

    if et == "payment_method.detached":
        title = "Customer removed a saved card"
        card = _stripe_card_label(obj) or "a saved payment method"
        return title, f"Stripe removed {card} from this customer. If it was the only card, future renewals may fail until they add a new one."

    if et == "payment_method.updated":
        title = "Saved card details were updated"
        return title, "Stripe updated the saved payment method (e.g. expiry refresh from card networks)."

    if et == "customer.created":
        title = "Customer record created in Stripe"
        return title, "Stripe created a new customer record (cus_...) for this tenant - required before any subscription or charge."

    if et == "customer.updated":
        title = "Customer billing info updated in Stripe"
        return title, "Billing email, name, address, default payment method, or tax info changed on this Stripe customer."

    if et == "customer.deleted":
        title = "Customer record deleted in Stripe"
        return title, "Stripe removed the customer record. Any active subscription is also gone; the tenant can no longer be billed without re-creating the customer."

    if et == "customer.subscription.paused":
        title = "Subscription paused in Stripe"
        return title, "Billing is paused. Stripe will not charge for the current period; access depends on your app rules."

    if et == "customer.subscription.resumed":
        title = "Subscription resumed in Stripe"
        return title, "Billing resumed. Stripe will charge again on the next cycle."

    if et == "customer.subscription.pending_update_applied":
        title = "Pending subscription change took effect"
        return title, "A scheduled subscription change (e.g. plan switch at period end) is now active."

    if et == "customer.subscription.pending_update_expired":
        title = "Pending subscription change expired"
        return title, "A scheduled subscription change did not get applied in time and was dropped."

    if et == "radar.early_fraud_warning.created":
        title = "Early fraud warning from card network"
        return (
            title,
            "The card network warned Stripe that this charge may be fraudulent (likely chargeback incoming). "
            "Review the order and consider refunding before a dispute hits the account.",
        )

    if et == "review.opened":
        title = "Stripe Radar opened a review"
        return title, "A high-risk charge was flagged for manual review. Funds may be on hold; check Stripe -> Radar -> Reviews."

    if et == "review.closed":
        title = "Stripe Radar closed a review"
        return title, "Stripe finished reviewing a flagged charge. Check Stripe -> Radar for the outcome (approved / refunded)."

    if et == "payout.paid":
        title = "Stripe paid out funds to your bank"
        amt = _stripe_amount_dollars(obj, "amount")
        cur = _stripe_currency(obj)
        if amt is not None:
            return title, f"Stripe transferred {cur} ${amt:.2f} from your Stripe balance to your bank. This batch may include this customer’s charge."
        return title, "Stripe transferred funds from your Stripe balance to your bank account."

    if et == "payout.failed":
        title = "Stripe payout to bank failed"
        return title, "Stripe could not deposit funds to your bank account. Fix the bank details in Stripe -> Settings -> Payouts."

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
            body += f' Code entered: “{promo[:40]}{"..." if len(promo) > 40 else ""}”.'
        if ppid:
            body += " A package promotion id was included."
        return "Customer applied a promo or coupon", body
    if step == "going_to_stripe":
        sid_val = (payload.get("stripe_session_id") or "").strip()
        body = f"They left your site to enter card details on Stripe’s secure page for {plan}."
        if bp:
            body += f" Billing: {bp} month(s) per invoice."
        if sid_val:
            body += f" Stripe session: {sid_val}."
        body += " Payment has NOT been taken yet - this step just means the browser opened Stripe’s page."
        return "Customer continued to Stripe to pay", body
    if step == "subscribe_started":
        body = f"They submitted card details for {plan} using the embedded form (no Stripe Checkout redirect)."
        if bp:
            body += f" {bp} month(s) per invoice."
        return "Customer paid with card on your site", body
    if step == "subscribe_failed":
        body = (
            f"Card details for {plan} were submitted on the embedded form but Stripe rejected the attempt."
            " Nothing was charged and the subscription was not activated."
        )
        if note:
            body += f" Reason from Stripe: {note}"
        return "Card submission failed on your site", body
    if step == "subscribe_requires_action":
        body = (
            f"The customer’s bank asked for extra verification (3D Secure / SCA) on the {plan} payment."
            " They need to approve the payment in the popup before it can complete."
        )
        return "Bank wants extra verification (3DS)", body
    if step == "stripe_returned_cancel":
        body = (
            f"They opened Stripe’s hosted payment page for {plan} but came back to your site without paying."
            " The Stripe checkout session was cancelled (or the tab was closed and they returned via the cancel URL). No money moved."
        )
        if bp:
            body += f" Selected billing length: {bp} month(s) per invoice."
        return "Customer left Stripe without paying", body
    if step == "stripe_returned_success":
        return (
            "Customer opened your success page (return URL)",
            f"They were redirected to your site’s checkout success URL for {plan}. "
            "That only means Stripe sent them back here - it does not mean payment is confirmed yet. "
            "The session can still be open/unpaid until Stripe finishes processing; the next verify or webhook row shows the real outcome.",
        )
    if step == "checkout_abandoned_hint":
        return (
            "Customer may have left checkout",
            (note or "The tab was closed or they navigated away before paying.") + f" Context: {plan}.",
        )

    # --- server-side journey steps added for full observability ---
    if step == "verifying":
        sid_val = (payload.get("stripe_session_id") or "").strip()
        body = (
            f"Our server is contacting Stripe to confirm payment status for {plan} "
            "before activating the subscription."
        )
        if sid_val:
            body += f" Session: {sid_val}."
        return "Verifying payment with Stripe", body

    if step == "session_retrieved":
        sid_val = (payload.get("stripe_session_id") or "").strip()
        status = (payload.get("status") or "").strip()
        ps = (payload.get("payment_status") or "").strip()
        body = f"Stripe Checkout Session data was successfully retrieved from Stripe for {plan}."
        if sid_val:
            body += f" Session: {sid_val}."
        if status or ps:
            body += f" Session status: {status or '-'}, payment status: {ps or '-'}."
        return "Stripe session data retrieved", body

    if step == "package_assigned":
        src = (payload.get("source") or "browser").strip()
        label = "browser verify" if src == "browser" else ("Stripe webhook" if src == "webhook" else src)
        body = f"The {plan} package was activated in our system for this account - applied via {label}."
        if bp:
            body += f" Billing: {bp} month(s) per invoice."
        sub_id = (payload.get("subscription_id") or "").strip()
        if sub_id:
            body += f" Stripe subscription: {sub_id}."
        return "Package activated for customer", body

    if step == "webhook_received":
        etype = (payload.get("event_type") or "checkout.session.completed").strip()
        eid = (payload.get("stripe_event_id") or "").strip()
        body = (
            f"Stripe sent a '{etype}' notification directly to our server "
            "(background path - independent of the customer's browser). "
            "This is our server-to-server (IPN-style) payment confirmation channel."
        )
        if eid:
            body += f" Stripe event id: {eid}."
        return "Stripe webhook received - server background path", body

    if step == "paid":
        src = (payload.get("source") or "webhook").strip()
        label = "browser verify" if src == "browser" else ("Stripe webhook" if src == "webhook" else src)
        body = f"Payment for {plan} is confirmed as paid by Stripe - confirmed via {label}."
        if bp:
            body += f" Billing: {bp} month(s) per invoice."
        amt = payload.get("amount_total_usd")
        if amt is not None:
            try:
                body += f" Amount: USD ${float(amt):.2f}."
            except (TypeError, ValueError):
                pass
        return "Payment confirmed - paid", body

    if step == "redirecting_to_success":
        body = (
            f"The customer's browser is being redirected to the success page for {plan}. "
            "This is the browser return path after Stripe Checkout; "
            "the verify step that follows is what actually confirms payment."
        )
        return "Redirecting browser to success page", body

    return (f"Checkout activity: {step}", note or "Step recorded for this order timeline.")


def classify_stripe_log_kind(event_type: str, stripe_object: Optional[Dict[str, Any]] = None) -> str:
    et = (event_type or "").strip()
    if et == "checkout.session.completed" and isinstance(stripe_object, dict):
        ps = (stripe_object.get("payment_status") or "").strip().lower()
        if ps in ("paid", "no_payment_required"):
            return "payment_success"
        # unpaid / async still collecting - do not label as successful payment
        return "payment_gateway"
    if et in (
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
        "payment_intent.requires_action",
        "charge.failed",
        "checkout.session.async_payment_failed",
        "customer.subscription.payment_failed",
        "setup_intent.setup_failed",
        "charge.dispute.created",
    ):
        return "payment_declined"
    if et in (
        "customer.subscription.deleted",
        "customer.subscription.paused",
        "checkout.session.expired",
        "charge.refunded",
        "invoice.voided",
        "invoice.marked_uncollectible",
        "payment_method.detached",
        "payout.failed",
        "customer.deleted",
        "radar.early_fraud_warning.created",
        "review.opened",
    ):
        return "payment_leave"
    if et in (
        "payout.paid",
        "customer.subscription.resumed",
    ):
        return "payment_success"
    if et.startswith("customer.subscription.") or et.startswith("invoice.") or et.startswith("payment_intent.") or et.startswith("charge.") or et.startswith("payment_method.") or et.startswith("payout.") or et.startswith("customer.") or et.startswith("review."):
        return "payment_gateway"
    return "payment_gateway"


def _stripe_customer_id_from_object(obj: Dict[str, Any]) -> Optional[str]:
    """Stripe may send customer as cus_xxx string or as an expanded {id: cus_xxx} object.

    For `customer.*` events the object itself IS the customer, so its `id`
    is the cus_... we want.
    """
    c = obj.get("customer")
    if isinstance(c, str) and c.startswith("cus_"):
        return c
    if isinstance(c, dict):
        cid = c.get("id")
        if isinstance(cid, str) and cid.startswith("cus_"):
            return cid
    if obj.get("object") == "customer":
        cid = obj.get("id")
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
        obj0 = (event.get("data") or {}).get("object") or {}
        obj0 = obj0 if isinstance(obj0, dict) else {}
        kind = classify_stripe_log_kind(et, obj0)
        tenant_id = resolve_tenant_id_from_stripe_event(db, event)
        if not tenant_id and tenant_id_hint:
            tenant_id = tenant_id_hint
        if not tenant_id:
            # Still store unattributed gateway events (admin cannot filter by tenant - skip or use null tenant)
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
