"""Admin Payment logs (Payment + Refund) and Transaction history endpoints.

Three list views are exposed:

1. ``GET /admin/payments/payments``
   Stripe ``Invoice.list`` joined to tenants by ``stripe_customer_id``.
   One row per invoice; status maps Stripe ``invoice.status`` plus refund state
   to the customer-friendly labels in the screenshots
   (Paid / UnPaid / Authorized / Refunded / Paid Manually / Cancelled / Cash Refund / Partial Refund).

2. ``GET /admin/payments/refunds``
   Stripe ``Refund.list`` joined to tenants by ``charge.customer``. Each row
   surfaces the refund amount, type (Manual / Automatic / Cash), status, and
   reason so admins can audit money leaving the platform.

3. ``GET /admin/payments/transactions``
   Merges Stripe ``Charge.list`` + ``Refund.list`` with ``tenant_payment_activity_logs``
   (including checkout journey rows) so cancellations, abandons, and webhook-only
   events still appear after the first successful charge. Without Stripe, falls back
   to DB logs excluding checkout-journey noise. Search and status filters apply.

All endpoints support ``search`` (by Order id / customer name) and
``status`` filtering. Stripe lookups are best-effort and return an empty
list with ``stripe_available=false`` when the secret key is missing or the
API call fails.
"""
import hashlib
import logging
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
from datetime import datetime, timezone
from threading import Lock
from typing import Any, Dict, List, Optional, Tuple

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models.admin_user import AdminUser
from app.models.tenant import Tenant
from app.models.tenant_payment_activity_log import TenantPaymentActivityLog
from app.models.user import User
from app.utils.admin_auth import require_permission
from app.utils.name_split import split_full_name

settings = get_settings()
logger = logging.getLogger(__name__)
router = APIRouter()

# Short TTL cache so admin Usage log / Payments do not block the single uvicorn worker
# with hundreds of sequential Stripe API calls on every page load.
_STRIPE_INVOICES_CACHE: Dict[str, Any] = {"expires": 0.0, "payload": None, "sig": ""}
_STRIPE_REFUNDS_CACHE: Dict[str, Any] = {"expires": 0.0, "payload": None}
_STRIPE_MISSING_CUSTOMERS: Dict[str, float] = {}  # customer_id -> skip-until unix time
_STRIPE_CACHE_TTL_SEC = 90
_STRIPE_MISSING_CUSTOMER_TTL_SEC = 3600
_MAX_STRIPE_CUSTOMERS_PER_SYNC = 80
_PER_CUSTOMER_STRIPE_TIMEOUT_SEC = 8


def _stripe_missing_customer_skip_set() -> set:
    now = time.time()
    expired = [cid for cid, until in _STRIPE_MISSING_CUSTOMERS.items() if until <= now]
    for cid in expired:
        _STRIPE_MISSING_CUSTOMERS.pop(cid, None)
    return {cid for cid, until in _STRIPE_MISSING_CUSTOMERS.items() if until > now}


def _mark_stripe_customer_missing(customer_id: str) -> None:
    cid = str(customer_id or "").strip()
    if cid:
        _STRIPE_MISSING_CUSTOMERS[cid] = time.time() + _STRIPE_MISSING_CUSTOMER_TTL_SEC


def _is_stripe_missing_customer_error(exc: Exception) -> bool:
    if getattr(exc, "code", None) == "resource_missing" and getattr(exc, "param", None) == "customer":
        return True
    return "no such customer" in str(exc).lower()


# ---------------------------------------------------------------------------
# Tenant lookup helpers
# ---------------------------------------------------------------------------
def _build_tenant_index(db: Session) -> Dict[str, Dict[str, Any]]:
    """Map ``stripe_customer_id`` -> tenant info for joining Stripe rows."""
    tenants = db.query(Tenant).filter(Tenant.stripe_customer_id.isnot(None)).all()
    if not tenants:
        return {}
    tids = [t.id for t in tenants]
    primary: Dict[Any, str] = {}
    if tids:
        admins = (
            db.query(User)
            .filter(User.tenant_id.in_(tids), User.role == "admin")
            .order_by(User.tenant_id, User.created_at.asc())
            .all()
        )
        for u in admins:
            primary.setdefault(u.tenant_id, u.full_name)

    out: Dict[str, Dict[str, Any]] = {}
    for t in tenants:
        raw_name = primary.get(t.id) or t.name or ""
        first, last = split_full_name(raw_name)
        out[t.stripe_customer_id] = {
            "tenant_id": str(t.id),
            "stripe_subscription_id": t.stripe_subscription_id,
            "name": raw_name or "-",
            "first_name": first,
            "last_name": last,
            "subscription_plan": t.subscription_plan,
        }
    return out


def _order_id_for(tenant: Optional[Dict[str, Any]], fallback: str) -> str:
    """Display order id: prefer Stripe sub id, then tenant id, then Stripe object id."""
    if tenant:
        return tenant.get("stripe_subscription_id") or tenant.get("tenant_id") or fallback
    return fallback


def _to_iso_from_unix(ts: Optional[int]) -> Optional[str]:
    if not ts:
        return None
    try:
        return datetime.fromtimestamp(int(ts), tz=timezone.utc).isoformat()
    except (TypeError, ValueError, OSError):
        return None


# ---------------------------------------------------------------------------
# Stripe helpers
# ---------------------------------------------------------------------------
def _stripe_client():
    """Return Stripe lib with API key set, or None if not configured."""
    if not settings.STRIPE_SECRET_KEY:
        return None
    try:
        import stripe as stripe_lib  # type: ignore
        stripe_lib.api_key = settings.STRIPE_SECRET_KEY
        return stripe_lib
    except Exception as exc:  # pragma: no cover - import / runtime guard
        logger.warning("stripe library unavailable: %s", exc)
        return None


def _stripe_obj_to_dict(obj: Any) -> Dict[str, Any]:
    """Normalise Stripe SDK objects to plain dicts for .get / JSON."""
    if obj is None:
        return {}
    if isinstance(obj, dict):
        return obj
    to_recursive = getattr(obj, "to_dict_recursive", None)
    if callable(to_recursive):
        try:
            return dict(to_recursive())
        except Exception:
            pass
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


def _normalise_invoice_status(
    inv: Dict[str, Any],
    refund_cents_by_charge_id: Optional[Dict[str, int]] = None,
    *,
    include_charge_refund_in_status: bool = True,
) -> str:
    """Map Stripe invoice status (+ optional refund state on charge) to UI labels.

    When ``include_charge_refund_in_status`` is False (e.g. subscription order Transactions tab),
    the invoice row reflects **invoice payment** only (Paid / UnPaid / ...); refund rows carry
    Partial Refund / Refunded separately.
    """
    raw = (inv.get("status") or "").lower()
    paid = bool(inv.get("paid"))
    amount_due = int(inv.get("amount_due") or 0)
    amount_paid = int(inv.get("amount_paid") or 0)
    amount_remaining = int(inv.get("amount_remaining") or 0)
    auto_advance = inv.get("auto_advance")

    if include_charge_refund_in_status:
        # Refund state from expanded charge, or from Refund.list aggregate (last 100 refunds).
        charge = inv.get("charge")
        refunded_cents = 0
        if isinstance(charge, dict):
            refunded_cents = int(charge.get("amount_refunded") or 0)
        else:
            ch_id = charge if isinstance(charge, str) and charge.startswith("ch_") else None
            if ch_id and refund_cents_by_charge_id:
                refunded_cents = int(refund_cents_by_charge_id.get(ch_id, 0))

        if refunded_cents > 0 and amount_paid > 0:
            if refunded_cents >= amount_paid:
                return "Refunded"
            return "Partial Refund"

    if raw == "paid" or paid:
        # Heuristic: invoices created via Stripe Dashboard ("manual") show as Paid Manually.
        if (inv.get("billing_reason") or "") == "manual":
            return "Paid Manually"
        return "Paid"

    if raw == "uncollectible":
        return "Cancelled"
    if raw == "void":
        return "Cancelled"
    if raw == "draft":
        return "UnPaid"
    if raw == "open":
        # Awaiting customer funds (ACH, wallet) or finalization - distinct from a simple open draft.
        if amount_paid <= 0 < amount_remaining and (inv.get("status_transitions") or {}).get("finalized_at"):
            return "Pending"
        if auto_advance is False and amount_remaining > 0:
            return "Authorized"
        return "UnPaid"
    return raw.title() if raw else "UnPaid"


def _build_charge_refund_totals(stripe_lib) -> Dict[str, int]:
    """Sum succeeded Refund amounts per Charge id (Stripe returns last 100 refunds)."""
    now = time.time()
    cached = _STRIPE_REFUNDS_CACHE.get("payload")
    if cached is not None and now < float(_STRIPE_REFUNDS_CACHE.get("expires") or 0):
        return dict(cached)

    out: Dict[str, int] = {}
    try:
        resp = stripe_lib.Refund.list(limit=100, expand=["data.charge"])
        for ref in resp.get("data", []) or []:
            if not isinstance(ref, dict):
                continue
            if (ref.get("status") or "").lower() != "succeeded":
                continue
            amt = int(ref.get("amount") or 0)
            if amt <= 0:
                continue
            ch = ref.get("charge")
            cid = ch if isinstance(ch, str) else (ch.get("id") if isinstance(ch, dict) else None)
            if isinstance(cid, str) and cid.startswith("ch_"):
                out[cid] = out.get(cid, 0) + amt
    except Exception as exc:
        logger.warning("Stripe Refund.list (charge refund totals) failed: %s", exc)

    _STRIPE_REFUNDS_CACHE["payload"] = dict(out)
    _STRIPE_REFUNDS_CACHE["expires"] = now + _STRIPE_CACHE_TTL_SEC
    return out


def collect_invoices_all_tenants(
    stripe_lib,
    customer_ids: List[str],
    *,
    limit: int = 100,
    max_pages: int = 20,
) -> List[Dict[str, Any]]:
    """Paginate Invoice.list per customer (no expand); customers run in parallel for speed."""
    skip = _stripe_missing_customer_skip_set()
    ids = [
        str(c).strip()
        for c in customer_ids
        if str(c).strip() and str(c).strip() not in skip
    ][: _MAX_STRIPE_CUSTOMERS_PER_SYNC]
    sig = hashlib.sha256(
        f"{len(ids)}:{limit}:{max_pages}:{','.join(sorted(ids))}".encode("utf-8")
    ).hexdigest()[:20]
    now = time.time()
    if (
        _STRIPE_INVOICES_CACHE.get("sig") == sig
        and _STRIPE_INVOICES_CACHE.get("payload") is not None
        and now < float(_STRIPE_INVOICES_CACHE.get("expires") or 0)
    ):
        return list(_STRIPE_INVOICES_CACHE["payload"])

    seen: set = set()
    out: List[Dict[str, Any]] = []
    lock = Lock()

    def fetch_one(cid: str) -> None:
        if cid in _stripe_missing_customer_skip_set():
            return
        starting_after: Optional[str] = None
        for _ in range(max_pages):
            kwargs: Dict[str, Any] = {"customer": cid, "limit": limit}
            if starting_after:
                kwargs["starting_after"] = starting_after
            try:
                resp = stripe_lib.Invoice.list(**kwargs)
            except Exception as exc:
                if _is_stripe_missing_customer_error(exc):
                    _mark_stripe_customer_missing(cid)
                break
            chunk = getattr(resp, "data", None)
            if chunk is None and isinstance(resp, dict):
                chunk = resp.get("data") or []
            if not chunk:
                break
            last_id: Optional[str] = None
            for inv_obj in chunk:
                inv = inv_obj if isinstance(inv_obj, dict) else _stripe_obj_to_dict(inv_obj)
                iid = inv.get("id")
                with lock:
                    if iid:
                        if iid in seen:
                            continue
                        seen.add(iid)
                    out.append(inv)
                last_id = inv.get("id")
            if len(chunk) < limit:
                break
            if not last_id:
                break
            starting_after = last_id

    workers = min(6, max(1, len(ids)))
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futures = [ex.submit(fetch_one, cid) for cid in ids]
        for fut in futures:
            try:
                fut.result(timeout=_PER_CUSTOMER_STRIPE_TIMEOUT_SEC)
            except FuturesTimeoutError:
                logger.warning("Stripe Invoice.list timed out for one customer (skipped)")

    _STRIPE_INVOICES_CACHE["payload"] = list(out)
    _STRIPE_INVOICES_CACHE["sig"] = sig
    _STRIPE_INVOICES_CACHE["expires"] = now + _STRIPE_CACHE_TTL_SEC
    return out


def _refund_type_label(refund: Dict[str, Any]) -> str:
    """Stripe Refund.metadata.type wins; otherwise infer from reason."""
    meta = refund.get("metadata") or {}
    if isinstance(meta, dict):
        t = (meta.get("type") or "").strip().lower()
        if t in ("manual", "automatic", "cash"):
            return t.title() + " Refund"
    reason = (refund.get("reason") or "").strip().lower()
    if reason in ("requested_by_customer", "duplicate"):
        return "Manual Refund"
    if reason == "fraudulent":
        return "Automatic Refund"
    return "Manual Refund"


def _refund_status_label(refund: Dict[str, Any]) -> str:
    raw = (refund.get("status") or "").lower()
    if raw == "succeeded":
        return "Success"
    if raw in ("failed", "canceled"):
        return "Failed"
    if raw == "pending":
        return "Pending"
    return raw.title() or "Unknown"


# ---------------------------------------------------------------------------
# Payments endpoint
# ---------------------------------------------------------------------------
PAYMENT_STATUS_OPTIONS = [
    "Paid", "UnPaid", "Pending", "Authorized", "Refunded",
    "Paid Manually", "Cancelled", "Cash Refund", "Partial Refund",
]


@router.get("/payments")
def list_payments(
    status: Optional[str] = Query(None, description="Filter by status label, e.g. Paid"),
    search: Optional[str] = Query(None, description="Order id / name contains"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    admin: AdminUser = Depends(require_permission("billing")),
    db: Session = Depends(get_db),
):
    stripe_lib = _stripe_client()
    tenant_idx = _build_tenant_index(db)

    raw_invoices: List[Dict[str, Any]] = []
    stripe_available = stripe_lib is not None
    refund_by_charge: Dict[str, int] = {}
    if stripe_lib and tenant_idx:
        try:
            refund_by_charge = _build_charge_refund_totals(stripe_lib)
            raw_invoices = collect_invoices_all_tenants(
                stripe_lib,
                list(tenant_idx.keys()),
                limit=40,
                max_pages=1,
            )
        except Exception as exc:
            logger.warning("Stripe invoice collection for payments failed: %s", exc)
            stripe_available = False

    items: List[Dict[str, Any]] = []
    for inv in raw_invoices:
        cust_id = inv.get("customer")
        if isinstance(cust_id, dict):
            cust_id = cust_id.get("id")
        tenant = tenant_idx.get(cust_id) if cust_id else None
        # Skip invoices that don't belong to any platform tenant (e.g. test data outside our DB).
        if not tenant:
            continue

        currency = (inv.get("currency") or "usd").upper()
        # Captured Amount = settled (paid) amount; Total = pre-discount issued amount.
        total_cents = int(inv.get("total") or inv.get("amount_due") or 0)
        captured_cents = int(inv.get("amount_paid") or 0)
        status_label = _normalise_invoice_status(inv, refund_by_charge)
        order_id = _order_id_for(tenant, inv.get("subscription") or inv.get("id") or "")

        items.append({
            "id": inv.get("id"),
            "order_id": order_id,
            "stripe_invoice_id": inv.get("id"),
            "tenant_id": tenant["tenant_id"],
            "name": tenant["name"],
            "first_name": tenant["first_name"],
            "last_name": tenant["last_name"],
            "total_amount": round(total_cents / 100.0, 2),
            "captured_amount": round(captured_cents / 100.0, 2),
            "currency": currency,
            "status": status_label,
            "plugin_name": "Stripe",
            "billing_reason": inv.get("billing_reason"),
            "invoice_number": inv.get("number"),
            "hosted_invoice_url": inv.get("hosted_invoice_url"),
            "date": _to_iso_from_unix(inv.get("created")),
        })

    if status:
        wanted = status.strip().lower()
        items = [r for r in items if r["status"].lower() == wanted]
    if search:
        s = search.strip().lower()
        items = [
            r for r in items
            if s in (r["order_id"] or "").lower()
            or s in (r["name"] or "").lower()
            or s in (r["invoice_number"] or "").lower()
        ]

    items.sort(key=lambda r: r.get("date") or "", reverse=True)
    total = len(items)
    start = (page - 1) * page_size
    paged = items[start:start + page_size]

    return {
        "items": paged,
        "total": total,
        "page": page,
        "page_size": page_size,
        "stripe_available": stripe_available,
        "status_options": PAYMENT_STATUS_OPTIONS,
    }


# ---------------------------------------------------------------------------
# Refunds endpoint
# ---------------------------------------------------------------------------
REFUND_STATUS_OPTIONS = ["Success", "Failed", "Pending"]
REFUND_TYPE_OPTIONS = ["Manual Refund", "Automatic Refund", "Cash Refund"]


@router.get("/refunds")
def list_refunds(
    status: Optional[str] = Query(None),
    refund_type: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    admin: AdminUser = Depends(require_permission("billing")),
    db: Session = Depends(get_db),
):
    stripe_lib = _stripe_client()
    tenant_idx = _build_tenant_index(db)

    raw_refunds: List[Dict[str, Any]] = []
    stripe_available = stripe_lib is not None
    if stripe_lib:
        try:
            ref_resp = stripe_lib.Refund.list(
                limit=100,
                expand=["data.charge"],
            )
            raw_refunds = list(ref_resp.get("data", []) or [])
        except Exception as exc:
            logger.warning("Stripe Refund.list failed: %s", exc)
            stripe_available = False

    items: List[Dict[str, Any]] = []
    for r in raw_refunds:
        charge = r.get("charge")
        cust_id = None
        invoice_id = None
        if isinstance(charge, dict):
            cust_id = charge.get("customer")
            invoice_id = charge.get("invoice")
        elif isinstance(charge, str):
            # Charge wasn't expanded; we still want to show the refund.
            invoice_id = None

        tenant = tenant_idx.get(cust_id) if cust_id else None
        if not tenant:
            # Refund without a tenant link still useful to surface for support.
            tenant = {
                "tenant_id": None,
                "stripe_subscription_id": None,
                "name": "-",
                "first_name": "",
                "last_name": "",
                "subscription_plan": None,
            }

        order_id = _order_id_for(tenant, invoice_id or r.get("id") or "")

        items.append({
            "id": r.get("id"),
            "order_id": order_id,
            "tenant_id": tenant["tenant_id"],
            "name": tenant["name"],
            "first_name": tenant["first_name"],
            "last_name": tenant["last_name"],
            "amount": round(int(r.get("amount") or 0) / 100.0, 2),
            "currency": (r.get("currency") or "usd").upper(),
            "refund_type": _refund_type_label(r),
            "status": _refund_status_label(r),
            "plugin_name": "Stripe",
            "reason": (r.get("reason") or "").replace("_", " ").title() or None,
            "failure_reason": r.get("failure_reason"),
            "stripe_refund_id": r.get("id"),
            "stripe_invoice_id": invoice_id,
            "date": _to_iso_from_unix(r.get("created")),
        })

    if status:
        wanted = status.strip().lower()
        items = [x for x in items if x["status"].lower() == wanted]
    if refund_type:
        rt = refund_type.strip().lower()
        items = [x for x in items if x["refund_type"].lower() == rt]
    if search:
        s = search.strip().lower()
        items = [
            x for x in items
            if s in (x["order_id"] or "").lower()
            or s in (x["name"] or "").lower()
        ]

    items.sort(key=lambda r: r.get("date") or "", reverse=True)
    total = len(items)
    start = (page - 1) * page_size
    paged = items[start:start + page_size]

    return {
        "items": paged,
        "total": total,
        "page": page,
        "page_size": page_size,
        "stripe_available": stripe_available,
        "status_options": REFUND_STATUS_OPTIONS,
        "refund_type_options": REFUND_TYPE_OPTIONS,
    }


# ---------------------------------------------------------------------------
# Transactions - online gateway timeline (Stripe-first, reference UI)
# ---------------------------------------------------------------------------
TRANSACTION_STATUS_OPTIONS = ["Success", "Failed", "Pending"]


def _display_order_num(tenant_id: Any) -> str:
    """Stable 3-digit style id per tenant (matches reference: 211, 210, ...)."""
    h = hashlib.sha256(str(tenant_id).encode("utf-8")).hexdigest()
    return str(100 + int(h[:8], 16) % 899)


def _journey_step(row: TenantPaymentActivityLog) -> str:
    """Pull the frontend journey step name (e.g. 'going_to_stripe') from the saved payload."""
    body = row.request_body
    if not isinstance(body, dict):
        return ""
    step = body.get("step")
    if isinstance(step, str):
        return step.strip().lower()
    return ""


def _classify_transaction(row: TenantPaymentActivityLog) -> Tuple[str, str]:
    """(payment_status, transaction_label) for the transaction history table.

    Same tenant can produce many rows during one purchase - each row maps to a
    distinct lifecycle phase so the table reads like the reference design
    (Created -> Authorized -> Paid / Cancelled / Refunded), not 10 identical rows.
    """
    et = (row.stripe_event_type or "").lower()
    kind = (row.log_kind or "").lower()
    http_path = (row.http_path or "").lower()
    http_status = row.http_status
    err = bool(row.error_message)

    # Stripe-driven outcomes (most accurate when a webhook actually landed)
    if et == "checkout.session.completed":
        body = row.request_body if isinstance(row.request_body, dict) else {}
        obj = ((body.get("data") or {}).get("object")) or {}
        if isinstance(obj, dict):
            ps = (obj.get("payment_status") or "").strip().lower()
            if ps in ("paid", "no_payment_required"):
                return "Success", "Paid"
            if ps == "unpaid":
                return "Pending", "Authorized"
        return "Pending", "Authorized"

    if et in ("invoice.payment_succeeded", "charge.succeeded", "payment_intent.succeeded",
              "checkout.session.async_payment_succeeded"):
        return "Success", "Paid"
    if et == "charge.refunded":
        return "Success", "Refunded"
    if et in ("invoice.payment_failed", "charge.failed", "payment_intent.payment_failed",
              "checkout.session.async_payment_failed", "setup_intent.setup_failed"):
        return "Failed", "Authorized"
    if et in ("invoice.payment_action_required", "payment_intent.requires_action"):
        return "Failed", "Authorized"
    if et == "checkout.session.expired":
        return "Failed", "Cancelled"
    if et in ("customer.subscription.deleted",):
        return "Success", "Cancelled"
    if et in ("customer.subscription.paused",):
        return "Success", "Paused"
    if et in ("customer.subscription.resumed",):
        return "Success", "Created"

    # Local checkout journey rows (each step on the frontend is a row)
    if kind == "checkout_journey":
        step = _journey_step(row)
        if step in ("checkout_opened", "billing_period_changed", "promo_applied", "promo_invalid"):
            return "Success", "Created"
        if step in ("going_to_stripe", "subscribe_started", "subscribe_requires_action"):
            return "Success", "Authorized"
        if step == "stripe_returned_success":
            # Success URL hit only - payment may still be open/unpaid until verify or webhooks.
            return "Pending", "Authorized"
        if step == "stripe_returned_cancel":
            return "Failed", "Cancelled"
        if step == "subscribe_failed":
            return "Failed", "Authorized"
        return "Success", "Created"

    # Billing API rows (subscribe / portal / setup-intent / validate-promo / etc.)
    if kind == "billing_api":
        is_err = err or (http_status is not None and http_status >= 400)
        if "/subscribe" in http_path:
            return ("Failed", "Authorized") if is_err else ("Success", "Paid")
        if "/create-checkout" in http_path or "/create-addon-checkout" in http_path:
            return ("Failed", "Authorized") if is_err else ("Success", "Authorized")
        if "/setup-intent" in http_path:
            return ("Failed", "Authorized") if is_err else ("Success", "Authorized")
        if "/portal" in http_path:
            return ("Failed", "Created") if is_err else ("Success", "Created")
        if "/validate-promo" in http_path:
            return ("Failed", "Created") if is_err else ("Success", "Created")
        if "/auto-renewal" in http_path:
            return ("Failed", "Created") if is_err else ("Success", "Created")
        return ("Failed", "Authorized") if is_err else ("Success", "Created")

    # Fallback
    if err or (http_status is not None and http_status >= 400):
        return "Failed", "Created"
    return "Success", "Created"


def _amount_dollars_from_log(row: TenantPaymentActivityLog) -> Optional[float]:
    """Best-effort dollar amount for a row.

    Looks first at Stripe webhook payloads (cents under
    ``data.object.amount_*``), then at billing API request/response bodies
    that carry an explicit dollar/cents field, then at frontend journey rows
    that include a list/effective price for the cart.
    """
    body = row.request_body if isinstance(row.request_body, dict) else None
    resp = row.response_body if isinstance(row.response_body, dict) else None

    # 1. Stripe webhook event: data.object.amount_* in cents
    if body:
        obj = ((body.get("data") or {}).get("object")) or {}
        if isinstance(obj, dict):
            for k in ("amount_paid", "amount_received", "amount_total", "amount_captured",
                      "amount_refunded", "amount", "amount_due"):
                v = obj.get(k)
                try:
                    if v is not None:
                        return round(float(v) / 100.0, 2)
                except (TypeError, ValueError):
                    continue

    # 2. Local billing API row: amount in dollars often surfaced in payload
    for src in (body, resp):
        if not src:
            continue
        for k in ("amount", "amount_total", "list_price_monthly",
                  "price_monthly_effective", "price"):
            v = src.get(k)
            try:
                if v is not None:
                    return round(float(v), 2)
            except (TypeError, ValueError):
                continue

    return None


def _transactions_from_stripe(db: Session) -> Tuple[List[Dict[str, Any]], bool]:
    """Build online transaction rows from Stripe Charge + Refund APIs (reference UI)."""
    stripe_lib = _stripe_client()
    if not stripe_lib:
        return [], False
    tenant_idx = _build_tenant_index(db)
    if not tenant_idx:
        return [], True

    items: List[Dict[str, Any]] = []

    def _tid_for_customer(cust_id: Optional[str]) -> Optional[Dict[str, Any]]:
        if not cust_id:
            return None
        return tenant_idx.get(cust_id)

    try:
        ch_resp = stripe_lib.Charge.list(limit=100, expand=["data.customer"])
        ch_data = getattr(ch_resp, "data", None) or (ch_resp.get("data") if isinstance(ch_resp, dict) else None) or []
        for ch in ch_data:
            cust = ch.get("customer")
            if isinstance(cust, dict):
                cust = cust.get("id")
            tinfo = _tid_for_customer(cust if isinstance(cust, str) else None)
            if not tinfo:
                continue
            tid = tinfo["tenant_id"]
            order_display = _display_order_num(tid)
            raw_order = tinfo.get("stripe_subscription_id") or tid
            ch_id = ch.get("id")
            amt = int(ch.get("amount") or 0)
            cap = int(ch.get("amount_captured") or 0)
            ref = int(ch.get("amount_refunded") or 0)
            st = (ch.get("status") or "").lower()
            created = ch.get("created")
            iso = _to_iso_from_unix(created)
            name = tinfo.get("name") or "-"
            fn, ln = split_full_name(name)

            if st == "failed":
                fail = (ch.get("failure_message") or ch.get("failure_code") or "Charge failed").strip()
                items.append({
                    "id": f"stripe_charge:{ch_id}",
                    "order_id": order_display,
                    "order_id_raw": raw_order,
                    "tenant_id": tid,
                    "name": name,
                    "first_name": fn,
                    "last_name": ln,
                    "payment_status": "Failed",
                    "amount": round(amt / 100.0, 2) if amt else None,
                    "transaction": "Authorized",
                    "stripe_event_type": "charge.failed",
                    "log_kind": "stripe_api",
                    "http_path": None,
                    "http_status": None,
                    "summary": None,
                    "audience_title": None,
                    "audience_description": None,
                    "error_message": fail,
                    "created_at": iso,
                })
                continue

            if st == "pending":
                items.append({
                    "id": f"stripe_charge:{ch_id}:pending",
                    "order_id": order_display,
                    "order_id_raw": raw_order,
                    "tenant_id": tid,
                    "name": name,
                    "first_name": fn,
                    "last_name": ln,
                    "payment_status": "Pending",
                    "amount": round(amt / 100.0, 2) if amt else None,
                    "transaction": "Authorized",
                    "stripe_event_type": "charge.pending",
                    "log_kind": "stripe_api",
                    "http_path": None,
                    "http_status": None,
                    "summary": None,
                    "audience_title": None,
                    "audience_description": None,
                    "error_message": None,
                    "created_at": iso,
                })
                continue

            if st == "succeeded":
                # Reference: optional "Created" row when auth amount differs from captured (e.g. $10 vs $114).
                if amt > 0 and cap > 0 and amt > cap:
                    items.append({
                        "id": f"stripe_charge:{ch_id}:created",
                        "order_id": order_display,
                        "order_id_raw": raw_order,
                        "tenant_id": tid,
                        "name": name,
                        "first_name": fn,
                        "last_name": ln,
                        "payment_status": "Success",
                        "amount": round(amt / 100.0, 2),
                        "transaction": "Created",
                        "stripe_event_type": "charge.succeeded",
                        "log_kind": "stripe_api",
                        "http_path": None,
                        "http_status": None,
                        "summary": None,
                        "audience_title": None,
                        "audience_description": None,
                        "error_message": None,
                        "created_at": iso,
                    })
                pay_amt = cap if cap else amt
                items.append({
                    "id": f"stripe_charge:{ch_id}:paid",
                    "order_id": order_display,
                    "order_id_raw": raw_order,
                    "tenant_id": tid,
                    "name": name,
                    "first_name": fn,
                    "last_name": ln,
                    "payment_status": "Success",
                    "amount": round(pay_amt / 100.0, 2) if pay_amt else None,
                    "transaction": "Paid",
                    "stripe_event_type": "charge.succeeded",
                    "log_kind": "stripe_api",
                    "http_path": None,
                    "http_status": None,
                    "summary": None,
                    "audience_title": None,
                    "audience_description": None,
                    "error_message": None,
                    "created_at": iso,
                })
                # Refund rows come from Refund.list below (avoids double-counting).
                continue

    except Exception as exc:
        logger.warning("Stripe Charge.list for transactions failed: %s", exc)
        return [], False

    try:
        rf_resp = stripe_lib.Refund.list(limit=100, expand=["data.charge", "data.charge.customer"])
        rf_data = getattr(rf_resp, "data", None) or (rf_resp.get("data") if isinstance(rf_resp, dict) else None) or []
        for ref in rf_data:
            ch = ref.get("charge")
            cust = None
            ch_amt = 0
            if isinstance(ch, dict):
                cust = ch.get("customer")
                if isinstance(cust, dict):
                    cust = cust.get("id")
                ch_amt = int(ch.get("amount") or 0)
            tinfo = _tid_for_customer(cust if isinstance(cust, str) else None)
            order_display = "N/A"
            raw_order = "N/A"
            tid: Optional[str] = None
            name = "-"
            if tinfo:
                tid = tinfo["tenant_id"]
                order_display = _display_order_num(tid)
                raw_order = tinfo.get("stripe_subscription_id") or tid
                name = tinfo.get("name") or "-"
            fn, ln = split_full_name(name)
            ref_amt = int(ref.get("amount") or 0)
            reason = (ref.get("reason") or "").lower()
            if reason in ("fraudulent", "duplicate"):
                txn_label = "Automatic Refund"
            elif ref_amt > 0 and ch_amt > 0 and ref_amt < ch_amt:
                txn_label = "Partial Refund"
            elif ref_amt > 0 and ch_amt > 0 and ref_amt >= ch_amt:
                txn_label = "Refunded"
            else:
                txn_label = "Partial Refund" if ref_amt > 0 else "Refunded"
            st_ref = (ref.get("status") or "").lower()
            pay_stat = "Success" if st_ref == "succeeded" else "Failed"
            fail = ref.get("failure_reason") or ref.get("failure_balance_transaction")
            iso = _to_iso_from_unix(ref.get("created"))
            items.append({
                "id": f"stripe_refund:{ref.get('id')}",
                "order_id": order_display,
                "order_id_raw": raw_order,
                "tenant_id": tid,
                "name": name,
                "first_name": fn,
                "last_name": ln,
                "payment_status": pay_stat,
                "amount": round(ref_amt / 100.0, 2) if ref_amt else None,
                "transaction": txn_label,
                "stripe_event_type": "refund.created",
                "log_kind": "stripe_api",
                "http_path": None,
                "http_status": None,
                "summary": None,
                "audience_title": None,
                "audience_description": None,
                "error_message": str(fail).strip() if fail and pay_stat == "Failed" else None,
                "created_at": iso,
            })
    except Exception as exc:
        logger.warning("Stripe Refund.list for transactions failed: %s", exc)

    items.sort(key=lambda r: r.get("created_at") or "", reverse=True)
    return items, True


def _transaction_items_from_db(db: Session, *, include_checkout_journey: bool) -> List[Dict[str, Any]]:
    """Map ``tenant_payment_activity_logs`` rows to the admin transactions table shape."""
    q = db.query(TenantPaymentActivityLog)
    if not include_checkout_journey:
        q = q.filter(TenantPaymentActivityLog.log_kind != "checkout_journey")
    rows = q.order_by(TenantPaymentActivityLog.created_at.desc()).limit(2000).all()
    tenant_ids = {r.tenant_id for r in rows if r.tenant_id is not None}
    tenants: Dict[Any, Tenant] = {}
    primary: Dict[Any, str] = {}
    if tenant_ids:
        for t in db.query(Tenant).filter(Tenant.id.in_(tenant_ids)).all():
            tenants[t.id] = t
        for u in (
            db.query(User)
            .filter(User.tenant_id.in_(tenant_ids), User.role == "admin")
            .order_by(User.tenant_id, User.created_at.asc())
            .all()
        ):
            primary.setdefault(u.tenant_id, u.full_name)

    items: List[Dict[str, Any]] = []
    for r in rows:
        t = tenants.get(r.tenant_id) if r.tenant_id else None
        tid = str(t.id) if t else None
        order_display = _display_order_num(tid) if tid else "N/A"
        raw_order = (t.stripe_subscription_id if t and t.stripe_subscription_id else tid) or "N/A"
        raw_name = primary.get(t.id) if t else None
        if not raw_name and t:
            raw_name = t.name
        first, last = split_full_name(raw_name or "")
        ps, txn_label = _classify_transaction(r)
        amount = _amount_dollars_from_log(r)
        items.append({
            "id": str(r.id),
            "order_id": order_display,
            "order_id_raw": raw_order,
            "tenant_id": tid,
            "name": raw_name or "-",
            "first_name": first,
            "last_name": last,
            "payment_status": ps,
            "amount": amount,
            "transaction": txn_label,
            "stripe_event_type": r.stripe_event_type,
            "log_kind": r.log_kind,
            "http_path": r.http_path,
            "http_status": r.http_status,
            "summary": r.summary,
            "audience_title": r.audience_title,
            "audience_description": r.audience_description,
            "error_message": r.error_message,
            "created_at": r.created_at.isoformat() + "Z" if r.created_at else None,
        })
    return items


def _charge_customer_id(ch: Any) -> Optional[str]:
    """Resolve Stripe customer id from a Charge object or id string."""
    if ch is None:
        return None
    if isinstance(ch, str):
        return ch if ch.startswith("cus_") else None
    if isinstance(ch, dict):
        c = ch.get("customer")
        if isinstance(c, str) and c.startswith("cus_"):
            return c
        if isinstance(c, dict):
            cid = c.get("id")
            if isinstance(cid, str) and cid.startswith("cus_"):
                return cid
    return None


def subscription_order_transactions_for_tenant(
    tenant: Tenant,
    *,
    order_display_id: str,
    limit_invoices: int = 60,
    only_stripe_invoice_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Normalised Stripe rows for admin subscription/order detail -> **Transactions** tab.

    Returns invoice rows (one per billing invoice) plus refund rows (one per Refund object)
    for this Stripe customer. Invoices are filtered to ``tenant.stripe_subscription_id`` when
    set. Refunds are only included when their charge id appears on one of those listed invoices,
    so unrelated customer refunds (e.g. from a prior subscription) do not appear here.

    When ``only_stripe_invoice_id`` is set (``in_...``), return only that invoice and its refunds
    (admin viewing one order row).
    """
    stripe_lib = _stripe_client()
    cid = (tenant.stripe_customer_id or "").strip()
    rows: List[Dict[str, Any]] = []
    if not cid.startswith("cus_"):
        return {
            "stripe_available": bool(stripe_lib),
            "error": None if stripe_lib else "Tenant has no Stripe customer id",
            "rows": [],
        }
    if not stripe_lib:
        return {"stripe_available": False, "error": "Stripe not configured", "rows": []}

    sub_raw = (tenant.stripe_subscription_id or "").strip()
    sub_filter = sub_raw if sub_raw.startswith("sub_") else None

    try:
        refund_by_charge = _build_charge_refund_totals(stripe_lib)
        only_inv = (only_stripe_invoice_id or "").strip()
        if only_inv.startswith("in_"):
            inv_obj = stripe_lib.Invoice.retrieve(only_inv, expand=["charge"])
            inv0 = _stripe_obj_to_dict(inv_obj)
            c0 = inv0.get("customer")
            if isinstance(c0, dict):
                c0 = c0.get("id")
            if c0 != cid:
                return {
                    "stripe_available": True,
                    "error": "Invoice does not belong to this tenant's Stripe customer",
                    "rows": [],
                }
            inv_data = [inv0]
        else:
            inv_params: Dict[str, Any] = {
                "customer": cid,
                "limit": max(1, min(limit_invoices, 100)),
                "expand": ["data.charge"],
            }
            if sub_filter:
                inv_params["subscription"] = sub_filter
            inv_resp = stripe_lib.Invoice.list(**inv_params)
            inv_data = getattr(inv_resp, "data", None) or (inv_resp.get("data") if isinstance(inv_resp, dict) else None) or []

        charge_ids_from_invoices: set[str] = set()

        for inv_obj in inv_data:
            inv = _stripe_obj_to_dict(inv_obj)
            created = int(inv.get("created") or 0)
            inv_id = inv.get("id")
            ch_raw = inv.get("charge")
            ch_dict: Dict[str, Any] = {}
            if isinstance(ch_raw, dict):
                ch_dict = ch_raw
            elif isinstance(ch_raw, str) and ch_raw.startswith("ch_"):
                try:
                    ch_dict = _stripe_obj_to_dict(stripe_lib.Charge.retrieve(ch_raw))
                except Exception:
                    ch_dict = {"id": ch_raw}

            ch_id = ch_dict.get("id") if ch_dict.get("id") else (ch_raw if isinstance(ch_raw, str) else None)
            if isinstance(ch_id, str) and ch_id.startswith("ch_"):
                charge_ids_from_invoices.add(ch_id)
            pi_id = inv.get("payment_intent")
            if isinstance(pi_id, dict):
                pi_id = pi_id.get("id")
            if not pi_id and ch_dict:
                pi_raw = ch_dict.get("payment_intent")
                if isinstance(pi_raw, str):
                    pi_id = pi_raw
                elif isinstance(pi_raw, dict):
                    pi_id = pi_raw.get("id")

            sub_id = inv.get("subscription")
            if isinstance(sub_id, dict):
                sub_id = sub_id.get("id")

            amount_paid = int(inv.get("amount_paid") or 0)
            curr = (inv.get("currency") or "usd").upper()
            pay_label = _normalise_invoice_status(inv, refund_by_charge, include_charge_refund_in_status=False)

            bt = ch_dict.get("balance_transaction")
            bt_id = bt if isinstance(bt, str) else (bt.get("id") if isinstance(bt, dict) else None)

            rows.append(
                {
                    "kind": "invoice",
                    "transaction_type": "Invoice",
                    "order_id": order_display_id,
                    "amount": round(amount_paid / 100.0, 2),
                    "currency": curr,
                    "order_placed_at": _to_iso_from_unix(created),
                    "transaction_id": inv_id,
                    "transaction_date": _to_iso_from_unix(created),
                    "status": pay_label,
                    "stripe": {
                        "customer_id": cid,
                        "subscription_id": sub_id if isinstance(sub_id, str) else None,
                        "invoice_id": inv_id,
                        "charge_id": ch_id if isinstance(ch_id, str) else None,
                        "payment_intent_id": pi_id if isinstance(pi_id, str) else None,
                        "refund_id": None,
                        "balance_transaction_id": bt_id,
                        "receipt_url": ch_dict.get("receipt_url"),
                        "hosted_invoice_url": inv.get("hosted_invoice_url"),
                    },
                    "_sort_ts": created,
                }
            )

        if charge_ids_from_invoices:
            rf_resp = stripe_lib.Refund.list(limit=100, expand=["data.charge"])
            rf_data = getattr(rf_resp, "data", None) or (rf_resp.get("data") if isinstance(rf_resp, dict) else None) or []
        else:
            rf_data = []
        for ref_obj in rf_data:
            rd = _stripe_obj_to_dict(ref_obj)
            ch = rd.get("charge")
            chd = _stripe_obj_to_dict(ch) if isinstance(ch, dict) else {}
            if not chd and isinstance(ch, str) and ch.startswith("ch_"):
                try:
                    chd = _stripe_obj_to_dict(stripe_lib.Charge.retrieve(ch))
                except Exception:
                    chd = {"id": ch}

            cust = _charge_customer_id(ch if isinstance(ch, dict) else chd)
            if cust != cid:
                continue

            ref_id = rd.get("id")
            if not isinstance(ref_id, str):
                continue
            ref_amt = int(rd.get("amount") or 0)
            ch_amt = int(chd.get("amount") or 0) if chd else 0
            st_ref = (rd.get("status") or "").lower()
            created_r = int(rd.get("created") or 0)

            inv_on_ch = chd.get("invoice")
            inv_id_from_ch = inv_on_ch if isinstance(inv_on_ch, str) else (
                inv_on_ch.get("id") if isinstance(inv_on_ch, dict) else None
            )
            pi_on_ch = chd.get("payment_intent")
            pi_from_ch = pi_on_ch if isinstance(pi_on_ch, str) else (
                pi_on_ch.get("id") if isinstance(pi_on_ch, dict) else None
            )
            ch_id = chd.get("id") if isinstance(chd.get("id"), str) else (ch if isinstance(ch, str) else None)
            if not isinstance(ch_id, str) or ch_id not in charge_ids_from_invoices:
                continue
            bt = chd.get("balance_transaction")
            bt_id = bt if isinstance(bt, str) else (bt.get("id") if isinstance(bt, dict) else None)

            if st_ref == "succeeded":
                if ref_amt > 0 and ch_amt > 0 and ref_amt < ch_amt:
                    pay_status = "Partial Refund"
                    txn_type = "Partial refund"
                else:
                    pay_status = "Refunded"
                    txn_type = "Refund"
            else:
                pay_status = "Failed"
                txn_type = "Refund (failed)"

            rows.append(
                {
                    "kind": "refund",
                    "transaction_type": txn_type,
                    "order_id": order_display_id,
                    "amount": round(ref_amt / 100.0, 2) if ref_amt else 0.0,
                    "currency": (rd.get("currency") or chd.get("currency") or "usd").upper(),
                    "order_placed_at": _to_iso_from_unix(created_r),
                    "transaction_id": ref_id,
                    "transaction_date": _to_iso_from_unix(created_r),
                    "status": pay_status,
                    "stripe": {
                        "customer_id": cid,
                        "subscription_id": None,
                        "invoice_id": inv_id_from_ch,
                        "charge_id": ch_id if isinstance(ch_id, str) else None,
                        "payment_intent_id": pi_from_ch if isinstance(pi_from_ch, str) else None,
                        "refund_id": ref_id,
                        "balance_transaction_id": bt_id,
                        "failure_reason": rd.get("failure_reason"),
                        "receipt_url": chd.get("receipt_url"),
                        "hosted_invoice_url": None,
                    },
                    "_sort_ts": created_r,
                }
            )

        rows.sort(key=lambda r: int(r.get("_sort_ts") or 0), reverse=True)
        for r in rows:
            r.pop("_sort_ts", None)

        return {"stripe_available": True, "error": None, "rows": rows}
    except Exception as exc:
        logger.warning("subscription_order_transactions_for_tenant: %s", exc)
        return {"stripe_available": True, "error": str(exc)[:800], "rows": []}


def _transactions_merged(db: Session) -> Tuple[List[Dict[str, Any]], str]:
    """Stripe Charge/Refund timeline plus DB webhook + checkout journey rows.

    Previously, any non-empty Charge.list replaced the DB entirely, so cancellations,
    checkout abandon/cancel steps, and pending-session webhooks never appeared when
    the account had at least one successful charge.
    """
    stripe_lib = _stripe_client()
    if not stripe_lib:
        return _transaction_items_from_db(db, include_checkout_journey=False), "database"

    stripe_items, _ok = _transactions_from_stripe(db)
    db_items = _transaction_items_from_db(db, include_checkout_journey=True)
    merged = stripe_items + db_items
    merged.sort(key=lambda x: x.get("created_at") or "", reverse=True)
    if len(merged) > 2500:
        merged = merged[:2500]
    return merged, "stripe+database"


@router.get("/transactions")
def list_transactions(
    status: Optional[str] = Query(None, description="Success | Failed | Pending | All"),
    search: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    admin: AdminUser = Depends(require_permission("billing")),
    db: Session = Depends(get_db),
):
    items, data_source = _transactions_merged(db)

    if status and status.lower() != "all":
        wanted = status.strip().lower()
        items = [x for x in items if x["payment_status"].lower() == wanted]
    if search:
        s = search.strip().lower()
        items = [
            x for x in items
            if s in (x["order_id"] or "").lower()
            or s in (str(x.get("order_id_raw") or "")).lower()
            or s in (x["name"] or "").lower()
            or s in (x.get("stripe_event_type") or "").lower()
        ]

    total = len(items)
    start = (page - 1) * page_size
    paged = items[start:start + page_size]

    return {
        "items": paged,
        "total": total,
        "page": page,
        "page_size": page_size,
        "status_options": TRANSACTION_STATUS_OPTIONS,
        "source": data_source,
    }


# ---------------------------------------------------------------------------
# Single-row detail (eye icon - failed rows, or Stripe charge/refund id)
# ---------------------------------------------------------------------------
@router.get("/transactions/{log_id}")
def transaction_detail(
    log_id: str,
    admin: AdminUser = Depends(require_permission("billing")),
    db: Session = Depends(get_db),
):
    stripe_lib = _stripe_client()

    if log_id.startswith("stripe_charge:"):
        if not stripe_lib:
            raise HTTPException(status_code=503, detail="Stripe not configured")
        rest = log_id[len("stripe_charge:") :]
        cid: str
        suffix: str
        if ":" in rest:
            cid, suffix = rest.rsplit(":", 1)
            if suffix not in ("created", "paid", "pending"):
                cid, suffix = rest, ""
        else:
            cid, suffix = rest, ""
        try:
            ch = stripe_lib.Charge.retrieve(cid)
        except Exception as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        chd = _stripe_obj_to_dict(ch)
        fail = (chd.get("failure_message") or chd.get("failure_code") or "").strip()
        st = (chd.get("status") or "").lower()
        ps = "Failed" if st == "failed" else "Success"
        if suffix == "created":
            txn = "Created"
        elif suffix == "paid":
            txn = "Paid"
        elif suffix == "pending" or st == "pending":
            txn = "Authorized"
        elif st == "failed":
            txn = "Authorized"
        else:
            txn = "Paid"
        amt = int(chd.get("amount") or 0)
        cap = int(chd.get("amount_captured") or 0)
        pay_amt = amt if suffix == "created" else (cap if cap else amt)
        return {
            "id": log_id,
            "tenant_id": None,
            "payment_status": ps,
            "transaction": txn,
            "stripe_event_type": "charge",
            "stripe_event_id": cid,
            "log_kind": "stripe_api",
            "http_path": None,
            "http_status": None,
            "summary": chd.get("description"),
            "audience_title": None,
            "audience_description": None,
            "error_message": fail or None,
            "request_body": chd,
            "response_body": None,
            "amount": round(pay_amt / 100.0, 2) if pay_amt else None,
            "created_at": _to_iso_from_unix(chd.get("created")),
        }

    if log_id.startswith("stripe_refund:"):
        if not stripe_lib:
            raise HTTPException(status_code=503, detail="Stripe not configured")
        rid = log_id.split("stripe_refund:", 1)[1]
        try:
            ref = stripe_lib.Refund.retrieve(rid, expand=["charge"])
        except Exception as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        refd = _stripe_obj_to_dict(ref)
        st_ref = (refd.get("status") or "").lower()
        ps = "Success" if st_ref == "succeeded" else "Failed"
        reason = (refd.get("reason") or "").lower()
        ch = _stripe_obj_to_dict(refd.get("charge"))
        ch_amt = int(ch.get("amount") or 0) if ch else 0
        ref_amt = int(refd.get("amount") or 0)
        if reason in ("fraudulent", "duplicate"):
            txn = "Automatic Refund"
        elif ref_amt > 0 and ch_amt > 0 and ref_amt < ch_amt:
            txn = "Partial Refund"
        elif ref_amt > 0 and ch_amt > 0 and ref_amt >= ch_amt:
            txn = "Refunded"
        else:
            txn = "Partial Refund" if ref_amt > 0 else "Refunded"
        fail = refd.get("failure_reason")
        return {
            "id": log_id,
            "tenant_id": None,
            "payment_status": ps,
            "transaction": txn,
            "stripe_event_type": "refund",
            "stripe_event_id": rid,
            "log_kind": "stripe_api",
            "http_path": None,
            "http_status": None,
            "summary": refd.get("description"),
            "audience_title": None,
            "audience_description": None,
            "error_message": str(fail).strip() if fail and ps == "Failed" else None,
            "request_body": refd,
            "response_body": None,
            "amount": round(ref_amt / 100.0, 2) if ref_amt else None,
            "created_at": _to_iso_from_unix(refd.get("created")),
        }

    try:
        from uuid import UUID as _UUID
        row = db.query(TenantPaymentActivityLog).filter(TenantPaymentActivityLog.id == _UUID(log_id)).first()
    except Exception:
        row = None
    if not row:
        raise HTTPException(status_code=404, detail="Transaction not found")
    ps, txn_label = _classify_transaction(row)
    return {
        "id": str(row.id),
        "tenant_id": str(row.tenant_id) if row.tenant_id else None,
        "payment_status": ps,
        "transaction": txn_label,
        "stripe_event_type": row.stripe_event_type,
        "stripe_event_id": row.stripe_event_id,
        "log_kind": row.log_kind,
        "http_path": row.http_path,
        "http_status": row.http_status,
        "summary": row.summary,
        "audience_title": row.audience_title,
        "audience_description": row.audience_description,
        "error_message": row.error_message,
        "request_body": row.request_body,
        "response_body": row.response_body,
        "amount": _amount_dollars_from_log(row),
        "created_at": row.created_at.isoformat() + "Z" if row.created_at else None,
    }
