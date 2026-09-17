"""Add-on credits linked to subscription entitlements (usage log panel + consume rules)."""
from __future__ import annotations

from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.addon_order import AddonOrder
from app.models.chat_token_usage_log import ChatTokenUsageLog
from app.models.tenant import Tenant
from app.models.tenant_chat_token_pool import TenantChatTokenPool
from app.services.feature_usage_registry import tenant_has_active_paid_plan


def addons_usable_for_tenant(db: Session, tenant: Tenant) -> bool:
    """Add-on credits can only be consumed while subscription access is active."""
    if not tenant:
        return False
    from app.utils.subscription_access import subscription_access_revoked

    if subscription_access_revoked(db, tenant):
        return False
    return tenant_has_active_paid_plan(tenant)


def entitlement_context_for_tenant(tenant: Tenant) -> Dict[str, Any]:
    eid = getattr(tenant, "subscription_entitlement_id", None)
    return {
        "entitlement_id": eid,
        "stripe_subscription_id": (tenant.stripe_subscription_id or "").strip() or None,
    }


def _addon_orders_for_entitlement(
    db: Session,
    tenant_id: UUID,
    entitlement_id: Optional[UUID],
) -> List[AddonOrder]:
    q = db.query(AddonOrder).filter(AddonOrder.tenant_id == tenant_id)
    if entitlement_id is not None:
        q = q.filter(
            (AddonOrder.entitlement_id == entitlement_id)
            | (AddonOrder.entitlement_id.is_(None))
        )
    return q.order_by(AddonOrder.occurred_at.desc()).all()


def _chat_token_addon_usage(db: Session, tenant_id: UUID) -> Dict[str, Any]:
    pool = db.query(TenantChatTokenPool).filter(TenantChatTokenPool.tenant_id == tenant_id).first()
    addon_balance = int(pool.addon_balance or 0) if pool else 0
    tokens_from_addon = int(
        db.query(func.coalesce(func.sum(ChatTokenUsageLog.total_tokens), 0))
        .filter(
            ChatTokenUsageLog.tenant_id == tenant_id,
            ChatTokenUsageLog.source == "addon",
        )
        .scalar()
        or 0
    )
    addon_used = (
        db.query(ChatTokenUsageLog)
        .filter(
            ChatTokenUsageLog.tenant_id == tenant_id,
            ChatTokenUsageLog.source == "addon",
        )
        .count()
    )
    purchased = (
        db.query(AddonOrder)
        .filter(
            AddonOrder.tenant_id == tenant_id,
            AddonOrder.feature_key == "embed_chat_widget",
        )
        .all()
    )
    purchased_total = sum(int(o.credit_amount or 0) for o in purchased)
    return {
        "feature_key": "embed_chat_widget",
        "label": "Chat tokens (add-on pool)",
        "unit": "tokens",
        "purchased_total": purchased_total,
        "balance_remaining": addon_balance,
        "used": tokens_from_addon,
        "usage_events": addon_used,
    }


def _feature_addon_rows(db: Session, tenant: Tenant, orders: List[AddonOrder]) -> List[Dict[str, Any]]:
    credits = dict(tenant.addon_credits) if isinstance(tenant.addon_credits, dict) else {}
    by_feature: Dict[str, Dict[str, Any]] = {}
    for o in orders:
        fk = (o.feature_key or "").strip()
        if not fk or fk == "embed_chat_widget":
            continue
        row = by_feature.setdefault(
            fk,
            {
                "feature_key": fk,
                "label": o.addon_name or fk,
                "unit": o.unit or "units",
                "purchased_total": 0,
                "balance_remaining": int(credits.get(fk) or 0),
                "used": 0,
                "purchases": [],
            },
        )
        row["purchased_total"] += int(o.credit_amount or 0)
        row["purchases"].append(
            {
                "id": str(o.id),
                "addon_name": o.addon_name,
                "addon_slug": o.addon_slug,
                "credit_amount": o.credit_amount,
                "amount_usd": round((o.amount_cents or 0) / 100.0, 2) if o.amount_cents else None,
                "occurred_at": o.occurred_at.isoformat() if o.occurred_at else None,
                "stripe_session_id": o.stripe_session_id,
            }
        )
    eid = tenant.subscription_entitlement_id
    if eid:
        from app.models.tenant_entitlement_usage import TenantEntitlementUsage

        ent = (
            db.query(TenantEntitlementUsage)
            .filter(
                TenantEntitlementUsage.tenant_id == tenant.id,
                TenantEntitlementUsage.entitlement_id == eid,
            )
            .first()
        )
        if ent and isinstance(ent.addon_usage_counts, dict):
            for fk, row in by_feature.items():
                row["used"] = int(ent.addon_usage_counts.get(fk) or 0)
    for fk, row in by_feature.items():
        bal = int(credits.get(fk) or 0)
        row["balance_remaining"] = bal
        if row["used"] == 0 and row["purchased_total"] > bal:
            row["used"] = max(0, row["purchased_total"] - bal)
    return list(by_feature.values())


def build_entitlement_addon_usage_panel(
    db: Session,
    tenant: Tenant,
    entitlement_id: Optional[UUID] = None,
) -> Dict[str, Any]:
    """
    Add-on purchases + usage for the usage log detail (same entitlement as subscription package).
    Does not create a new usage_log_orders row.
    """
    eid = entitlement_id or tenant.subscription_entitlement_id
    usable = addons_usable_for_tenant(db, tenant)
    orders = _addon_orders_for_entitlement(db, tenant.id, eid)

    purchase_rows = [
        {
            "id": str(o.id),
            "addon_name": o.addon_name,
            "addon_slug": o.addon_slug,
            "feature_key": o.feature_key,
            "credit_amount": o.credit_amount,
            "unit": o.unit,
            "amount_usd": round((o.amount_cents or 0) / 100.0, 2) if o.amount_cents else None,
            "occurred_at": o.occurred_at.isoformat() if o.occurred_at else None,
            "stripe_session_id": o.stripe_session_id,
            "entitlement_id": str(o.entitlement_id) if o.entitlement_id else None,
        }
        for o in orders
    ]

    chat_row = _chat_token_addon_usage(db, tenant.id)
    if any(o.feature_key == "embed_chat_widget" for o in orders):
        chat_purchased = sum(int(o.credit_amount or 0) for o in orders if o.feature_key == "embed_chat_widget")
        chat_row["purchased_total"] = chat_purchased

    feature_rows = _feature_addon_rows(db, tenant, orders)
    modules = []
    if chat_row.get("purchased_total") or chat_row.get("balance_remaining"):
        modules.append(chat_row)
    modules.extend(feature_rows)

    return {
        "entitlement_id": str(eid) if eid else None,
        "stripe_subscription_id": (tenant.stripe_subscription_id or "").strip() or None,
        "subscription_active": tenant_has_active_paid_plan(tenant),
        "addons_paused": not usable,
        "consumption_order": "package_first_then_addon",
        "purchases": purchase_rows,
        "modules": modules,
    }


def record_entitlement_addon_usage(
    db: Session,
    tenant: Tenant,
    feature_key: str,
    amount: int,
) -> None:
    """Track add-on-sourced usage on the active entitlement row."""
    if amount <= 0:
        return
    eid = tenant.subscription_entitlement_id
    if not eid:
        return
    from app.models.tenant_entitlement_usage import TenantEntitlementUsage

    ent = (
        db.query(TenantEntitlementUsage)
        .filter(
            TenantEntitlementUsage.tenant_id == tenant.id,
            TenantEntitlementUsage.entitlement_id == eid,
        )
        .first()
    )
    if not ent:
        return
    d = dict(ent.addon_usage_counts) if isinstance(ent.addon_usage_counts, dict) else {}
    fk = str(feature_key).strip()
    d[fk] = int(d.get(fk) or 0) + int(amount)
    ent.addon_usage_counts = d
    from datetime import datetime

    ent.updated_at = datetime.utcnow()


def debit_tenant_addon_credit(
    db: Session,
    tenant: Tenant,
    feature_key: str,
    amount: int,
) -> bool:
    """Decrement tenant.addon_credits[feature_key]; returns False if insufficient or paused."""
    if amount <= 0:
        return True
    if not addons_usable_for_tenant(db, tenant):
        return False
    credits = dict(tenant.addon_credits) if isinstance(tenant.addon_credits, dict) else {}
    fk = str(feature_key).strip()
    bal = int(credits.get(fk) or 0)
    if bal < amount:
        return False
    credits[fk] = bal - amount
    tenant.addon_credits = credits
    record_entitlement_addon_usage(db, tenant, fk, amount)
    return True
