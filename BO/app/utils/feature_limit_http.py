"""Shared HTTP 402 payloads for plan limit enforcement."""
from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.tenant import Tenant
from app.utils.plan_limits import get_feature_limit_from_plan, is_minute_metered_voice


def build_feature_limit_402_detail(
    feature: str,
    err_msg: str,
    current: Optional[int],
    limit: Optional[int],
    *,
    tenant: Optional[Tenant] = None,
    plan: Optional[dict] = None,
) -> Dict[str, Any]:
    detail: Dict[str, Any] = {
        "error": err_msg,
        "feature": feature,
        "current_usage": current,
        "limit": limit,
        "upgrade_url": "/billing",
        "unit": "count",
    }
    plan_data = plan
    if plan_data is None and tenant is not None:
        snap = tenant.subscription_plan_snapshot if isinstance(tenant.subscription_plan_snapshot, dict) else None
        if snap and snap.get("plan_slug"):
            plan_data = snap
        else:
            from app.api.billing import _get_plans_dict

            plans = _get_plans_dict()
            slug = (tenant.subscription_plan or "").strip()
            plan_data = plans.get(slug) or {"builder_line_items": [], "feature_limits": {}}

    if plan_data and is_minute_metered_voice(plan_data, feature):
        detail["unit"] = "seconds"
        lim_min = get_feature_limit_from_plan(plan_data, feature)
        if lim_min and int(lim_min) > 0:
            detail["limit_minutes"] = int(lim_min)

    return detail


def feature_limit_http_402(
    feature: str,
    err_msg: str,
    current: Optional[int],
    limit: Optional[int],
    *,
    tenant: Optional[Tenant] = None,
    tenant_id: Optional[Any] = None,
    db: Optional[Session] = None,
    plan: Optional[dict] = None,
) -> HTTPException:
    if tenant is None and tenant_id is not None and db is not None:
        tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    return HTTPException(
        status_code=402,
        detail=build_feature_limit_402_detail(
            feature,
            err_msg,
            current,
            limit,
            tenant=tenant,
            plan=plan,
        ),
    )
