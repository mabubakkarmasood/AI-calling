"""Tenant-facing billing orders + current usage (reuses admin usage-log data)."""
from __future__ import annotations

from copy import deepcopy
from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.tenant import Tenant
from app.models.usage_log_order import UsageLogOrder
from app.models.user import User
from app.services.usage_log_order_service import (
    entitlement_id_from_snapshot,
    resolve_package_status_for_order,
    thin_rates_from_catalog_snapshot,
)
from app.utils.name_split import split_full_name


def _client_display_for_tenant(db: Session, tenant: Tenant) -> str:
    primary_admin = (
        db.query(User)
        .filter(User.tenant_id == tenant.id, User.role == "admin")
        .order_by(User.created_at.asc())
        .first()
    )
    if primary_admin and (primary_admin.full_name or "").strip():
        return (primary_admin.full_name or "").strip()
    return (tenant.name or "").strip() or "-"


def list_tenant_orders(db: Session, tenant: Tenant) -> Dict[str, Any]:
    """Subscription usage_log_orders + add-on orders for one tenant (newest first)."""
    from app.services.addon_order_service import list_addon_orders_for_tenant, _addon_order_display_no

    orders = (
        db.query(UsageLogOrder)
        .filter(UsageLogOrder.tenant_id == tenant.id)
        .order_by(UsageLogOrder.occurred_at.desc())
        .all()
    )
    client_name = _client_display_for_tenant(db, tenant)
    rows: List[Dict[str, Any]] = []
    for o in orders:
        frozen = o.frozen_plan_snapshot if isinstance(o.frozen_plan_snapshot, dict) else {}
        plan_slug = (frozen.get("plan_slug") or frozen.get("slug") or "").strip()
        package_name = (frozen.get("plan_name") or "").strip() or plan_slug or "-"
        order_no = (o.order_label or "").strip() or (o.stripe_invoice_id or "").strip() or str(o.id)
        amount_usd = round((o.amount_cents or 0) / 100.0, 2) if o.amount_cents is not None else None
        pkg_status = resolve_package_status_for_order(o, tenant.subscription_entitlement_id)
        rows.append(
            {
                "id": str(o.id),
                "order_type": "subscription",
                "order_no": order_no,
                "client_name": client_name,
                "payment_status": "paid",
                "package_name": package_name,
                "package_status": pkg_status,
                "occurred_at": o.occurred_at.isoformat() if o.occurred_at else None,
                "amount_usd": amount_usd,
            }
        )

    for ar in list_addon_orders_for_tenant(db, tenant):
        oid = ar["id"]
        rows.append(
            {
                "id": oid,
                "order_type": "addon",
                "order_no": ar.get("order_id") or _addon_order_display_no(UUID(oid)),
                "client_name": client_name,
                "payment_status": "paid",
                "package_name": ar.get("plan_name") or ar.get("addon_name") or "Add-on",
                "package_status": None,
                "occurred_at": ar.get("created_at"),
                "amount_usd": ar.get("price"),
                "addon_slug": ar.get("addon_slug"),
                "credit_amount": ar.get("credit_amount"),
                "unit": ar.get("unit"),
            }
        )

    rows.sort(key=lambda r: r.get("occurred_at") or "", reverse=True)
    return {"rows": rows, "total": len(rows)}


def build_tenant_addon_order_detail(db: Session, tenant: Tenant, order_id: UUID) -> Dict[str, Any]:
    """Add-on purchase detail for tenant-owned addon_orders row."""
    from app.services.addon_order_service import build_addon_order_detail

    payload = build_addon_order_detail(db, order_id)
    if not payload or payload.get("tenant", {}).get("id") != str(tenant.id):
        return {}
    return payload


def build_tenant_order_detail(db: Session, tenant: Tenant, order_id: UUID) -> Dict[str, Any]:
    """Frozen order detail + usage for one tenant-owned usage_log_order row."""
    from app.api.admin.billing import (
        _reconcile_frozen_snapshot_with_stripe_invoice,
        plan_purchased_usage_for_tenant,
    )

    row = db.query(UsageLogOrder).filter(UsageLogOrder.id == order_id).first()
    if not row or row.tenant_id != tenant.id:
        return {}

    frozen = row.frozen_plan_snapshot if isinstance(row.frozen_plan_snapshot, dict) else {}
    frozen = _reconcile_frozen_snapshot_with_stripe_invoice(
        db,
        row,
        frozen,
        expect_customer_id=(tenant.stripe_customer_id or "").strip() or None,
    )
    order_eid = row.entitlement_id or entitlement_id_from_snapshot(frozen)
    pkg_status = resolve_package_status_for_order(row, tenant.subscription_entitlement_id)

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

    plan_payload = pu["plan"]
    snap = frozen
    package_name = (snap or {}).get("plan_name") or plan_payload.get("name") or tenant.subscription_plan
    list_m = snap.get("list_price_monthly")
    eff_m = snap.get("price_monthly")

    cat_snap = (
        row.feature_module_catalog_snapshot
        if isinstance(getattr(row, "feature_module_catalog_snapshot", None), dict)
        else None
    )
    rates_for_pool: Dict[str, Any] = {}
    if cat_snap:
        from_cat = thin_rates_from_catalog_snapshot(cat_snap)
        if from_cat:
            rates_for_pool = from_cat
    if not rates_for_pool and isinstance(row.feature_rates_snapshot, dict):
        rates_for_pool = dict(row.feature_rates_snapshot)

    monthly_slices: list = []
    term_commitments: list = []
    bpm = int(snap.get("billing_period_months") or 1) if isinstance(snap, dict) else 1
    if bpm > 1 and order_eid:
        from app.services.feature_usage_registry import FeatureUsageRegistry
        from app.services.monthly_usage_buckets import (
            billing_period_months_from_snap,
            enrich_snapshot_feature_limits,
            list_monthly_slices_for_entitlement,
            term_commitment_summary,
        )

        reg = FeatureUsageRegistry(db)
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

    return {
        "client": {
            "first_name": client_first,
            "last_name": client_last,
            "display_name": (f"{client_first} {client_last}").strip() or raw_client_name,
        },
        "order": {
            "id": str(row.id),
            "order_no": row.order_label or row.stripe_invoice_id or str(row.id),
            "package_name": package_name,
            "occurred_at": row.occurred_at.isoformat() if row.occurred_at else None,
            "amount_usd": round((row.amount_cents or 0) / 100.0, 2) if row.amount_cents is not None else None,
            "payment_status": "paid",
            "package_status": pkg_status,
            "ended_at": row.ended_at.isoformat() if row.ended_at else None,
        },
        "pricing_at_purchase": {
            "list_price_monthly": float(list_m) if isinstance(list_m, (int, float)) else None,
            "effective_price_monthly": float(eff_m) if isinstance(eff_m, (int, float)) else None,
            "billing_period_months": snap.get("billing_period_months"),
            "currency": (row.currency or "usd").upper(),
        },
        "plan": plan_payload,
        "purchased": pu["purchased"],
        "current_usage": pu["current_usage"],
        "monthly_slices": monthly_slices,
        "term_commitments": term_commitments,
        "limits_are_monthly": bool(snap.get("limits_are_monthly")) if isinstance(snap, dict) else False,
    }


def build_tenant_current_usage(db: Session, tenant: Tenant) -> Dict[str, Any]:
    """Active package meters for Usage page (same source as admin usage-log tenant detail)."""
    from app.api.admin.billing import plan_purchased_usage_for_tenant

    if tenant.stripe_customer_id and (
        (tenant.subscription_plan or "free") == "free"
        or tenant.subscription_plan_snapshot is None
        or not tenant.stripe_subscription_id
    ):
        try:
            from app.services.stripe_tenant_sync import sync_tenant_plan_from_stripe

            if sync_tenant_plan_from_stripe(db, tenant):
                db.refresh(tenant)
        except Exception:
            pass

    pu = plan_purchased_usage_for_tenant(db, tenant, for_usage_log=True)
    snap = tenant.subscription_plan_snapshot if isinstance(tenant.subscription_plan_snapshot, dict) else {}
    package_name = (snap or {}).get("plan_name") or pu["plan"].get("name") or tenant.subscription_plan

    from app.services.addon_entitlement_usage import build_entitlement_addon_usage_panel

    addon_usage = build_entitlement_addon_usage_panel(
        db, tenant, tenant.subscription_entitlement_id
    )

    return {
        "package_name": package_name,
        "plan_slug": pu["plan"].get("slug") or tenant.subscription_plan,
        "plan": pu["plan"],
        "purchased": pu["purchased"],
        "current_usage": pu["current_usage"],
        "addon_usage": addon_usage,
    }
