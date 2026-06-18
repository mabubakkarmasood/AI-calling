"""Resolve tenant plan features for agent voice entitlements."""
from __future__ import annotations

from typing import List, Optional, Sequence

from sqlalchemy.orm import Session

from app.models.tenant import Tenant
from app.services.agent_feature_keys import (
    LEGACY_ALL_AGENTS_FEATURE,
    PRESET_TO_AGENT_FEATURE,
    resolve_allowed_agent_feature_keys,
    tenant_allowed_preset_ids,
    validate_preset_entitled,
)
from app.services.usage_service import _resolve_plan_data


def plan_features_for_tenant(tenant: Tenant, db: Session) -> List[str]:
    plan = _resolve_plan_data(tenant, db)
    feats = plan.get("features") or []
    if isinstance(feats, list) and feats:
        return [str(f) for f in feats]
    lines = plan.get("builder_line_items") or []
    if isinstance(lines, list):
        out: List[str] = []
        seen = set()
        for row in lines:
            if not isinstance(row, dict):
                continue
            fk = row.get("feature_key")
            if isinstance(fk, str) and fk and fk not in seen:
                seen.add(fk)
                out.append(fk)
        if out:
            return out
    return []


def allowed_agent_feature_keys(tenant: Tenant, db: Session) -> frozenset[str]:
    return resolve_allowed_agent_feature_keys(plan_features_for_tenant(tenant, db))


def allowed_preset_ids_for_tenant(tenant: Tenant, db: Session) -> List[str]:
    return tenant_allowed_preset_ids(plan_features_for_tenant(tenant, db))


def tenant_may_use_preset(tenant: Tenant, preset_id: Optional[str], db: Session) -> bool:
    return validate_preset_entitled(preset_id, plan_features_for_tenant(tenant, db))


def default_preset_for_tenant(tenant: Tenant, db: Session) -> str:
    allowed = allowed_preset_ids_for_tenant(tenant, db)
    current = (tenant.agent_voice_preset or "").strip()
    if current and current in allowed:
        return current
    if allowed:
        return allowed[0]
    return "marketing_pro"
