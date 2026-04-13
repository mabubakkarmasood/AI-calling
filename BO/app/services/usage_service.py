"""
Usage tracking service for subscription plan limits.

Priority order for reading limits:
  1. tenant.subscription_plan_snapshot  – frozen copy taken at purchase time
     (changing a package does NOT affect existing subscribers)
  2. live plan from DB
  3. PLANS_FALLBACK hard-codes

For feature-level limits (builder_line_items / feature_limits), we look for a
matching feature_key and use its data_limit value.
"""
import logging
from datetime import datetime
from typing import Optional, Tuple
from uuid import UUID

from sqlalchemy.orm import Session

from app.api.billing import PLANS_FALLBACK, _get_plans_dict
from app.models.tenant import Tenant
from app.models.tenant_usage import TenantUsage
from app.models.user import User
from app.utils.full_platform import user_has_full_platform_access
from app.utils.plan_limits import (
    effective_max_calls_per_month,
    effective_max_documents,
    get_feature_limit_from_plan,
)

logger = logging.getLogger(__name__)


def _resolve_plan_data(tenant: Tenant, db: Session) -> dict:
    """
    Return the effective plan dict for a tenant.
    Uses the frozen snapshot when available so that admin edits to a package
    do not retroactively change what existing subscribers are entitled to.
    """
    snap = tenant.subscription_plan_snapshot
    if snap and isinstance(snap, dict) and snap.get("plan_slug"):
        return snap

    plans = _get_plans_dict(db)
    return plans.get(
        tenant.subscription_plan,
        plans.get("free", PLANS_FALLBACK["free"]),
    )


class UsageService:
    """Service for tracking and enforcing subscription plan limits."""

    def __init__(self, db: Session):
        self.db = db

    def _tenant_bypasses_subscription_limits(self, tenant_id: UUID) -> bool:
        """Any tenant user with full platform access skips plan caps."""
        users = self.db.query(User).filter(User.tenant_id == tenant_id).all()
        return any(user_has_full_platform_access(u) for u in users)

    def get_current_month_usage(self, tenant_id: UUID) -> TenantUsage:
        """Get or create usage record for current month."""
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
            )
            self.db.add(usage)
            self.db.commit()
            self.db.refresh(usage)

        return usage

    def check_call_limit(
        self, tenant_id: UUID
    ) -> Tuple[bool, Optional[str], Optional[int], Optional[int]]:
        """
        Check if tenant can make more calls.
        Uses frozen snapshot first so plan edits don't affect existing subscribers.
        Returns: (allowed, error_message, current_usage, limit)
        """
        tenant = self.db.query(Tenant).filter(Tenant.id == tenant_id).first()
        if not tenant:
            return False, "Tenant not found", None, None

        usage = self.get_current_month_usage(tenant_id)
        current_count = usage.calls_count
        if self._tenant_bypasses_subscription_limits(tenant_id):
            return True, None, current_count, None

        plan = _resolve_plan_data(tenant, self.db)
        max_calls = effective_max_calls_per_month(plan)

        if max_calls > 0 and current_count >= max_calls:
            return (
                False,
                (
                    f"Your monthly call limit has been reached "
                    f"({current_count}/{max_calls} calls used). "
                    "Please upgrade your plan to continue making calls."
                ),
                current_count,
                max_calls,
            )

        return True, None, current_count, max_calls

    def check_document_limit(
        self, tenant_id: UUID
    ) -> Tuple[bool, Optional[str], Optional[int], Optional[int]]:
        """
        Check if tenant can upload more documents.
        Uses frozen snapshot first so plan edits don't affect existing subscribers.
        Returns: (allowed, error_message, current_usage, limit)
        """
        tenant = self.db.query(Tenant).filter(Tenant.id == tenant_id).first()
        if not tenant:
            return False, "Tenant not found", None, None

        usage = self.get_current_month_usage(tenant_id)
        current_count = usage.documents_count
        if self._tenant_bypasses_subscription_limits(tenant_id):
            return True, None, current_count, None

        plan = _resolve_plan_data(tenant, self.db)
        max_documents = effective_max_documents(plan)

        if max_documents > 0 and current_count >= max_documents:
            return (
                False,
                (
                    f"Your document limit has been reached "
                    f"({current_count}/{max_documents} documents). "
                    "Please upgrade your plan to upload more documents."
                ),
                current_count,
                max_documents,
            )

        return True, None, current_count, max_documents

    def check_feature_limit(
        self, tenant_id: UUID, feature_key: str, current_usage: int
    ) -> Tuple[bool, Optional[str], int, Optional[int]]:
        """
        Generic per-feature limit check (leads, campaigns, messages, etc.).
        Returns: (allowed, error_message, current_usage, limit)
        """
        tenant = self.db.query(Tenant).filter(Tenant.id == tenant_id).first()
        if not tenant:
            return False, "Tenant not found", current_usage, None

        if self._tenant_bypasses_subscription_limits(tenant_id):
            return True, None, current_usage, None

        plan = _resolve_plan_data(tenant, self.db)
        limit = get_feature_limit_from_plan(plan, feature_key)

        if limit is not None and current_usage >= limit:
            label = feature_key.replace("_", " ").title()
            return (
                False,
                (
                    f"Your monthly {label} limit has been reached "
                    f"({current_usage}/{limit}). "
                    "Please upgrade your plan to continue."
                ),
                current_usage,
                limit,
            )

        return True, None, current_usage, limit

    def increment_calls(self, tenant_id: UUID, count: int = 1):
        """Increment call count for current month."""
        try:
            usage = self.get_current_month_usage(tenant_id)
            usage.calls_count += count
            usage.updated_at = datetime.utcnow()
            self.db.commit()
            logger.info(f"Incremented calls for tenant {tenant_id}: {usage.calls_count}")
        except Exception as e:
            logger.error(f"Failed to increment calls for tenant {tenant_id}: {e}")
            self.db.rollback()
            raise

    def increment_documents(self, tenant_id: UUID, count: int = 1):
        """Increment document count for current month."""
        try:
            usage = self.get_current_month_usage(tenant_id)
            usage.documents_count += count
            usage.updated_at = datetime.utcnow()
            self.db.commit()
            logger.info(f"Incremented documents for tenant {tenant_id}: {usage.documents_count}")
        except Exception as e:
            logger.error(f"Failed to increment documents for tenant {tenant_id}: {e}")
            self.db.rollback()
            raise

    def increment_tokens(self, tenant_id: UUID, tokens: int):
        """Increment token usage for current month."""
        try:
            usage = self.get_current_month_usage(tenant_id)
            usage.tokens_used += tokens
            usage.updated_at = datetime.utcnow()
            self.db.commit()
            logger.debug(f"Incremented tokens for tenant {tenant_id}: {usage.tokens_used}")
        except Exception as e:
            logger.error(f"Failed to increment tokens for tenant {tenant_id}: {e}")
            self.db.rollback()
            raise

    def get_usage_summary(self, tenant_id: UUID) -> dict:
        """
        Get current month usage summary with limits.
        Uses frozen snapshot when available so limits reflect what was
        purchased, not what the package looks like today.
        """
        tenant = self.db.query(Tenant).filter(Tenant.id == tenant_id).first()
        if not tenant:
            return {}

        plan = _resolve_plan_data(tenant, self.db)
        usage = self.get_current_month_usage(tenant_id)

        max_calls = effective_max_calls_per_month(plan)
        max_docs = effective_max_documents(plan)

        # Per-feature limits from builder_line_items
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

        return {
            "plan": tenant.subscription_plan,
            "entitlement_id": (
                str(tenant.subscription_entitlement_id)
                if tenant.subscription_entitlement_id
                else None
            ),
            "limit_source": source,
            "calls": {
                "used": usage.calls_count,
                "limit": max_calls,
                "remaining": max(0, max_calls - usage.calls_count) if max_calls > 0 else None,
            },
            "documents": {
                "used": usage.documents_count,
                "limit": max_docs,
                "remaining": max(0, max_docs - usage.documents_count) if max_docs > 0 else None,
            },
            "tokens": {
                "used": usage.tokens_used,
                "limit": None,
            },
            "feature_limits": feature_limits_summary,
            "month": usage.month_year,
        }
