"""Chat token pools - allocation, consumption, and usage summaries."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Optional
from uuid import UUID

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.chat_project import ChatProject
from app.models.chat_token_usage_log import ChatTokenUsageLog
from app.models.chat_token_reallocation import ChatTokenReallocation
from app.models.tenant import Tenant
from app.models.tenant_chat_token_pool import TenantChatTokenPool

logger = logging.getLogger(__name__)

# Default FAQ cache debit when config unavailable (see provider_pricing.openai.cache_token_cost).
CACHE_TOKEN_COST = 5
UNLIMITED_SUBSCRIPTION = 999_999_999

_STOPPED_REPLY = (
    "This chat is temporarily unavailable due to token limits. "
    "Please contact the business directly - they'll be happy to help."
)


@dataclass
class ProjectTokenInfo:
    project_id: str
    company_name: str
    tokens_allocated: int
    tokens_used: int
    tokens_remaining: int
    is_stopped: bool


@dataclass
class TokenSummary:
    subscription_limit: int
    subscription_used: int
    subscription_remaining: int
    subscription_resets_at: Optional[str]
    addon_balance: int
    addon_pool_locked: bool
    total_available: int
    total_allocated: int
    total_used: int
    total_remaining_in_projects: int
    unallocated: int
    projects: list[ProjectTokenInfo]


class ChatTokenService:
    def __init__(self, db: Session):
        self.db = db

    def _get_tenant(self, tenant_id: UUID) -> Tenant:
        tenant = self.db.query(Tenant).filter(Tenant.id == tenant_id).first()
        if not tenant:
            raise ValueError("Tenant not found")
        return tenant

    def _registry(self):
        from app.services.feature_usage_registry import FeatureUsageRegistry

        return FeatureUsageRegistry(self.db)

    def get_subscription_limit(self, tenant: Tenant) -> int:
        lim = self._registry().get_package_only_limit(tenant, "embed_chat_widget")
        if lim is None or lim <= 0:
            return UNLIMITED_SUBSCRIPTION
        return int(lim)

    def _addons_usable(self, tenant: Tenant) -> bool:
        from app.services.addon_entitlement_usage import addons_usable_for_tenant

        return addons_usable_for_tenant(self.db, tenant)

    def _subscription_period_end(self, tenant: Tenant) -> Optional[datetime]:
        snap = tenant.subscription_plan_snapshot
        if not snap or not isinstance(snap, dict):
            return None
        from app.services.feature_usage_registry import _parse_snapshot_period

        _start, end = _parse_snapshot_period(snap)
        return end

    def get_or_create_pool(self, tenant_id: UUID) -> TenantChatTokenPool:
        pool = (
            self.db.query(TenantChatTokenPool)
            .filter(TenantChatTokenPool.tenant_id == tenant_id)
            .first()
        )
        if not pool:
            pool = TenantChatTokenPool(tenant_id=tenant_id, addon_balance=0)
            self.db.add(pool)
            self.db.commit()
            self.db.refresh(pool)
        return pool

    def _active_projects(self, tenant_id: UUID) -> list[ChatProject]:
        return (
            self.db.query(ChatProject)
            .filter(ChatProject.tenant_id == tenant_id, ChatProject.status == "active")
            .order_by(ChatProject.created_at.asc())
            .all()
        )

    @staticmethod
    def project_remaining(project: ChatProject) -> int:
        return max(0, int(project.tokens_allocated or 0) - int(project.tokens_used or 0))

    @staticmethod
    def project_is_stopped(project: ChatProject) -> bool:
        allocated = int(project.tokens_allocated or 0)
        if allocated <= 0:
            return True
        return ChatTokenService.project_remaining(project) <= 0

    def can_consume(self, project: ChatProject, cost: int = 1) -> bool:
        if cost <= 0:
            return True
        return not self.project_is_stopped(project) and self.project_remaining(project) >= cost

    def _subscription_sourced_allocation(self, project: ChatProject) -> int:
        return max(0, int(project.tokens_allocated or 0) - int(project.tokens_from_addon or 0))

    def _subscription_reserved_on_projects(self, projects: list[ChatProject]) -> int:
        """Subscription tokens assigned to projects but not yet consumed."""
        total = 0
        for project in projects:
            sub_sourced = self._subscription_sourced_allocation(project)
            used_from_sub = min(int(project.tokens_used or 0), sub_sourced)
            total += max(0, sub_sourced - used_from_sub)
        return total

    def _subscription_allocated_on_projects(self, projects: list[ChatProject]) -> int:
        return sum(self._subscription_sourced_allocation(p) for p in projects)

    def _subscription_exhausted(self, tenant: Tenant, pool: TenantChatTokenPool) -> bool:
        sub_limit = self.get_subscription_limit(tenant)
        if sub_limit >= UNLIMITED_SUBSCRIPTION:
            return True
        sub_used = int(getattr(pool, "subscription_tokens_used", 0) or 0)
        return sub_used >= sub_limit

    def _sync_addon_pool_lock(self, tenant: Tenant, pool: TenantChatTokenPool) -> None:
        if int(pool.addon_balance or 0) <= 0:
            pool.addon_pool_locked = False
        elif self._subscription_exhausted(tenant, pool):
            pool.addon_pool_locked = False
        else:
            pool.addon_pool_locked = True

    def get_summary(self, tenant_id: UUID) -> TokenSummary:
        self.maybe_expire_subscription_tokens(tenant_id)
        tenant = self._get_tenant(tenant_id)
        pool = self.get_or_create_pool(tenant_id)
        sub_limit = self.get_subscription_limit(tenant)
        projects = self._active_projects(tenant_id)

        total_allocated = sum(int(p.tokens_allocated or 0) for p in projects)
        total_used = sum(int(p.tokens_used or 0) for p in projects)
        total_remaining_in_projects = sum(self.project_remaining(p) for p in projects)

        sub_used = int(getattr(pool, "subscription_tokens_used", 0) or 0)
        sub_reserved_on_projects = self._subscription_reserved_on_projects(projects)
        if sub_limit >= UNLIMITED_SUBSCRIPTION:
            subscription_remaining = UNLIMITED_SUBSCRIPTION
            subscription_used = sub_used
        else:
            subscription_used = sub_used
            subscription_remaining = max(0, sub_limit - sub_used - sub_reserved_on_projects)

        addon_balance = int(pool.addon_balance or 0)
        addon_locked = bool(getattr(pool, "addon_pool_locked", False))
        addon_available = 0 if addon_locked else addon_balance
        unallocated = (
            (subscription_remaining if sub_limit < UNLIMITED_SUBSCRIPTION else 0) + addon_available
        )
        total_available = total_remaining_in_projects + unallocated

        period_end = self._subscription_period_end(tenant)
        project_infos = [
            ProjectTokenInfo(
                project_id=str(p.id),
                company_name=p.company_name,
                tokens_allocated=int(p.tokens_allocated or 0),
                tokens_used=int(p.tokens_used or 0),
                tokens_remaining=self.project_remaining(p),
                is_stopped=self.project_is_stopped(p),
            )
            for p in projects
        ]

        return TokenSummary(
            subscription_limit=sub_limit if sub_limit < UNLIMITED_SUBSCRIPTION else 0,
            subscription_used=subscription_used,
            subscription_remaining=subscription_remaining if sub_limit < UNLIMITED_SUBSCRIPTION else 0,
            subscription_resets_at=period_end.isoformat() if period_end else None,
            addon_balance=addon_balance,
            addon_pool_locked=addon_locked,
            total_available=total_available,
            total_allocated=total_allocated,
            total_used=total_used,
            total_remaining_in_projects=total_remaining_in_projects,
            unallocated=unallocated,
            projects=project_infos,
        )

    def _subscription_room(self, tenant: Tenant, projects: list[ChatProject]) -> int:
        sub_limit = self.get_subscription_limit(tenant)
        if sub_limit >= UNLIMITED_SUBSCRIPTION:
            return UNLIMITED_SUBSCRIPTION
        pool = self.get_or_create_pool(tenant.id)
        sub_used = int(getattr(pool, "subscription_tokens_used", 0) or 0)
        sub_reserved = self._subscription_reserved_on_projects(projects)
        return max(0, sub_limit - sub_used - sub_reserved)

    def _log_reallocation(
        self,
        tenant_id: UUID,
        action: str,
        amount: int,
        *,
        from_project_id: UUID | None = None,
        to_project_id: UUID | None = None,
        note: str | None = None,
    ) -> None:
        self.db.add(
            ChatTokenReallocation(
                tenant_id=tenant_id,
                action=action,
                from_project_id=from_project_id,
                to_project_id=to_project_id,
                amount=amount,
                note=note,
            )
        )

    def maybe_expire_subscription_tokens(self, tenant_id: UUID, *, force: bool = False) -> bool:
        """Remove unused subscription-sourced allocation when billing period ends."""
        tenant = self._get_tenant(tenant_id)
        period_end = self._subscription_period_end(tenant)
        if not force and (not period_end or datetime.utcnow() < period_end):
            return False

        pool = self.get_or_create_pool(tenant_id)
        if not force and pool.last_subscription_expiry_at and period_end:
            if pool.last_subscription_expiry_at >= period_end:
                return False

        expired_total = 0
        for project in self._active_projects(tenant_id):
            sub_alloc = max(0, int(project.tokens_allocated or 0) - int(project.tokens_from_addon or 0))
            used_sub = min(int(project.tokens_used or 0), sub_alloc)
            sub_unused = max(0, sub_alloc - used_sub)
            if sub_unused > 0:
                project.tokens_allocated = int(project.tokens_allocated or 0) - sub_unused
                expired_total += sub_unused

        pool.last_subscription_expiry_at = datetime.utcnow()
        if expired_total > 0:
            self._log_reallocation(
                tenant_id,
                "expire",
                expired_total,
                note="Subscription period ended - unused subscription tokens removed",
            )
        self.db.commit()
        if expired_total > 0:
            logger.info("Expired %s subscription tokens for tenant %s", expired_total, tenant_id)
        return expired_total > 0

    def reset_for_new_entitlement(self, tenant_id: UUID) -> None:
        """
        New package purchase: fresh subscription token bucket for this entitlement.
        Preserves add-on pool balance; pauses add-on until subscription tokens are used up.
        Clears per-project allocation/usage from the prior package.
        """
        tenant = self._get_tenant(tenant_id)
        pool = self.get_or_create_pool(tenant_id)
        returned_addon = 0

        for project in self._active_projects(tenant_id):
            allocated = int(project.tokens_allocated or 0)
            used = int(project.tokens_used or 0)
            from_addon = int(project.tokens_from_addon or 0)
            unused = max(0, allocated - used)
            returned_addon += min(unused, from_addon)
            project.tokens_allocated = 0
            project.tokens_used = 0
            project.tokens_from_addon = 0

        pool.addon_balance = int(pool.addon_balance or 0) + returned_addon
        pool.subscription_tokens_used = 0
        pool.addon_pool_locked = int(pool.addon_balance or 0) > 0
        pool.last_subscription_expiry_at = datetime.utcnow()
        self._log_reallocation(
            tenant_id,
            "expire",
            0,
            note="New package - subscription tokens reset; add-on pool preserved until package tokens are used",
        )
        self.db.commit()
        logger.info("Reset chat subscription tokens for tenant %s (new entitlement)", tenant_id)

    def list_reallocations(
        self,
        tenant_id: UUID,
        *,
        project_id: Optional[UUID] = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        q = (
            self.db.query(ChatTokenReallocation)
            .filter(ChatTokenReallocation.tenant_id == tenant_id)
            .order_by(ChatTokenReallocation.created_at.desc())
        )
        if project_id is not None:
            pid = project_id
            q = q.filter(
                (ChatTokenReallocation.to_project_id == pid)
                | (ChatTokenReallocation.from_project_id == pid)
            )
        rows = q.limit(min(limit, 500)).all()

        project_names = {
            str(p.id): p.company_name
            for p in self.db.query(ChatProject).filter(ChatProject.tenant_id == tenant_id).all()
        }

        def _label(pid: Optional[UUID]) -> str:
            if not pid:
                return "Pool"
            return project_names.get(str(pid), "Unknown")

        return [
            {
                "id": str(r.id),
                "action": r.action,
                "from_project_id": str(r.from_project_id) if r.from_project_id else None,
                "to_project_id": str(r.to_project_id) if r.to_project_id else None,
                "from_label": _label(r.from_project_id),
                "to_label": _label(r.to_project_id),
                "amount": int(r.amount or 0),
                "note": r.note,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]

    def list_usage_entries(
        self,
        tenant_id: UUID,
        project_id: UUID,
        *,
        days: int = 90,
        limit: int = 200,
    ) -> tuple[list[dict[str, Any]], dict[str, int]]:
        since = datetime.utcnow() - timedelta(days=max(1, min(days, 365)))
        rows = (
            self.db.query(ChatTokenUsageLog)
            .filter(
                ChatTokenUsageLog.tenant_id == tenant_id,
                ChatTokenUsageLog.chat_project_id == project_id,
                ChatTokenUsageLog.created_at >= since,
            )
            .order_by(ChatTokenUsageLog.created_at.desc())
            .limit(min(limit, 500))
            .all()
        )
        totals = {"input_tokens": 0, "output_tokens": 0, "cache_tokens": 0, "total_tokens": 0}
        entries = []
        for row in rows:
            totals["input_tokens"] += int(row.input_tokens or 0)
            totals["output_tokens"] += int(row.output_tokens or 0)
            totals["cache_tokens"] += int(row.cache_tokens or 0)
            totals["total_tokens"] += int(row.total_tokens or 0)
            entries.append(
                {
                    "id": str(row.id),
                    "created_at": row.created_at.isoformat() if row.created_at else None,
                    "input_tokens": int(row.input_tokens or 0),
                    "output_tokens": int(row.output_tokens or 0),
                    "cache_tokens": int(row.cache_tokens or 0),
                    "total_tokens": int(row.total_tokens or 0),
                    "source": row.source or "subscription",
                    "channel": row.channel,
                }
            )
        return entries, totals

    def get_project_ledger(
        self,
        tenant_id: UUID,
        project_id: UUID,
        *,
        days: int = 90,
        usage_limit: int = 200,
        reallocation_limit: int = 100,
    ) -> dict[str, Any]:
        project = (
            self.db.query(ChatProject)
            .filter(ChatProject.id == project_id, ChatProject.tenant_id == tenant_id)
            .first()
        )
        if not project:
            raise ValueError("Chat project not found")
        usage_entries, usage_totals = self.list_usage_entries(
            tenant_id, project_id, days=days, limit=usage_limit
        )
        reallocations = self.list_reallocations(
            tenant_id, project_id=project_id, limit=reallocation_limit
        )
        return {
            "project_id": str(project_id),
            "company_name": project.company_name,
            "period_days": days,
            "usage_totals": usage_totals,
            "usage_entries": usage_entries,
            "reallocations": reallocations,
        }

    def allocate(self, tenant_id: UUID, project_id: UUID, amount: int) -> TokenSummary:
        if amount <= 0:
            raise ValueError("Amount must be positive")

        tenant = self._get_tenant(tenant_id)
        pool = self.get_or_create_pool(tenant_id)
        project = (
            self.db.query(ChatProject)
            .filter(ChatProject.id == project_id, ChatProject.tenant_id == tenant_id)
            .first()
        )
        if not project:
            raise ValueError("Chat project not found")

        projects = self._active_projects(tenant_id)
        sub_room = self._subscription_room(tenant, projects)
        from_sub = min(amount, sub_room)
        from_addon = amount - from_sub

        if from_addon > 0 and not self._addons_usable(tenant):
            raise ValueError(
                "Your subscription is not active. Renew your package to use add-on tokens."
            )

        if from_addon > 0 and bool(getattr(pool, "addon_pool_locked", False)):
            raise ValueError(
                "Use your package tokens first. Add-on tokens unlock after your subscription "
                "token allowance is fully used."
            )

        if from_addon > int(pool.addon_balance or 0):
            raise ValueError(
                f"Not enough tokens available. Subscription room: {sub_room}, "
                f"addon balance: {pool.addon_balance}, requested: {amount}"
            )

        project.tokens_allocated = int(project.tokens_allocated or 0) + amount
        project.tokens_from_addon = int(project.tokens_from_addon or 0) + from_addon
        pool.addon_balance = int(pool.addon_balance or 0) - from_addon
        self._log_reallocation(tenant_id, "allocate", amount, to_project_id=project_id)
        self.db.commit()
        return self.get_summary(tenant_id)

    def deallocate(self, tenant_id: UUID, project_id: UUID, amount: int) -> TokenSummary:
        if amount <= 0:
            raise ValueError("Amount must be positive")

        pool = self.get_or_create_pool(tenant_id)
        project = (
            self.db.query(ChatProject)
            .filter(ChatProject.id == project_id, ChatProject.tenant_id == tenant_id)
            .first()
        )
        if not project:
            raise ValueError("Chat project not found")

        releasable = min(
            amount,
            max(0, int(project.tokens_allocated or 0) - int(project.tokens_used or 0)),
        )
        if releasable <= 0:
            raise ValueError("No unused tokens to deallocate from this project")

        addon_return = min(releasable, int(project.tokens_from_addon or 0))
        project.tokens_from_addon = int(project.tokens_from_addon or 0) - addon_return
        project.tokens_allocated = int(project.tokens_allocated or 0) - releasable
        pool.addon_balance = int(pool.addon_balance or 0) + addon_return
        self._log_reallocation(tenant_id, "deallocate", releasable, from_project_id=project_id)
        self.db.commit()
        return self.get_summary(tenant_id)

    def reallocate(
        self,
        tenant_id: UUID,
        from_project_id: UUID,
        to_project_id: UUID,
        amount: int,
    ) -> TokenSummary:
        if from_project_id == to_project_id:
            raise ValueError("Source and destination must differ")
        pool = self.get_or_create_pool(tenant_id)
        from_proj = (
            self.db.query(ChatProject)
            .filter(ChatProject.id == from_project_id, ChatProject.tenant_id == tenant_id)
            .first()
        )
        if not from_proj:
            raise ValueError("Source project not found")
        releasable = min(
            amount,
            max(0, int(from_proj.tokens_allocated or 0) - int(from_proj.tokens_used or 0)),
        )
        if releasable <= 0:
            raise ValueError("No unused tokens to move from source project")
        self.deallocate(tenant_id, from_project_id, releasable)
        summary = self.allocate(tenant_id, to_project_id, releasable)
        self._log_reallocation(
            tenant_id,
            "reallocate",
            releasable,
            from_project_id=from_project_id,
            to_project_id=to_project_id,
        )
        self.db.commit()
        return summary

    def credit_addon(self, tenant_id: UUID, amount: int) -> TokenSummary:
        if amount <= 0:
            raise ValueError("Amount must be positive")
        tenant = self._get_tenant(tenant_id)
        pool = self.get_or_create_pool(tenant_id)
        pool.addon_balance = int(pool.addon_balance or 0) + amount
        self._sync_addon_pool_lock(tenant, pool)
        self.db.commit()
        return self.get_summary(tenant_id)

    def _cache_token_cost(self) -> int:
        from app.utils.provider_pricing import get_cache_token_cost

        return get_cache_token_cost(self.db)

    def record_usage(
        self,
        tenant: Tenant,
        project: ChatProject,
        *,
        input_tokens: int = 0,
        output_tokens: int = 0,
        cache_hit: bool = False,
        channel: str | None = None,
    ) -> int:
        if cache_hit:
            input_tokens = 0
            output_tokens = 0
            cache_tokens = self._cache_token_cost()
        else:
            cache_tokens = 0

        total = input_tokens + output_tokens + cache_tokens
        if total <= 0:
            return 0

        remaining = self.project_remaining(project)
        if remaining <= 0:
            return 0
        billed = min(total, remaining)

        project.tokens_used = int(project.tokens_used or 0) + billed

        if cache_hit and billed > 0:
            cache_tokens = billed
            input_tokens = 0
            output_tokens = 0
        elif billed < total:
            ratio = billed / total if total else 1
            input_tokens = int(input_tokens * ratio)
            output_tokens = billed - input_tokens - (cache_tokens if cache_hit else 0)
            if output_tokens < 0:
                output_tokens = 0
            cache_tokens = billed - input_tokens - output_tokens if cache_hit else 0

        addon_used_on_project = int(project.tokens_from_addon or 0)
        sub_limit = self.get_subscription_limit(tenant)
        sub_sourced = max(0, int(project.tokens_allocated or 0) - addon_used_on_project)
        used_before = int(project.tokens_used or 0) - billed
        sub_consumed_before = min(used_before, sub_sourced)
        sub_consumed_after = min(int(project.tokens_used or 0), sub_sourced)
        from_sub = sub_consumed_after - sub_consumed_before
        from_addon = billed - from_sub
        source = "addon" if from_addon >= from_sub and from_addon > 0 else "subscription"

        pool = self.get_or_create_pool(tenant.id)
        if from_sub > 0:
            pool.subscription_tokens_used = int(getattr(pool, "subscription_tokens_used", 0) or 0) + from_sub
            self._sync_addon_pool_lock(tenant, pool)

        self.db.add(
            ChatTokenUsageLog(
                tenant_id=tenant.id,
                chat_project_id=project.id,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cache_tokens=cache_tokens,
                total_tokens=billed,
                source=source,
                channel=channel,
            )
        )
        self.db.commit()

        try:
            from app.services.usage_service import UsageService

            UsageService(self.db).increment_tokens(
                tenant.id, billed, feature_key="embed_chat_widget"
            )
        except Exception as e:
            logger.warning("chat token: entitlement sync failed: %s", e)

        return billed

    def get_usage_report(
        self,
        tenant_id: UUID,
        *,
        project_id: Optional[UUID] = None,
        days: int = 30,
    ) -> dict[str, Any]:
        since = datetime.utcnow() - timedelta(days=max(1, min(days, 365)))
        q = self.db.query(ChatTokenUsageLog).filter(
            ChatTokenUsageLog.tenant_id == tenant_id,
            ChatTokenUsageLog.created_at >= since,
        )
        if project_id:
            q = q.filter(ChatTokenUsageLog.chat_project_id == project_id)

        rows = q.all()
        by_project: dict[str, dict[str, int]] = {}
        totals = {"input_tokens": 0, "output_tokens": 0, "cache_tokens": 0, "total_tokens": 0}

        for row in rows:
            pid = str(row.chat_project_id)
            if pid not in by_project:
                by_project[pid] = {
                    "input_tokens": 0,
                    "output_tokens": 0,
                    "cache_tokens": 0,
                    "total_tokens": 0,
                    "message_count": 0,
                }
            bucket = by_project[pid]
            bucket["input_tokens"] += int(row.input_tokens or 0)
            bucket["output_tokens"] += int(row.output_tokens or 0)
            bucket["cache_tokens"] += int(row.cache_tokens or 0)
            bucket["total_tokens"] += int(row.total_tokens or 0)
            bucket["message_count"] += 1
            totals["input_tokens"] += int(row.input_tokens or 0)
            totals["output_tokens"] += int(row.output_tokens or 0)
            totals["cache_tokens"] += int(row.cache_tokens or 0)
            totals["total_tokens"] += int(row.total_tokens or 0)

        project_names = {
            str(p.id): p.company_name
            for p in self.db.query(ChatProject)
            .filter(ChatProject.tenant_id == tenant_id)
            .all()
        }

        project_breakdown = [
            {
                "project_id": pid,
                "company_name": project_names.get(pid, "Unknown"),
                **stats,
            }
            for pid, stats in by_project.items()
        ]
        project_breakdown.sort(key=lambda x: x["total_tokens"], reverse=True)

        return {
            "period_days": days,
            "since": since.isoformat(),
            "totals": totals,
            "projects": project_breakdown,
        }

    @staticmethod
    def stopped_reply() -> str:
        return _STOPPED_REPLY
