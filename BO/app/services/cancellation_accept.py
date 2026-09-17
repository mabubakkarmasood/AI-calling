"""Cancellation appeal settlement: Stripe refund, subscription cancel, tenant downgrade (split steps)."""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Dict, Optional, Tuple

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.admin_user import AdminUser
from app.models.cancellation_appeal import CancellationAppeal
from app.models.tenant import Tenant
from stripe.error import StripeError

logger = logging.getLogger(__name__)


def _raise_invoice_list_stripe_error(ex: BaseException) -> None:
    """Turn Stripe Invoice.list failures into ValueError so admin routes return 400, not 500."""
    if not isinstance(ex, StripeError):
        raise ex
    msg = getattr(ex, "user_message", None) or str(ex) or type(ex).__name__
    low = msg.lower()
    if "no such customer" in low or "no such subscription" in low:
        raise ValueError(
            "Stripe has no customer or subscription for this tenant with the configured API key "
            "(wrong Stripe account, test vs live mismatch, or the objects were deleted in Stripe). "
            "Update the tenant's Stripe billing fields or reject this appeal."
        ) from ex
    raise ValueError(f"Stripe could not list paid invoices: {msg}") from ex


def _invoice_to_dict(inv: Any) -> Dict[str, Any]:
    if isinstance(inv, dict):
        return inv
    if hasattr(inv, "to_dict"):
        return inv.to_dict()
    return dict(inv)


def latest_paid_charge_for_subscription(
    stripe_module: Any,
    *,
    customer_id: str,
    subscription_id: str,
) -> Tuple[Optional[str], Optional[int]]:
    """
    Return (charge_id, invoice_amount_paid_cents) for the most recent paid invoice
    on this subscription with a positive amount_paid.
    """
    try:
        invs = stripe_module.Invoice.list(
            customer=customer_id,
            subscription=subscription_id,
            status="paid",
            limit=20,
        )
    except StripeError as ex:
        _raise_invoice_list_stripe_error(ex)

    for inv in invs.data or []:
        d = _invoice_to_dict(inv)
        total = int(d.get("amount_paid") or 0)
        if total <= 0:
            continue
        ch = d.get("charge")
        if isinstance(ch, str) and ch.startswith("ch_"):
            return ch, total
        if isinstance(ch, dict) and isinstance(ch.get("id"), str):
            return ch["id"], total
        pi_raw = d.get("payment_intent")
        pi_id = pi_raw if isinstance(pi_raw, str) else (pi_raw.get("id") if isinstance(pi_raw, dict) else None)
        if isinstance(pi_id, str) and pi_id.startswith("pi_"):
            try:
                pi = stripe_module.PaymentIntent.retrieve(pi_id, expand=["latest_charge"])
            except StripeError as ex:
                logger.warning("PaymentIntent.retrieve %s failed, skipping invoice: %s", pi_id, ex)
                continue
            pd = pi if isinstance(pi, dict) else pi.to_dict()
            lc = pd.get("latest_charge")
            if isinstance(lc, str) and lc.startswith("ch_"):
                return lc, total
            if isinstance(lc, dict) and isinstance(lc.get("id"), str):
                return lc["id"], total
    return None, None


def _stripe_client() -> Any:
    settings = get_settings()
    if not (settings.STRIPE_SECRET_KEY or "").strip():
        raise ValueError("Stripe is not configured")
    import stripe

    stripe.api_key = settings.STRIPE_SECRET_KEY
    return stripe


def get_tenant_for_appeal(db: Session, appeal: CancellationAppeal) -> Tenant:
    tenant = db.query(Tenant).filter(Tenant.id == appeal.tenant_id).first()
    if not tenant:
        raise ValueError("Tenant not found")
    return tenant


def tenant_has_revoked_cancellation_access(db: Session, tenant_id) -> bool:
    """True when admin revoked access and tenant has not re-subscribed."""
    from app.services.feature_usage_registry import tenant_has_active_paid_plan

    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if tenant and tenant_has_active_paid_plan(tenant):
        return False
    row = (
        db.query(CancellationAppeal)
        .filter(
            CancellationAppeal.tenant_id == tenant_id,
            CancellationAppeal.status == "accepted",
            CancellationAppeal.access_revoked_at.isnot(None),
        )
        .first()
    )
    return row is not None


def assert_tenant_has_stripe_subscription(tenant: Tenant) -> Tuple[str, str]:
    cid = (tenant.stripe_customer_id or "").strip()
    sub_id = (tenant.stripe_subscription_id or "").strip()
    if not cid.startswith("cus_") or not sub_id.startswith("sub_"):
        raise ValueError("Tenant has no active Stripe subscription to settle against")
    return cid, sub_id


def build_settlement_snapshot(db: Session, appeal: CancellationAppeal) -> Dict[str, Any]:
    """Compute JSON snapshot for Section 1 (latest paid invoice / charge context). Caller commits."""
    stripe = _stripe_client()
    tenant = get_tenant_for_appeal(db, appeal)
    cid, sub_id = assert_tenant_has_stripe_subscription(tenant)
    charge_id, inv_paid_cents = latest_paid_charge_for_subscription(
        stripe, customer_id=cid, subscription_id=sub_id
    )
    now = datetime.utcnow().isoformat() + "Z"
    snap: Dict[str, Any] = {
        "computed_at": now,
        "stripe_customer_id": cid,
        "stripe_subscription_id": sub_id,
        "latest_invoice_amount_paid_cents": inv_paid_cents,
        "stripe_charge_id": charge_id,
    }
    if charge_id:
        try:
            snap["remaining_refundable_cents"] = refundable_cents_on_charge(stripe, charge_id)
        except StripeError as ex:
            logger.warning("Charge.retrieve %s failed: %s", charge_id, ex)
            snap["remaining_refundable_cents"] = int(inv_paid_cents or 0)
    else:
        snap["remaining_refundable_cents"] = 0
    return snap


def refundable_cents_on_charge(stripe_module: Any, charge_id: str) -> int:
    ch = stripe_module.Charge.retrieve(charge_id)
    d = ch if isinstance(ch, dict) else ch.to_dict()
    amount = int(d.get("amount") or 0)
    refunded = int(d.get("amount_refunded") or 0)
    return max(0, amount - refunded)


def settlement_public_payload(
    appeal: CancellationAppeal,
    *,
    snapshot: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    snap = snapshot if snapshot is not None else (appeal.settlement_remaining_snapshot or {})
    upe = snap.get("usage_package_estimate") if isinstance(snap, dict) else None
    out: Dict[str, Any] = {
        "status": appeal.status,
        "settlement_accepted_at": appeal.settlement_accepted_at.isoformat() + "Z" if appeal.settlement_accepted_at else None,
        "funds_released_at": appeal.funds_released_at.isoformat() + "Z" if appeal.funds_released_at else None,
        "access_revoked_at": appeal.access_revoked_at.isoformat() + "Z" if appeal.access_revoked_at else None,
        "stripe_refund_id": appeal.stripe_refund_id,
        "stripe_charge_id": appeal.stripe_charge_id,
        "refund_amount_cents": appeal.refund_amount_cents,
        "settlement_remaining_snapshot": snap,
        "remaining_refundable_cents": int(snap.get("remaining_refundable_cents") or 0) if snap else 0,
        "latest_invoice_amount_paid_cents": snap.get("latest_invoice_amount_paid_cents") if snap else None,
    }
    if isinstance(upe, dict):
        out["usage_package_estimate"] = upe
    ulm = snap.get("usage_log_mirror") if isinstance(snap, dict) else None
    if isinstance(ulm, dict):
        out["usage_log_mirror"] = ulm
    return out


def accept_appeal_continue_to_settlement(
    db: Session,
    appeal: CancellationAppeal,
    admin: AdminUser,
) -> Dict[str, Any]:
    """
    Step 1: move pending -> settlement, assign admin, store remaining-funds snapshot. No refund, no access change.
    Does not commit.
    """
    if appeal.status != "pending":
        raise ValueError("Appeal must be pending to continue to settlement")
    _stripe_client()  # fail fast if Stripe not configured
    tenant = get_tenant_for_appeal(db, appeal)
    ensure_appeal_cancelled_plan_snapshot(db, appeal, tenant)
    snap = build_settlement_snapshot(db, appeal)
    appeal.status = "settlement"
    appeal.admin_id = admin.id
    appeal.settlement_accepted_at = datetime.utcnow()
    appeal.settlement_remaining_snapshot = snap
    db.add(appeal)
    return {"settlement": settlement_public_payload(appeal, snapshot=snap)}


def capture_cancelled_plan_fields(tenant: Tenant, db: Optional[Session] = None) -> Dict[str, Optional[str]]:
    """Snapshot plan slug + display name for appeal history (before tenant downgrade)."""
    slug = (tenant.subscription_plan or "free").strip() or "free"
    name: Optional[str] = None
    snap = tenant.subscription_plan_snapshot
    if isinstance(snap, dict):
        raw = (snap.get("plan_name") or "").strip()
        if raw:
            name = raw
    if not name and slug.lower() != "free" and db is not None:
        try:
            from app.models.plan import Plan

            plan_row = db.query(Plan).filter(Plan.slug == slug).first()
            if plan_row and plan_row.name:
                name = str(plan_row.name).strip() or None
        except Exception:
            pass
    return {"cancelled_subscription_plan": slug, "cancelled_plan_name": name}


def ensure_appeal_cancelled_plan_snapshot(db: Session, appeal: CancellationAppeal, tenant: Tenant) -> None:
    """Backfill frozen plan on appeal if missing (legacy rows or pre-migration)."""
    if (appeal.cancelled_subscription_plan or "").strip():
        return
    fields = capture_cancelled_plan_fields(tenant, db)
    appeal.cancelled_subscription_plan = fields.get("cancelled_subscription_plan")
    appeal.cancelled_plan_name = fields.get("cancelled_plan_name")
    db.add(appeal)


def complete_appeal_funds_no_refund(db: Session, appeal: CancellationAppeal) -> Dict[str, Any]:
    """
    Step 2 (no refund): mark funds step complete without calling Stripe Refund.create.
    Does not commit. Idempotent if funds_released_at already set.
    """
    if appeal.status != "settlement":
        raise ValueError("Appeal must be in settlement to complete funds step")
    if appeal.access_revoked_at:
        raise ValueError("Access already revoked; cannot change funds step")

    if appeal.funds_released_at:
        return {
            "already_done": True,
            "stripe_refund_id": appeal.stripe_refund_id,
            "stripe_charge_id": appeal.stripe_charge_id,
            "refund_amount_cents": appeal.refund_amount_cents,
        }

    snap = appeal.settlement_remaining_snapshot
    charge_id = snap.get("stripe_charge_id") if isinstance(snap, dict) else None
    appeal.funds_released_at = datetime.utcnow()
    appeal.refund_amount_cents = 0
    appeal.stripe_refund_id = None
    if isinstance(charge_id, str) and charge_id.startswith("ch_"):
        appeal.stripe_charge_id = charge_id
    db.add(appeal)
    return {"skipped": True, "reason": "admin_no_refund", "refund_amount_cents": 0}


def release_appeal_funds(
    db: Session,
    appeal: CancellationAppeal,
    *,
    refund_amount_cents: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Step 2 (with refund): issue Stripe refund then mark complete. Does not commit.
    Idempotent if funds_released_at already set.
    """
    if appeal.status != "settlement":
        raise ValueError("Appeal must be in settlement to release funds")
    if appeal.access_revoked_at:
        raise ValueError("Access already revoked; cannot change funds step")

    if appeal.funds_released_at:
        return {
            "already_done": True,
            "stripe_refund_id": appeal.stripe_refund_id,
            "stripe_charge_id": appeal.stripe_charge_id,
            "refund_amount_cents": appeal.refund_amount_cents,
        }

    stripe = _stripe_client()
    snap = appeal.settlement_remaining_snapshot
    if not isinstance(snap, dict) or not snap:
        raise ValueError("Settlement snapshot missing; restart from accept-continue")

    charge_id = snap.get("stripe_charge_id")
    if not isinstance(charge_id, str) or not charge_id.startswith("ch_"):
        # No charge to refund - still require explicit release step to mark Section 2 done
        appeal.funds_released_at = datetime.utcnow()
        appeal.refund_amount_cents = 0
        appeal.stripe_charge_id = None
        db.add(appeal)
        return {"skipped": True, "reason": "no_paid_charge", "refund_amount_cents": 0}

    if refund_amount_cents is not None and refund_amount_cents <= 0:
        raise ValueError("refund_amount_cents must be positive when provided")

    remaining = refundable_cents_on_charge(stripe, charge_id)
    if remaining <= 0:
        appeal.funds_released_at = datetime.utcnow()
        appeal.stripe_charge_id = charge_id
        appeal.refund_amount_cents = 0
        db.add(appeal)
        return {"skipped": True, "reason": "nothing_refundable_on_charge", "refund_amount_cents": 0}

    if refund_amount_cents is not None and refund_amount_cents > remaining:
        raise ValueError(f"refund_amount_cents exceeds remaining refundable ({remaining} cents)")

    kwargs: Dict[str, Any] = {"charge": charge_id}
    if refund_amount_cents is not None:
        kwargs["amount"] = int(refund_amount_cents)

    idem = f"cancel_apl_rel_{appeal.id}"
    try:
        ref = stripe.Refund.create(
            **kwargs,
            metadata={"cancellation_appeal_id": str(appeal.id)},
            idempotency_key=idem,
        )
    except StripeError as ex:
        logger.exception("Stripe Refund.create failed for appeal %s: %s", appeal.id, ex)
        msg = getattr(ex, "user_message", None) or str(ex)
        raise ValueError(f"Stripe refund failed: {msg}") from ex

    ref_dict = ref if isinstance(ref, dict) else ref.to_dict()
    refund_id = ref_dict.get("id")
    amount_refunded = ref_dict.get("amount")

    appeal.funds_released_at = datetime.utcnow()
    appeal.stripe_refund_id = str(refund_id) if refund_id else None
    appeal.stripe_charge_id = charge_id
    appeal.refund_amount_cents = int(amount_refunded) if amount_refunded is not None else refund_amount_cents
    db.add(appeal)
    return {
        "stripe_refund_id": appeal.stripe_refund_id,
        "stripe_charge_id": charge_id,
        "refund_amount_cents": appeal.refund_amount_cents,
    }


def downgrade_tenant_after_subscription_cancel(db: Session, tenant: Tenant) -> None:
    """Match ``customer.subscription.deleted`` webhook behaviour (free plan + phone release)."""
    tenant.subscription_plan = "free"
    tenant.stripe_subscription_id = None
    tenant.subscription_plan_snapshot = None
    tenant.subscription_entitlement_id = None
    tenant.feature_module_rates_snapshot = None
    tenant.feature_module_rates_captured_at = None
    try:
        from app.services.phone_number_inventory import PhoneNumberInventoryService

        inventory = PhoneNumberInventoryService(db)
        inventory.release_from_tenant(tenant.id, grace_period_days=30)
        logger.info("Tenant %s subscription cancelled via appeal settlement; phone scheduled for release", tenant.id)
    except Exception as e:
        logger.error("Failed to release phone number for tenant %s: %s", tenant.id, e)


def revoke_appeal_access(db: Session, appeal: CancellationAppeal) -> Dict[str, Any]:
    """
    Step 3: cancel Stripe subscription (if still present) and downgrade tenant; mark appeal accepted.
    Refund (section 2) is optional - admins may revoke access without issuing a refund through this flow.
    Does not commit. Idempotent if already revoked.
    """
    if appeal.status == "accepted":
        tenant = get_tenant_for_appeal(db, appeal)
        return {
            "already_done": True,
            "subscription_id_cancelled": None,
            "tenant_subscription_plan": tenant.subscription_plan,
        }
    if appeal.status != "settlement":
        raise ValueError("Appeal must be in settlement to revoke access")

    if appeal.access_revoked_at:
        tenant = get_tenant_for_appeal(db, appeal)
        return {
            "already_done": True,
            "subscription_id_cancelled": None,
            "tenant_subscription_plan": tenant.subscription_plan,
        }

    stripe = _stripe_client()
    tenant = get_tenant_for_appeal(db, appeal)
    sub_id = (tenant.stripe_subscription_id or "").strip()

    cancelled_sub: Optional[str] = None
    if sub_id.startswith("sub_"):
        try:
            stripe.Subscription.delete(sub_id)
            cancelled_sub = sub_id
        except StripeError as ex:
            logger.warning("Stripe Subscription.delete %s: %s - still downgrading tenant", sub_id, ex)
        except Exception as ex:
            logger.warning("Stripe Subscription.delete %s: %s - still downgrading tenant", sub_id, ex)

    downgrade_tenant_after_subscription_cancel(db, tenant)

    appeal.status = "accepted"
    appeal.decided_at = datetime.utcnow()
    appeal.access_revoked_at = datetime.utcnow()
    db.add(appeal)
    return {
        "subscription_id_cancelled": cancelled_sub,
        "tenant_subscription_plan": tenant.subscription_plan,
    }


def refresh_settlement_remaining_in_db(db: Session, appeal: CancellationAppeal) -> Dict[str, Any]:
    """Recompute snapshot.remaining_refundable_cents from Stripe while in settlement and funds not released."""
    if appeal.status != "settlement" or appeal.funds_released_at:
        return settlement_public_payload(appeal)
    stripe = _stripe_client()
    snap = dict(appeal.settlement_remaining_snapshot or {})
    ch = snap.get("stripe_charge_id")
    if isinstance(ch, str) and ch.startswith("ch_"):
        try:
            snap["remaining_refundable_cents"] = refundable_cents_on_charge(stripe, ch)
        except StripeError as ex:
            logger.warning("refresh remaining failed: %s", ex)
    else:
        snap["remaining_refundable_cents"] = 0
    snap["computed_at"] = datetime.utcnow().isoformat() + "Z"
    tenant = db.query(Tenant).filter(Tenant.id == appeal.tenant_id).first()
    if tenant:
        try:
            from app.services.settlement_usage_estimate import build_usage_package_estimate

            snap["usage_package_estimate"] = build_usage_package_estimate(
                db,
                tenant,
                stripe_module=stripe,
                stripe_remaining_refundable_cents=int(snap.get("remaining_refundable_cents") or 0),
                settlement_charge_id=ch if isinstance(ch, str) else None,
            )
        except Exception as ex:
            logger.warning("usage package estimate failed: %s", ex)
            snap["usage_package_estimate"] = {"error": str(ex), "computed_at": datetime.utcnow().isoformat() + "Z"}
        try:
            from app.services.settlement_usage_estimate import build_usage_log_mirror_for_settlement

            snap["usage_log_mirror"] = build_usage_log_mirror_for_settlement(
                db,
                tenant,
                stripe_module=stripe,
                settlement_charge_id=ch if isinstance(ch, str) else None,
            )
        except Exception as ex:
            logger.warning("usage_log_mirror failed: %s", ex)
            snap["usage_log_mirror"] = {"error": str(ex), "computed_at": datetime.utcnow().isoformat() + "Z"}
    appeal.settlement_remaining_snapshot = snap
    db.add(appeal)
    return settlement_public_payload(appeal, snapshot=snap)
