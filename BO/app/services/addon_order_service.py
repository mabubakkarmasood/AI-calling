"""Record and list commercial add-on orders (separate from subscription usage_log_orders)."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.addon_order import AddonOrder
from app.models.plan import Addon
from app.models.tenant import Tenant
from app.models.user import User
from app.utils.name_split import split_full_name


def _addon_order_display_no(order_id: UUID) -> str:
    return f"ADD-{str(order_id)[:8].upper()}"


def record_addon_order(
    db: Session,
    *,
    tenant_id: UUID,
    stripe_session_id: str,
    addon: Optional[Addon],
    addon_slug: str,
    credit_amount: int,
    pack_quantity: int,
    amount_cents: Optional[int],
    feature_key: str,
    unit: str,
    occurred_at: Optional[datetime] = None,
    entitlement_id: Optional[UUID] = None,
    stripe_subscription_id: Optional[str] = None,
) -> AddonOrder:
    """Insert one add-on order row; idempotent on stripe_session_id."""
    sid = (stripe_session_id or "").strip()
    existing = (
        db.query(AddonOrder)
        .filter(AddonOrder.stripe_session_id == sid)
        .first()
    )
    if existing:
        return existing

    when = occurred_at or datetime.utcnow()
    name = (addon.name if addon else addon_slug) or addon_slug
    row = AddonOrder(
        tenant_id=tenant_id,
        stripe_session_id=sid[:255],
        addon_slug=(addon_slug or "unknown")[:100],
        addon_name=str(name)[:200],
        feature_key=(feature_key or "unknown")[:80],
        unit=(unit or "units")[:40],
        pack_quantity=max(0, int(pack_quantity)),
        credit_amount=max(0, int(credit_amount)),
        amount_cents=int(amount_cents) if amount_cents is not None else None,
        currency="usd",
        status="paid",
        entitlement_id=entitlement_id,
        stripe_subscription_id=(stripe_subscription_id or "").strip()[:255] or None,
        occurred_at=when,
        created_at=when,
    )
    db.add(row)
    db.flush()
    return row


def _primary_names_by_tenant(db: Session, tenant_ids: List[UUID]) -> Dict[UUID, str]:
    if not tenant_ids:
        return {}
    out: Dict[UUID, str] = {}
    admins = (
        db.query(User)
        .filter(User.tenant_id.in_(tenant_ids), User.role == "admin")
        .order_by(User.tenant_id, User.created_at.asc())
        .all()
    )
    for u in admins:
        out.setdefault(u.tenant_id, u.full_name or "")
    return out


def addon_order_to_admin_row(
    o: AddonOrder,
    tenant: Optional[Tenant],
    primary_name: str,
) -> Dict[str, Any]:
    raw_name = primary_name or (tenant.name if tenant else "") or "-"
    first_name, last_name = split_full_name(raw_name)
    amount_usd = round((o.amount_cents or 0) / 100.0, 2) if o.amount_cents is not None else None
    created_iso = o.occurred_at.isoformat() if o.occurred_at else None
    order_id_display = _addon_order_display_no(o.id)
    label = f"{o.addon_name} (+{o.credit_amount:,} {o.unit})"
    return {
        "id": str(o.id),
        "order_type": "addon",
        "addon_order_id": str(o.id),
        "tenant_id": str(o.tenant_id),
        "order_id": order_id_display,
        "stripe_invoice_id": None,
        "usage_log_order_id": None,
        "invoice_number": None,
        "plan_id": None,
        "name": tenant.name if tenant else raw_name,
        "first_name": first_name,
        "last_name": last_name,
        "subscription_plan": "addon",
        "plan_name": label,
        "addon_slug": o.addon_slug,
        "addon_name": o.addon_name,
        "feature_key": o.feature_key,
        "credit_amount": o.credit_amount,
        "unit": o.unit,
        "price": amount_usd,
        "stripe_customer_id": tenant.stripe_customer_id if tenant else None,
        "stripe_subscription_id": o.stripe_subscription_id,
        "entitlement_id": str(o.entitlement_id) if o.entitlement_id else None,
        "stripe_session_id": o.stripe_session_id,
        "payment_method": "stripe",
        "is_active": True,
        "invoice_status": "paid",
        "payment_status": "Paid",
        "calls_used": 0,
        "calls_limit": 0,
        "docs_used": 0,
        "docs_limit": 0,
        "tokens_used": 0,
        "created_at": created_iso,
    }


def list_addon_orders_for_admin(db: Session) -> List[Dict[str, Any]]:
    rows = db.query(AddonOrder).order_by(AddonOrder.occurred_at.desc()).all()
    if not rows:
        return []
    tenant_ids = list({o.tenant_id for o in rows})
    tenants_by_id = {t.id: t for t in db.query(Tenant).filter(Tenant.id.in_(tenant_ids)).all()}
    primary = _primary_names_by_tenant(db, tenant_ids)
    return [
        addon_order_to_admin_row(o, tenants_by_id.get(o.tenant_id), primary.get(o.tenant_id, ""))
        for o in rows
    ]


def list_addon_orders_for_tenant(db: Session, tenant: Tenant) -> List[Dict[str, Any]]:
    rows = (
        db.query(AddonOrder)
        .filter(AddonOrder.tenant_id == tenant.id)
        .order_by(AddonOrder.occurred_at.desc())
        .all()
    )
    primary = _primary_names_by_tenant(db, [tenant.id]).get(tenant.id, "")
    return [
        addon_order_to_admin_row(o, tenant, primary)
        for o in rows
    ]


def build_addon_order_detail(db: Session, order_id: UUID) -> Optional[Dict[str, Any]]:
    row = db.query(AddonOrder).filter(AddonOrder.id == order_id).first()
    if not row:
        return None
    tenant = db.query(Tenant).filter(Tenant.id == row.tenant_id).first()
    primary = _primary_names_by_tenant(db, [row.tenant_id]).get(row.tenant_id, "")
    first_name, last_name = split_full_name(primary or (tenant.name if tenant else ""))
    amount_usd = round((row.amount_cents or 0) / 100.0, 2) if row.amount_cents is not None else None
    return {
        "order_type": "addon",
        "tenant": {
            "id": str(row.tenant_id),
            "name": tenant.name if tenant else "-",
        },
        "client": {
            "first_name": first_name,
            "last_name": last_name,
            "display_name": (f"{first_name} {last_name}").strip() or (tenant.name if tenant else "-"),
        },
        "order": {
            "id": str(row.id),
            "order_no": _addon_order_display_no(row.id),
            "package_name": row.addon_name,
            "addon_name": row.addon_name,
            "addon_slug": row.addon_slug,
            "feature_key": row.feature_key,
            "pack_quantity": row.pack_quantity,
            "credit_amount": row.credit_amount,
            "unit": row.unit,
            "occurred_at": row.occurred_at.isoformat() if row.occurred_at else None,
            "amount_usd": amount_usd,
            "payment_status": "Paid",
            "stripe_session_id": row.stripe_session_id,
            "status": row.status,
        },
    }
