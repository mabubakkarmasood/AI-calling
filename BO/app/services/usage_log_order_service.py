"""Record frozen plan + catalog feature rates per commercial event (Usage log / refunds prep)."""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID

USAGE_LOG_STATUS_ACTIVE = "active"
USAGE_LOG_STATUS_SUSPENDED = "suspended"

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.feature_module_property import FeatureModuleProperty
from app.models.tenant import Tenant
from app.models.usage_log_order import UsageLogOrder

logger = logging.getLogger(__name__)


def build_feature_rates_snapshot(db: Session) -> Dict[str, Any]:
    """Freeze admin Feature module prices/units at purchase time (catalog row copy)."""
    rows = db.query(FeatureModuleProperty).filter(FeatureModuleProperty.is_active == True).all()
    out: Dict[str, Any] = {}
    for r in rows:
        fk = (r.feature_key or "").strip()
        if not fk:
            continue
        out[fk] = {
            "price_unit": (r.price_unit or "flat").strip(),
            "base_price_usd": float(r.base_price_usd or 0),
            "individual_price_usd": float(r.individual_price_usd or 0),
        }
    return out


def build_feature_module_catalog_snapshot(db: Session) -> Dict[str, Any]:
    """
    Additive full copy of each active FeatureModuleProperty row at purchase time.
    Stored alongside feature_rates_snapshot; UI/API prefer this for catalog truth when present.
    """
    rows = db.query(FeatureModuleProperty).filter(FeatureModuleProperty.is_active == True).all()
    features: Dict[str, Any] = {}
    for r in rows:
        fk = (r.feature_key or "").strip()
        if not fk:
            continue
        features[fk] = {
            "id": str(r.id),
            "feature_key": fk,
            "category": (r.category or "").strip(),
            "label": (r.label or "").strip(),
            "description": r.description,
            "price_unit": (r.price_unit or "flat").strip(),
            "base_price_usd": float(r.base_price_usd or 0),
            "individual_price_usd": float(r.individual_price_usd or 0),
            "data_limit_default": r.data_limit_default,
            "data_limit_unit": r.data_limit_unit,
            "extra_metadata": r.extra_metadata if r.extra_metadata is None or isinstance(r.extra_metadata, (dict, list)) else None,
            "sort_order": int(r.sort_order or 0),
            "is_active": bool(r.is_active),
            "created_at": r.created_at.isoformat() if r.created_at else None,
            "updated_at": r.updated_at.isoformat() if r.updated_at else None,
        }
    return {"snapshot_version": 1, "features": features}


def thin_rates_from_catalog_snapshot(catalog: Any) -> Dict[str, Any]:
    """Derive legacy feature_rates_snapshot shape from feature_module_catalog_snapshot."""
    if not isinstance(catalog, dict):
        return {}
    feats = catalog.get("features")
    if not isinstance(feats, dict) or not feats:
        return {}
    out: Dict[str, Any] = {}
    for fk, row in feats.items():
        if not isinstance(row, dict):
            continue
        key = str(fk).strip()
        if not key:
            continue
        out[key] = {
            "price_unit": str(row.get("price_unit") or "flat").strip(),
            "base_price_usd": float(row.get("base_price_usd") or 0),
            "individual_price_usd": float(row.get("individual_price_usd") or 0),
        }
    return out


def frozen_rates_from_usage_log_order_row(
    row: UsageLogOrder,
) -> Tuple[Dict[str, Any], Dict[str, Any], str, Optional[Dict[str, Any]]]:
    """
    Frozen module rates from a single ``usage_log_orders`` row - same data as
    Admin -> Usage log -> **order detail** (full catalog snapshot or thin rates).
    """
    oid = str(row.id)
    inv = row.stripe_invoice_id
    frozen_at = row.occurred_at.isoformat() if row.occurred_at else None
    cat_snap_ul = (
        row.feature_module_catalog_snapshot
        if isinstance(getattr(row, "feature_module_catalog_snapshot", None), dict)
        else None
    )
    from_cat = thin_rates_from_catalog_snapshot(cat_snap_ul) if cat_snap_ul else {}
    if from_cat:
        meta = {
            "source": "usage_log_order",
            "usage_log_order_id": oid,
            "frozen_at": frozen_at,
            "stripe_invoice_id": inv,
            "has_full_catalog_snapshot": True,
        }
        economics_note = (
            "Module base prices are frozen from this payment’s usage_log_orders row "
            f"(full catalog snapshot, order {oid}) - same as Admin -> Usage log -> order detail."
        )
        return from_cat, meta, economics_note, cat_snap_ul
    snap = row.feature_rates_snapshot if isinstance(row.feature_rates_snapshot, dict) else {}
    if snap:
        meta = {
            "source": "usage_log_order",
            "usage_log_order_id": oid,
            "frozen_at": frozen_at,
            "stripe_invoice_id": inv,
            "has_full_catalog_snapshot": False,
        }
        economics_note = (
            "Module base prices are frozen from this payment’s usage_log_orders row "
            f"(feature_rates_snapshot, order {oid}) - same as Admin -> Usage log -> order detail."
        )
        return dict(snap), meta, economics_note, None
    meta = {
        "source": "usage_log_order",
        "usage_log_order_id": oid,
        "frozen_at": frozen_at,
        "stripe_invoice_id": inv,
        "has_full_catalog_snapshot": False,
    }
    economics_note = (
        f"Matched usage_log_orders row {oid} for this invoice/subscription, but it has no catalog snapshot or rates JSON."
    )
    return {}, meta, economics_note, None


def resolve_frozen_rates_for_settlement(
    db: Session,
    tenant: Tenant,
    *,
    stripe_invoice_id: Optional[str] = None,
    stripe_subscription_id: Optional[str] = None,
) -> Tuple[Dict[str, Any], Dict[str, Any], str, Optional[Dict[str, Any]], Optional[str]]:
    """
    Prefer the ``usage_log_orders`` row for this tenant that matches ``stripe_invoice_id``
    (the invoice for the charge under settlement), else the latest row for ``stripe_subscription_id``,
    else ``get_frozen_feature_rates_bundle`` (latest payment / plan apply / live).

    Returns (rates, meta, economics_note, catalog_snapshot, matched_usage_log_order_id).
    """
    tid = tenant.id
    inv = (stripe_invoice_id or "").strip() or None
    if inv and inv.startswith("in_"):
        row = (
            db.query(UsageLogOrder)
            .filter(UsageLogOrder.tenant_id == tid, UsageLogOrder.stripe_invoice_id == inv)
            .first()
        )
        if row:
            r, m, e, c = frozen_rates_from_usage_log_order_row(row)
            return r, m, e, c, str(row.id)
    sub = (stripe_subscription_id or tenant.stripe_subscription_id or "").strip() or None
    if sub and sub.startswith("sub_"):
        row = (
            db.query(UsageLogOrder)
            .filter(UsageLogOrder.tenant_id == tid, UsageLogOrder.stripe_subscription_id == sub)
            .order_by(UsageLogOrder.occurred_at.desc().nullslast(), UsageLogOrder.created_at.desc())
            .first()
        )
        if row:
            r, m, e, c = frozen_rates_from_usage_log_order_row(row)
            return r, m, e, c, str(row.id)
    r, m, e, c = get_frozen_feature_rates_bundle(db, tenant)
    return r, m, e, c, None


def get_frozen_feature_rates_bundle(
    db: Session,
    tenant: Tenant,
) -> Tuple[Dict[str, Any], Dict[str, Any], str, Optional[Dict[str, Any]]]:
    """
    Resolve frozen module rates for a tenant (same order as admin usage_log_detail).

    Scans recent ``usage_log_orders`` rows (newest first) until one yields a full catalog
    or non-empty ``feature_rates_snapshot``, so a placeholder latest row does not skip
    older payment snapshots.

    Returns:
        (feature_module_rates, rates_frozen_meta, economics_note, feature_module_catalog_snapshot|None)
    """
    ul_rows = (
        db.query(UsageLogOrder)
        .filter(UsageLogOrder.tenant_id == tenant.id)
        .order_by(UsageLogOrder.occurred_at.desc().nullslast(), UsageLogOrder.created_at.desc())
        .limit(100)
        .all()
    )
    feature_module_rates: Dict[str, Any] = {}
    rates_frozen_meta: Optional[Dict[str, Any]] = None
    feature_module_catalog_snapshot: Optional[Dict[str, Any]] = None
    used_latest_ul_rates = False
    for latest_ul in ul_rows:
        cat_snap_ul = (
            latest_ul.feature_module_catalog_snapshot
            if isinstance(getattr(latest_ul, "feature_module_catalog_snapshot", None), dict)
            else None
        )
        from_cat = thin_rates_from_catalog_snapshot(cat_snap_ul) if cat_snap_ul else {}
        if from_cat:
            feature_module_rates = from_cat
            feature_module_catalog_snapshot = cat_snap_ul
            rates_frozen_meta = {
                "source": "recorded_payment",
                "usage_log_order_id": str(latest_ul.id),
                "frozen_at": latest_ul.occurred_at.isoformat() if latest_ul.occurred_at else None,
                "stripe_invoice_id": latest_ul.stripe_invoice_id,
                "has_full_catalog_snapshot": True,
            }
            economics_note = (
                "List and effective monthly prices are from the tenant’s stored plan snapshot. "
                "Catalog columns use the full module snapshot saved with a recorded payment "
                "(all active feature_module_properties fields at that moment), not live Modules."
            )
            used_latest_ul_rates = True
            break
        elif isinstance(latest_ul.feature_rates_snapshot, dict) and len(latest_ul.feature_rates_snapshot) > 0:
            feature_module_rates = dict(latest_ul.feature_rates_snapshot)
            rates_frozen_meta = {
                "source": "recorded_payment",
                "usage_log_order_id": str(latest_ul.id),
                "frozen_at": latest_ul.occurred_at.isoformat() if latest_ul.occurred_at else None,
                "stripe_invoice_id": latest_ul.stripe_invoice_id,
                "has_full_catalog_snapshot": False,
            }
            economics_note = (
                "List and effective monthly prices are from the tenant’s stored plan snapshot. "
                "Catalog unit / base / meter are frozen from a recorded payment (usage_log_orders), "
                "not from live Modules."
            )
            used_latest_ul_rates = True
            break
    if not used_latest_ul_rates:
        if isinstance(tenant.feature_module_rates_snapshot, dict) and len(tenant.feature_module_rates_snapshot) > 0:
            feature_module_rates = dict(tenant.feature_module_rates_snapshot)
            rates_frozen_meta = {
                "source": "plan_apply",
                "usage_log_order_id": None,
                "frozen_at": (
                    tenant.feature_module_rates_captured_at.isoformat()
                    if tenant.feature_module_rates_captured_at
                    else None
                ),
                "stripe_invoice_id": None,
                "has_full_catalog_snapshot": False,
            }
            economics_note = (
                "List and effective monthly prices are from the tenant’s stored plan snapshot. "
                "Catalog unit / base / meter were frozen when this plan was last applied to the account "
                "(same capture as subscription snapshot). Editing Modules later does not change these numbers."
            )
        else:
            feature_module_rates = build_feature_rates_snapshot(db)
            rates_frozen_meta = {
                "source": "live_catalog",
                "usage_log_order_id": None,
                "frozen_at": None,
                "stripe_invoice_id": None,
                "has_full_catalog_snapshot": False,
            }
            economics_note = (
                "List and effective monthly prices are from the tenant’s stored plan snapshot. "
                "No frozen module-rate snapshot is stored for this tenant yet (no payment row and no plan-apply capture). "
                "Catalog columns show live Modules until the next plan apply or successful payment recording."
            )
    return feature_module_rates, rates_frozen_meta or {}, economics_note, feature_module_catalog_snapshot


def sync_tenant_feature_module_rates_snapshot(
    db: Session,
    tenant_id: UUID,
    rates: Dict[str, Any],
    captured_at: Optional[datetime] = None,
) -> None:
    """Persist catalog copy on tenant for usage log when no invoice row exists yet."""
    if not rates or not isinstance(rates, dict):
        return
    t = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not t:
        return
    t.feature_module_rates_snapshot = dict(rates)
    t.feature_module_rates_captured_at = captured_at or datetime.utcnow()


def entitlement_id_from_snapshot(snap: Any) -> Optional[UUID]:
    if not isinstance(snap, dict):
        return None
    raw = snap.get("entitlement_id")
    if not raw:
        return None
    try:
        return UUID(str(raw))
    except (ValueError, TypeError):
        return None


def suspend_prior_usage_log_orders(
    db: Session,
    tenant_id: UUID,
    active_entitlement_id: UUID,
    when: Optional[datetime] = None,
) -> int:
    """Mark all other usage log orders for this tenant as suspended (not the new entitlement)."""
    when = when or datetime.utcnow()
    rows = (
        db.query(UsageLogOrder)
        .filter(
            UsageLogOrder.tenant_id == tenant_id,
            UsageLogOrder.status == USAGE_LOG_STATUS_ACTIVE,
        )
        .all()
    )
    n = 0
    for row in rows:
        row_eid = row.entitlement_id or entitlement_id_from_snapshot(row.frozen_plan_snapshot)
        if row_eid and row_eid == active_entitlement_id:
            continue
        row.status = USAGE_LOG_STATUS_SUSPENDED
        row.ended_at = when
        if not row.entitlement_id and row_eid:
            row.entitlement_id = row_eid
        n += 1
    return n


def resolve_package_status_for_order(
    row: UsageLogOrder,
    tenant_active_entitlement_id: Optional[UUID],
) -> str:
    """Return active or suspended for admin display."""
    if row.status == USAGE_LOG_STATUS_SUSPENDED:
        return USAGE_LOG_STATUS_SUSPENDED
    order_eid = row.entitlement_id or entitlement_id_from_snapshot(row.frozen_plan_snapshot)
    if tenant_active_entitlement_id and order_eid and order_eid != tenant_active_entitlement_id:
        return USAGE_LOG_STATUS_SUSPENDED
    if row.status == USAGE_LOG_STATUS_ACTIVE:
        return USAGE_LOG_STATUS_ACTIVE
    return USAGE_LOG_STATUS_SUSPENDED


def _maybe_sync_tenant_from_rates(
    db: Session,
    tenant_id: UUID,
    rates: Dict[str, Any],
    when: Optional[datetime],
) -> None:
    if isinstance(rates, dict) and len(rates) > 0:
        sync_tenant_feature_module_rates_snapshot(db, tenant_id, rates, when)


def record_usage_log_order(
    db: Session,
    *,
    tenant_id: UUID,
    frozen_plan_snapshot: Dict[str, Any],
    feature_rates_snapshot: Dict[str, Any],
    source: str,
    stripe_invoice_id: Optional[str] = None,
    stripe_subscription_id: Optional[str] = None,
    order_label: Optional[str] = None,
    amount_cents: Optional[int] = None,
    currency: str = "usd",
    occurred_at: Optional[datetime] = None,
    feature_module_catalog_snapshot: Optional[Dict[str, Any]] = None,
) -> Optional[UsageLogOrder]:
    """
    Insert one usage_log_orders row. Idempotent when stripe_invoice_id is set (unique).
    Returns existing row if invoice already recorded.
    """
    if not isinstance(frozen_plan_snapshot, dict) or not frozen_plan_snapshot:
        logger.debug("record_usage_log_order: skip - empty snapshot for tenant %s", tenant_id)
        return None

    inv = (stripe_invoice_id or "").strip() or None
    if inv:
        existing = db.query(UsageLogOrder).filter(UsageLogOrder.stripe_invoice_id == inv).first()
        if existing:
            _maybe_sync_tenant_from_rates(
                db,
                tenant_id,
                existing.feature_rates_snapshot if isinstance(existing.feature_rates_snapshot, dict) else {},
                existing.occurred_at,
            )
            return existing

    when = occurred_at or datetime.utcnow()
    eid = entitlement_id_from_snapshot(frozen_plan_snapshot)
    if eid:
        suspend_prior_usage_log_orders(db, tenant_id, eid, when)
    row = UsageLogOrder(
        tenant_id=tenant_id,
        source=(source or "stripe")[:40],
        stripe_invoice_id=inv,
        stripe_subscription_id=(stripe_subscription_id or "").strip()[:255] or None,
        order_label=(order_label or "").strip()[:120] or None,
        occurred_at=when,
        amount_cents=int(amount_cents) if amount_cents is not None else None,
        currency=(currency or "usd").lower()[:8],
        frozen_plan_snapshot=dict(frozen_plan_snapshot),
        feature_rates_snapshot=dict(feature_rates_snapshot or {}),
        feature_module_catalog_snapshot=dict(feature_module_catalog_snapshot)
        if isinstance(feature_module_catalog_snapshot, dict) and feature_module_catalog_snapshot
        else None,
        entitlement_id=eid,
        status=USAGE_LOG_STATUS_ACTIVE,
        ended_at=None,
        created_at=datetime.utcnow(),
    )
    try:
        with db.begin_nested():
            db.add(row)
            db.flush()
    except IntegrityError:
        if inv:
            got = db.query(UsageLogOrder).filter(UsageLogOrder.stripe_invoice_id == inv).first()
            if got:
                _maybe_sync_tenant_from_rates(
                    db,
                    tenant_id,
                    got.feature_rates_snapshot if isinstance(got.feature_rates_snapshot, dict) else {},
                    got.occurred_at,
                )
                # Re-activate path: new purchase may reuse invoice id only on idempotent retry
                new_eid = entitlement_id_from_snapshot(frozen_plan_snapshot)
                if new_eid and got.entitlement_id != new_eid:
                    suspend_prior_usage_log_orders(db, tenant_id, new_eid, when)
                    got.entitlement_id = new_eid
                    got.status = USAGE_LOG_STATUS_ACTIVE
                    got.ended_at = None
                return got
        logger.warning("record_usage_log_order: integrity error (tenant=%s inv=%s)", tenant_id, inv)
        return None
    _maybe_sync_tenant_from_rates(db, tenant_id, dict(feature_rates_snapshot or {}), when)
    return row
