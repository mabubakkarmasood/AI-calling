"""Freeze plan definition onto a tenant when they subscribe (Stripe / manual)."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.models.plan import Plan
from app.models.tenant import Tenant


def build_plan_snapshot_dict(db: Session, plan_slug: str) -> Optional[Dict[str, Any]]:
    plan = db.query(Plan).filter(Plan.slug == plan_slug).first()
    if not plan:
        return None
    eid = str(uuid.uuid4())
    return {
        "entitlement_id": eid,
        "plan_slug": plan.slug,
        "plan_id": str(plan.id),
        "plan_name": plan.name,
        "captured_at": datetime.utcnow().isoformat() + "Z",
        "price_monthly": plan.price_monthly,
        "price_annually": plan.price_annually,
        "billing_period_months": getattr(plan, "billing_period_months", None) or 1,
        "max_calls_per_month": plan.max_calls_per_month,
        "max_documents": plan.max_documents,
        "features": list(plan.features or []),
        "feature_limits": dict(plan.feature_limits or {}),
        "builder_line_items": list(plan.builder_line_items or []),
    }


def apply_subscription_snapshot(db: Session, tenant: Tenant, plan_slug: str) -> None:
    snap = build_plan_snapshot_dict(db, plan_slug)
    if not snap:
        return
    tenant.subscription_entitlement_id = uuid.UUID(snap["entitlement_id"])
    tenant.subscription_plan_snapshot = snap
    tenant.subscription_plan = plan_slug
