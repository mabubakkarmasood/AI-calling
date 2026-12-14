"""
Usage tracking facade - delegates to FeatureUsageRegistry (single source of truth).

Legacy callers import UsageService; all measure/limit/increment paths use the registry.
"""
import logging
from datetime import datetime
from typing import Literal, Optional, Tuple
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.tenant import Tenant
from app.models.tenant_usage import TenantUsage
from app.utils.plan_limits import (
    effective_max_calls_per_month,
    effective_max_documents,
    feature_limit_unit,
    get_feature_limit_from_plan,
    is_minute_metered_voice,
)

logger = logging.getLogger(__name__)


def _empty_plan_data() -> dict:
    return {
        "name": "",
        "price_monthly": 0,
        "max_calls_per_month": 0,
        "max_documents": 0,
        "features": [],
        "feature_limits": {},
    }


def _resolve_plan_data(tenant: Tenant, db: Session) -> dict:
    snap = tenant.subscription_plan_snapshot
    if snap and isinstance(snap, dict) and snap.get("plan_slug"):
        return snap
    # Lazy import: app.api.billing loads the full API router graph and causes a cycle
    # if imported while this module is still initializing (e.g. Celery campaign dialer).
    from app.api.billing import _get_plans_dict

    plans = _get_plans_dict(db)
    slug = tenant.subscription_plan
    if slug and slug in plans:
        return plans[slug]
    return _empty_plan_data()


class UsageService:
    """Facade over FeatureUsageRegistry for backward-compatible imports."""

    def __init__(self, db: Session):
        self.db = db

    def _registry(self):
        from app.services.feature_usage_registry import FeatureUsageRegistry

        return FeatureUsageRegistry(self.db)

    def get_current_month_usage(self, tenant_id: UUID) -> TenantUsage:
        """Legacy month row (kept for code that reads TenantUsage directly). Synced from entitlement."""
        month_year = datetime.utcnow().strftime("%Y-%m")
        usage = (
            self.db.query(TenantUsage)
            .filter(
                TenantUsage.tenant_id == tenant_id,
                TenantUsage.month_year == month_year,
            )
            .first()
        )
        if not usage:
            usage = TenantUsage(
                tenant_id=tenant_id,
                month_year=month_year,
                calls_count=0,
                documents_count=0,
                tokens_used=0,
                feature_usage_counts={},
            )
            self.db.add(usage)
            self.db.commit()
            self.db.refresh(usage)
        tenant = self.db.query(Tenant).filter(Tenant.id == tenant_id).first()
        if tenant:
            agg = self._registry().get_usage_aggregates(tenant)
            usage.calls_count = int(agg["calls_used"])
            usage.documents_count = int(agg["documents_used"])
            usage.tokens_used = int(agg["tokens_used"])
            usage.feature_usage_counts = dict(agg.get("feature_usage_counts") or {})
        return usage

    def check_call_limit(
        self, tenant_id: UUID
    ) -> Tuple[bool, Optional[str], Optional[int], Optional[int]]:
        return self._registry().check_call_limit(tenant_id)

    def check_inbound_call_limit(
        self,
        tenant_id: UUID,
        *,
        ivr: bool = False,
    ) -> Tuple[bool, Optional[str], Optional[int], Optional[int]]:
        return self._registry().check_inbound_call_limit(tenant_id, ivr=ivr)

    def check_document_limit(
        self, tenant_id: UUID
    ) -> Tuple[bool, Optional[str], Optional[int], Optional[int]]:
        return self._registry().check_document_limit(tenant_id)

    def check_feature_limit(
        self,
        tenant_id: UUID,
        feature_key: str,
        current_usage: Optional[int] = None,
    ) -> Tuple[bool, Optional[str], int, Optional[int]]:
        return self._registry().check_allowed(
            tenant_id,
            feature_key,
            current_override=current_usage,
        )

    def increment_feature_usage_json(self, tenant_id: UUID, feature_key: str, delta: int = 1) -> None:
        self._registry().increment_json_counter(tenant_id, feature_key, delta)

    def check_follow_up_call_limit(
        self, tenant_id: UUID
    ) -> Tuple[bool, Optional[str], int, Optional[int]]:
        return self._registry().check_allowed(tenant_id, "follow_up_calls")

    def record_follow_up_call_placed(self, tenant_id: UUID, call) -> None:
        """Sync JSON counter when a follow-up outbound dial reaches Twilio (live measure uses Call table)."""
        from app.utils.follow_up_call_metering import call_qualifies_as_follow_up

        if not call_qualifies_as_follow_up(call, self.db):
            return
        self.increment_feature_usage_json(tenant_id, "follow_up_calls", 1)

    def increment_calls(
        self,
        tenant_id: UUID,
        count: int = 1,
        direction: Literal["outbound", "inbound"] = "outbound",
        *,
        ivr: bool = False,
    ) -> None:
        if count == 0:
            return
        try:
            self._registry().increment_voice(
                tenant_id,
                direction=direction,
                ivr=ivr,
                count=count,
            )
        except Exception as e:
            logger.error("Failed to increment calls for tenant %s: %s", tenant_id, e)
            self.db.rollback()
            raise

    def increment_documents(self, tenant_id: UUID, count: int = 1) -> None:
        try:
            self._registry().increment_documents(tenant_id, count)
        except Exception as e:
            logger.error("Failed to increment documents for tenant %s: %s", tenant_id, e)
            self.db.rollback()
            raise

    def increment_tokens(self, tenant_id: UUID, tokens: int, *, feature_key: str | None = None) -> None:
        try:
            self._registry().increment_tokens(tenant_id, tokens, feature_key=feature_key)
        except Exception as e:
            logger.error("Failed to increment tokens for tenant %s: %s", tenant_id, e)
            self.db.rollback()
            raise

    def get_usage_summary(self, tenant_id: UUID) -> dict:
        tenant = self.db.query(Tenant).filter(Tenant.id == tenant_id).first()
        if not tenant:
            return {}

        plan = _resolve_plan_data(tenant, self.db)
        reg = self._registry()
        agg = reg.get_usage_aggregates(tenant)
        max_calls = effective_max_calls_per_month(plan)
        max_docs = effective_max_documents(plan)

        feature_limits_summary: dict = {}
        for item in plan.get("builder_line_items") or []:
            fk = item.get("feature_key")
            dl = item.get("data_limit")
            if fk and dl and int(dl) > 0:
                feature_limits_summary[fk] = {
                    "limit": int(dl),
                    "unit": item.get("price_unit", ""),
                    "label": item.get("label", fk),
                }

        source = (
            "snapshot"
            if (
                tenant.subscription_plan_snapshot
                and isinstance(tenant.subscription_plan_snapshot, dict)
                and tenant.subscription_plan_snapshot.get("plan_slug")
            )
            else "live"
        )

        docs_used = int(agg["documents_used"])
        minute_outbound = is_minute_metered_voice(plan, "outbound_calling")
        if minute_outbound:
            calls_used = int(reg.measure_usage(tenant, "outbound_calling"))
            lim_min = get_feature_limit_from_plan(plan, "outbound_calling") or 0
            max_calls = int(lim_min) * 60 if lim_min > 0 else 0
            calls_unit = "seconds"
            limit_minutes = int(lim_min) if lim_min > 0 else None
        else:
            calls_used = int(agg["calls_used"])
            calls_unit = "calls"
            limit_minutes = None
        return {
            "plan": tenant.subscription_plan,
            "entitlement_id": agg.get("entitlement_id") or (
                str(tenant.subscription_entitlement_id) if tenant.subscription_entitlement_id else None
            ),
            "period_started_at": agg.get("period_started_at"),
            "period_ends_at": agg.get("period_ends_at"),
            "limit_source": source,
            "calls": {
                "used": calls_used,
                "limit": max_calls,
                "unit": calls_unit,
                "limit_minutes": limit_minutes,
                "remaining": max(0, max_calls - calls_used) if max_calls > 0 else None,
            },
            "documents": {
                "used": docs_used,
                "limit": max_docs,
                "remaining": max(0, max_docs - docs_used) if max_docs > 0 else None,
            },
            "tokens": {
                "used": int(agg["tokens_used"]),
                "limit": None,
            },
            "features": agg.get("features") or {},
            "feature_limits": feature_limits_summary,
            "month": datetime.utcnow().strftime("%Y-%m"),
        }
