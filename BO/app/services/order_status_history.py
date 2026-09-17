"""Append admin Order status rows from Stripe (e.g. refunds) for subscription Log/history."""
import logging
import re
from typing import Any, Dict, Optional, Set
from uuid import UUID

from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import SessionLocal
from app.models.tenant import Tenant
from app.models.tenant_order_status_history import TenantOrderStatusHistory
from app.services.payment_activity_log import resolve_tenant_id_from_stripe_event

logger = logging.getLogger(__name__)
settings = get_settings()

_CHARGE_IN_COMMENT_RE = re.compile(r"Charge (ch_[A-Za-z0-9]+)")


def _stripe_obj_to_dict(obj: Any) -> Dict[str, Any]:
    if obj is None:
        return {}
    if isinstance(obj, dict):
        return obj
    to_d = getattr(obj, "to_dict", None)
    if callable(to_d):
        try:
            return dict(to_d())
        except Exception:
            pass
    try:
        return dict(obj)
    except Exception:
        return {}


def charge_allowlist_for_subscription_invoices(
    stripe_mod: Any,
    customer_id: str,
    subscription_id: Optional[str],
) -> Optional[Set[str]]:
    """Charge ids from paid invoices for this subscription.

    Returns ``None`` when subscription id is missing or invalid (caller: no subscription scoping).
    Returns a (possibly empty) set when the subscription id is valid - empty means no invoice
    charges were found, so refund rows should not be attributed to this order.
    """
    cid = (customer_id or "").strip()
    sid = (subscription_id or "").strip()
    if not cid.startswith("cus_") or not sid.startswith("sub_"):
        return None
    out: Set[str] = set()
    try:
        inv_resp = stripe_mod.Invoice.list(
            customer=cid,
            subscription=sid,
            limit=100,
            expand=["data.charge"],
        )
        inv_data = getattr(inv_resp, "data", None) or []
        for inv_obj in inv_data:
            inv = _stripe_obj_to_dict(inv_obj)
            ch_raw = inv.get("charge")
            ch_dict: Dict[str, Any] = {}
            if isinstance(ch_raw, dict):
                ch_dict = ch_raw
            elif isinstance(ch_raw, str) and ch_raw.startswith("ch_"):
                try:
                    ch_dict = _stripe_obj_to_dict(stripe_mod.Charge.retrieve(ch_raw))
                except Exception:
                    ch_dict = {"id": ch_raw}
            ch_id = ch_dict.get("id") if ch_dict.get("id") else (ch_raw if isinstance(ch_raw, str) else None)
            if isinstance(ch_id, str) and ch_id.startswith("ch_"):
                out.add(ch_id)
    except Exception as ex:
        logger.warning("charge_allowlist_for_subscription_invoices: %s", ex)
        return set()
    return out


def order_status_history_row_visible_for_subscription(
    *,
    admin_email: Optional[str],
    comment: Optional[str],
    charge_allowlist: Optional[Set[str]],
) -> bool:
    """Hide Stripe refund sync rows that belong to other subscriptions (other charges)."""
    if charge_allowlist is None:
        return True
    who = (admin_email or "").strip().lower()
    if who not in ("stripe_sync", "stripe_webhook"):
        return True
    m = _CHARGE_IN_COMMENT_RE.search(comment or "")
    if not m:
        return True
    return m.group(1) in charge_allowlist


def _tenant_from_stripe_customer_id(db: Session, customer_id: Optional[str]) -> Optional[UUID]:
    if not customer_id or not isinstance(customer_id, str) or not customer_id.startswith("cus_"):
        return None
    t = db.query(Tenant).filter(Tenant.stripe_customer_id == customer_id).first()
    return t.id if t else None


def _tenant_from_charge_id(db: Session, charge_id: Optional[str]) -> Optional[UUID]:
    if not charge_id or not isinstance(charge_id, str) or not charge_id.startswith("ch_"):
        return None
    if not (settings.STRIPE_SECRET_KEY or "").strip():
        return None
    try:
        import stripe as stripe_mod

        stripe_mod.api_key = settings.STRIPE_SECRET_KEY
        ch = stripe_mod.Charge.retrieve(charge_id)
        cid = ch.get("customer") if isinstance(ch, dict) else getattr(ch, "customer", None)
        if isinstance(cid, dict):
            cid = cid.get("id")
        return _tenant_from_stripe_customer_id(db, cid if isinstance(cid, str) else None)
    except Exception as ex:
        logger.debug("order_status_history: Charge.retrieve failed for %s: %s", charge_id, ex)
        return None


def _resolve_tenant_for_refund_event(db: Session, event: Dict[str, Any], tenant_id_hint: Optional[UUID]) -> Optional[UUID]:
    if tenant_id_hint:
        return tenant_id_hint
    tid = resolve_tenant_id_from_stripe_event(db, event)
    if tid:
        return tid
    obj = (event.get("data") or {}).get("object") or {}
    if not isinstance(obj, dict):
        return None
    ch = obj.get("charge")
    if isinstance(ch, dict):
        cust = ch.get("customer")
        if isinstance(cust, dict):
            cust = cust.get("id")
        tid2 = _tenant_from_stripe_customer_id(db, cust if isinstance(cust, str) else None)
        if tid2:
            return tid2
    ch_id = ch if isinstance(ch, str) else None
    return _tenant_from_charge_id(db, ch_id)


def _payment_status_for_refund(refund_obj: Dict[str, Any], charge_obj: Optional[Dict[str, Any]]) -> str:
    amt = int(refund_obj.get("amount") or 0)
    ch_amt = int((charge_obj or {}).get("amount") or 0) if isinstance(charge_obj, dict) else 0
    if ch_amt > 0 and 0 < amt < ch_amt:
        return "Partial Refund"
    return "Refunded"


def _dedupe_comment_has_refund_id(db: Session, tenant_id: UUID, refund_id: str) -> bool:
    marker = f"stripe_refund_id:{refund_id}"
    exists = (
        db.query(TenantOrderStatusHistory.id)
        .filter(
            TenantOrderStatusHistory.tenant_id == tenant_id,
            TenantOrderStatusHistory.comment.contains(marker),
        )
        .first()
    )
    return exists is not None


def ensure_refund_order_status_rows_for_tenant(
    db: Optional[Session],
    tenant: "Tenant",
) -> int:
    """
    Backfill Order status history from live Stripe Refund.list when webhooks were missed.
    Pass ``db=None`` to open a fresh session (safe to call from a background thread).
    """
    cid = (getattr(tenant, "stripe_customer_id", None) or "").strip()
    if not cid.startswith("cus_") or not (settings.STRIPE_SECRET_KEY or "").strip():
        return 0

    own_db = db is None
    if own_db:
        db = SessionLocal()

    inserted = 0
    pending_rids: set = set()
    try:
        import stripe as stripe_mod

        stripe_mod.api_key = settings.STRIPE_SECRET_KEY
        sub_raw = (getattr(tenant, "stripe_subscription_id", None) or "").strip()
        charge_allowlist: Optional[Set[str]] = None
        if sub_raw.startswith("sub_"):
            charge_allowlist = charge_allowlist_for_subscription_invoices(stripe_mod, cid, sub_raw)

        resp = stripe_mod.Refund.list(limit=100, expand=["data.charge", "data.charge.customer"])
        chunk = getattr(resp, "data", None) or []
        for ref_obj in chunk:
            ref = ref_obj if isinstance(ref_obj, dict) else ref_obj.to_dict() if hasattr(ref_obj, "to_dict") else {}
            if not isinstance(ref, dict):
                continue
            if (ref.get("status") or "").lower() != "succeeded":
                continue
            rid = ref.get("id")
            if not isinstance(rid, str) or not rid.startswith("re_"):
                continue
            ch = ref.get("charge")
            ch_dict = ch if isinstance(ch, dict) else None
            ch_id_for_allow = None
            if isinstance(ch_dict, dict) and isinstance(ch_dict.get("id"), str):
                ch_id_for_allow = ch_dict.get("id")
            elif isinstance(ch, str) and ch.startswith("ch_"):
                ch_id_for_allow = ch
            if charge_allowlist is not None:
                if not ch_id_for_allow or ch_id_for_allow not in charge_allowlist:
                    continue
            cust = None
            if ch_dict:
                cus = ch_dict.get("customer")
                if isinstance(cus, dict):
                    cust = cus.get("id")
                elif isinstance(cus, str):
                    cust = cus
            if cust != cid:
                continue
            if _dedupe_comment_has_refund_id(db, tenant.id, rid) or rid in pending_rids:
                continue
            pending_rids.add(rid)
            label = _payment_status_for_refund(ref, ch_dict)
            amount_cents = int(ref.get("amount") or 0)
            cur = (ref.get("currency") or "usd").upper()
            ch_part = ch_dict.get("id") if isinstance(ch_dict, dict) else (ch if isinstance(ch, str) else "-")
            dollars = amount_cents / 100.0
            comment = (
                f"stripe_refund_id:{rid} · Charge {ch_part} · "
                f"Stripe sync (Refund.list) · {cur} {dollars:.2f}"
            )
            db.add(
                TenantOrderStatusHistory(
                    tenant_id=tenant.id,
                    payment_status=label,
                    comment=comment,
                    admin_user_id=None,
                    admin_email="stripe_sync",
                )
            )
            inserted += 1
        if inserted:
            db.commit()
    except Exception as exc:
        logger.warning("ensure_refund_order_status_rows_for_tenant failed: %s", exc, exc_info=True)
        try:
            db.rollback()
        except Exception:
            pass
    finally:
        if own_db:
            db.close()
    return inserted


def sync_refund_order_status_from_stripe_event(
    event: Dict[str, Any],
    *,
    tenant_id_hint: Optional[UUID] = None,
) -> None:
    """When Stripe sends refund events, append one Order status row per refund id (deduped)."""
    et = str(event.get("type") or "")
    if et not in ("refund.created", "charge.refunded"):
        return

    db = SessionLocal()
    try:
        obj = (event.get("data") or {}).get("object") or {}
        if not isinstance(obj, dict):
            return

        tenant_id = _resolve_tenant_for_refund_event(db, event, tenant_id_hint)
        if not tenant_id:
            logger.debug("order_status_history: no tenant for %s", et)
            return

        refunds_to_log: list[tuple[str, int, str, Optional[str], Optional[Dict[str, Any]]]] = []

        if et == "refund.created":
            rid = obj.get("id")
            if not isinstance(rid, str) or not rid.startswith("re_"):
                return
            amt = int(obj.get("amount") or 0)
            cur = (obj.get("currency") or "usd").upper()
            ch_raw = obj.get("charge")
            ch_id = ch_raw if isinstance(ch_raw, str) else (ch_raw.get("id") if isinstance(ch_raw, dict) else None)
            ch_dict = ch_raw if isinstance(ch_raw, dict) else None
            refunds_to_log.append((rid, amt, cur, ch_id, ch_dict))

        elif et == "charge.refunded":
            charge_obj = obj
            ch_id = charge_obj.get("id")
            refunds = charge_obj.get("refunds")
            data = []
            if isinstance(refunds, dict):
                data = refunds.get("data") or []
            if isinstance(data, list) and data:
                for r in data:
                    if not isinstance(r, dict):
                        continue
                    rid = r.get("id")
                    if not isinstance(rid, str) or not rid.startswith("re_"):
                        continue
                    amt = int(r.get("amount") or 0)
                    cur = (r.get("currency") or charge_obj.get("currency") or "usd").upper()
                    refunds_to_log.append((rid, amt, cur, ch_id if isinstance(ch_id, str) else None, charge_obj))
            else:
                # Shallow charge without refunds list - skip (refund.created will cover)
                return

        tenant_row = db.query(Tenant).filter(Tenant.id == tenant_id).first()
        webhook_charge_allowlist: Optional[Set[str]] = None
        if tenant_row and (settings.STRIPE_SECRET_KEY or "").strip():
            tc = (tenant_row.stripe_customer_id or "").strip()
            ts = (tenant_row.stripe_subscription_id or "").strip()
            if tc.startswith("cus_") and ts.startswith("sub_"):
                try:
                    import stripe as stripe_mod

                    stripe_mod.api_key = settings.STRIPE_SECRET_KEY
                    webhook_charge_allowlist = charge_allowlist_for_subscription_invoices(
                        stripe_mod, tc, ts
                    )
                except Exception:
                    webhook_charge_allowlist = set()

        any_added = False
        for rid, amount_cents, currency, charge_id, ch_obj in refunds_to_log:
            if webhook_charge_allowlist is not None:
                if not charge_id or charge_id not in webhook_charge_allowlist:
                    continue
            if _dedupe_comment_has_refund_id(db, tenant_id, rid):
                continue
            label = _payment_status_for_refund({"amount": amount_cents}, ch_obj)
            dollars = amount_cents / 100.0
            ch_part = charge_id or "-"
            comment = (
                f"stripe_refund_id:{rid} · Charge {ch_part} · "
                f"Stripe webhook {et} · {currency} {dollars:.2f}"
            )
            row = TenantOrderStatusHistory(
                tenant_id=tenant_id,
                payment_status=label,
                comment=comment,
                admin_user_id=None,
                admin_email="stripe_webhook",
            )
            db.add(row)
            db.flush()
            any_added = True
        if any_added:
            db.commit()
    except Exception as exc:
        logger.warning("sync_refund_order_status_from_stripe_event failed: %s", exc, exc_info=True)
        db.rollback()
    finally:
        db.close()
