"""
Legacy calendar-month feature counts - thin wrapper around FeatureUsageRegistry.

Prefer FeatureUsageRegistry directly for new code. This module remains for callers
that pass month_year + TenantUsage JSON overlay when no entitlement exists.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Iterable, Optional
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.campaign import Campaign
from app.models.lead import Lead
from app.models.list import List as TenantList


def month_bounds_utc(month_year: str) -> tuple[datetime, datetime]:
    """Inclusive start, exclusive end in naive UTC (matches TenantUsage.month_year)."""
    y, m = map(int, month_year.split("-"))
    start = datetime(y, m, 1)
    if m == 12:
        end_excl = datetime(y + 1, 1, 1)
    else:
        end_excl = datetime(y, m + 1, 1)
    return start, end_excl


def _count_created_between(
    db: Session,
    model,
    tenant_id: UUID,
    start: datetime,
    end_excl: datetime,
) -> int:
    return (
        db.query(model)
        .filter(
            model.tenant_id == tenant_id,
            model.created_at >= start,
            model.created_at < end_excl,
        )
        .count()
    )


def _int_overlay(raw: Any, key: str) -> int:
    if not isinstance(raw, dict):
        return 0
    v = raw.get(key)
    try:
        return max(0, int(v))
    except (TypeError, ValueError):
        return 0


_ORM_FEATURE_KEYS = frozenset({"campaigns", "lead_management", "lists"})
_JSON_COMMON_KEYS = frozenset({"whatsapp", "bulk_email", "csv_import"})
# Voice rows use split counters in overlay + calls_count fallback; KB still uses aggregate columns.
_SKIP_FEATURES_DEFAULT = frozenset({"knowledge_base_calling", "knowledge_base_chat"})


def feature_usage_counts_for_tenant_month(
    db: Session,
    tenant_id: UUID,
    month_year: str,
    json_overlay: Optional[Dict[str, Any]] = None,
    plan_feature_keys: Optional[Iterable[str]] = None,
    *,
    calls_count_total: int = 0,
) -> Dict[str, int]:
    """
    Return feature_key -> usage for admin usage log and enforcement.
    Prefer FeatureUsageRegistry (entitlement-scoped) when tenant has an active entitlement.
    """
    from app.models.tenant import Tenant
    from app.services.feature_usage_registry import FeatureUsageRegistry

    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if tenant and (tenant.subscription_entitlement_id or (
        isinstance(tenant.subscription_plan_snapshot, dict)
        and tenant.subscription_plan_snapshot.get("entitlement_id")
    )):
        return FeatureUsageRegistry(db).usage_for_entitlement(tenant, plan_feature_keys)

    # Legacy calendar-month path (no entitlement on tenant).
    start, end_excl = month_bounds_utc(month_year)
    overlay = dict(json_overlay) if isinstance(json_overlay, dict) else {}

    counts: Dict[str, int] = {
        "campaigns": _count_created_between(db, Campaign, tenant_id, start, end_excl),
        "lead_management": _count_created_between(db, Lead, tenant_id, start, end_excl),
        "lists": _count_created_between(db, TenantList, tenant_id, start, end_excl),
    }
    for k in _JSON_COMMON_KEYS:
        counts[k] = _int_overlay(overlay, k)

    for k in list(overlay.keys()):
        if not isinstance(k, str):
            continue
        k = k.strip()
        if not k or k in _ORM_FEATURE_KEYS:
            continue
        counts[k] = _int_overlay(overlay, k)

    if plan_feature_keys is not None:
        for raw in plan_feature_keys:
            if not isinstance(raw, str):
                continue
            fk = raw.strip()
            if not fk or fk in _ORM_FEATURE_KEYS:
                continue
            if fk in _SKIP_FEATURES_DEFAULT:
                continue
            counts.setdefault(fk, 0)

    # Inbound / outbound: overlay split when either key exists on the row; else legacy total -> outbound only.
    explicit_voice_split = "outbound_calling" in overlay or "inbound_calling" in overlay
    if explicit_voice_split:
        counts["outbound_calling"] = _int_overlay(overlay, "outbound_calling")
        counts["inbound_calling"] = _int_overlay(overlay, "inbound_calling")
    else:
        counts["outbound_calling"] = max(0, int(calls_count_total or 0))
        counts["inbound_calling"] = 0

    return counts
