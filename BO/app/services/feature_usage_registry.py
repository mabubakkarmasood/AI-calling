"""
Central feature usage registry - measure, limit, increment, enforce.

All catalog features should be registered in feature_usage_catalog.py.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any, Dict, Iterable, List, Optional, Tuple
from uuid import UUID

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from app.models.call import Call
from app.models.campaign import Campaign
from app.models.document import Document
from app.models.integration_activity import IntegrationActivity
from app.models.lead import Lead
from app.models.list import List as TenantList
from app.models.product import Product
from app.models.chat_project import ChatProject
from app.models.product_project import ProductProject
from app.models.tenant import Tenant
from app.models.tenant_entitlement_usage import TenantEntitlementUsage
from app.models.tenant_usage import TenantUsage
from app.models.user import User
from app.services.feature_usage_catalog import (
    CATALOG_FEATURE_KEYS,
    FEATURE_LIMIT_UNITS,
    FEATURE_USAGE_REGISTRY,
    FeatureUsageSpec,
    MeasureType,
)
from app.utils.full_platform import user_has_full_platform_access
from app.services.call_reconcile import ACTIVE_CALL_STATUSES
from app.utils.plan_limits import (
    effective_max_calls_per_month,
    feature_limit_unit,
    get_feature_limit_from_plan,
    is_minute_metered_voice,
    merge_feature_limits_from_builder,
)
from app.utils.voice_billing_rules import rules_for_call_direction

logger = logging.getLogger(__name__)

VOICE_JSON_KEYS = frozenset({"outbound_calling", "inbound_calling", "ivr_mode"})

_METERED_MEASURE_TYPES = frozenset(
    mt
    for mt in MeasureType
    if mt not in (MeasureType.BOOLEAN, MeasureType.NOT_TRACKED)
)


def tenant_has_active_paid_plan(tenant: Tenant) -> bool:
    """False after cancellation downgrade or never subscribed."""
    slug = (tenant.subscription_plan or "free").strip().lower()
    return slug not in ("", "free")


def _empty_plan_data() -> dict:
    return {
        "name": "",
        "price_monthly": 0,
        "max_calls_per_month": 0,
        "max_documents": 0,
        "features": [],
        "feature_limits": {},
    }


def _resolve_plan_data(tenant: Tenant, db: Session, snapshot_override: Optional[Dict[str, Any]] = None) -> dict:
    if snapshot_override and isinstance(snapshot_override, dict) and snapshot_override.get("plan_slug"):
        return snapshot_override
    snap = tenant.subscription_plan_snapshot
    if snap and isinstance(snap, dict) and snap.get("plan_slug"):
        return snap
    from app.api.billing import _get_plans_dict

    plans = _get_plans_dict(db)
    slug = tenant.subscription_plan
    if slug and slug in plans:
        return plans[slug]
    return _empty_plan_data()


def _parse_snapshot_period(snap: Optional[Dict[str, Any]]) -> Tuple[Optional[datetime], Optional[datetime]]:
    if not snap or not isinstance(snap, dict):
        return None, None
    raw = snap.get("captured_at")
    start: Optional[datetime] = None
    if isinstance(raw, str) and raw.strip():
        try:
            s = raw.strip().replace("Z", "+00:00")
            start = datetime.fromisoformat(s)
            if start.tzinfo:
                start = start.replace(tzinfo=None)
        except ValueError:
            pass
    if start is None:
        start = datetime.utcnow()
    months = snap.get("billing_period_months")
    try:
        m = int(months) if months is not None else 1
    except (TypeError, ValueError):
        m = 1
    if m < 1:
        m = 1
    end = start + timedelta(days=30 * m)
    return start, end


def _legacy_seed_from_month(db: Session, tenant_id: UUID) -> Dict[str, Any]:
    """Copy legacy TenantUsage counters into entitlement row fields."""
    month_year = datetime.utcnow().strftime("%Y-%m")
    leg = (
        db.query(TenantUsage)
        .filter(TenantUsage.tenant_id == tenant_id, TenantUsage.month_year == month_year)
        .first()
    )
    if not leg or (
        int(leg.calls_count or 0) == 0
        and int(leg.documents_count or 0) == 0
        and int(leg.tokens_used or 0) == 0
        and not (isinstance(leg.feature_usage_counts, dict) and leg.feature_usage_counts)
    ):
        leg = (
            db.query(TenantUsage)
            .filter(TenantUsage.tenant_id == tenant_id)
            .order_by(TenantUsage.month_year.desc())
            .first()
        )
    if not leg:
        return {
            "calls_count": 0,
            "documents_count": 0,
            "tokens_used": 0,
            "feature_usage_counts": {},
        }
    jc = dict(leg.feature_usage_counts or {}) if isinstance(leg.feature_usage_counts, dict) else {}
    calls = int(leg.calls_count or 0)
    if "outbound_calling" not in jc and "inbound_calling" not in jc and calls > 0:
        jc["outbound_calling"] = calls
        jc.setdefault("inbound_calling", 0)
    return {
        "calls_count": calls,
        "documents_count": int(leg.documents_count or 0),
        "tokens_used": int(leg.tokens_used or 0),
        "feature_usage_counts": jc,
    }


def _entitlement_row_is_empty(row: TenantEntitlementUsage) -> bool:
    jc = row.feature_usage_counts if isinstance(row.feature_usage_counts, dict) else {}
    return (
        int(row.calls_count or 0) == 0
        and int(row.documents_count or 0) == 0
        and int(row.tokens_used or 0) == 0
        and not jc
    )


class FeatureUsageRegistry:
    def __init__(self, db: Session):
        self.db = db

    def active_entitlement_id(self, tenant: Tenant) -> Optional[UUID]:
        eid = tenant.subscription_entitlement_id
        if eid:
            return eid
        snap = tenant.subscription_plan_snapshot if isinstance(tenant.subscription_plan_snapshot, dict) else None
        if snap and snap.get("entitlement_id"):
            try:
                return UUID(str(snap["entitlement_id"]))
            except ValueError:
                return None
        return None

    def get_or_create_entitlement_usage(
        self,
        tenant: Tenant,
        *,
        snap: Optional[Dict[str, Any]] = None,
    ) -> Optional[TenantEntitlementUsage]:
        eid = self.active_entitlement_id(tenant)
        if not eid:
            return None
        row = (
            self.db.query(TenantEntitlementUsage)
            .filter(
                TenantEntitlementUsage.tenant_id == tenant.id,
                TenantEntitlementUsage.entitlement_id == eid,
            )
            .first()
        )
        if row:
            snap_use = snap or (
                tenant.subscription_plan_snapshot if isinstance(tenant.subscription_plan_snapshot, dict) else None
            )
            if snap_use:
                from app.services.monthly_usage_buckets import maybe_rotate_monthly_bucket

                if maybe_rotate_monthly_bucket(row, snap_use):
                    self.db.commit()
                    self.db.refresh(row)
            return row
        snap = snap or (
            tenant.subscription_plan_snapshot if isinstance(tenant.subscription_plan_snapshot, dict) else None
        )
        start, end = _parse_snapshot_period(snap)
        seed = _legacy_seed_from_month(self.db, tenant.id)
        row = TenantEntitlementUsage(
            tenant_id=tenant.id,
            entitlement_id=eid,
            calls_count=seed["calls_count"],
            documents_count=seed["documents_count"],
            tokens_used=seed["tokens_used"],
            feature_usage_counts=seed["feature_usage_counts"],
            period_started_at=start,
            period_ends_at=end,
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def ensure_entitlement_usage_on_purchase(self, tenant: Tenant, snap: Dict[str, Any]) -> None:
        """Create empty entitlement usage row when a new package is applied."""
        try:
            eid = UUID(str(snap["entitlement_id"]))
        except (KeyError, ValueError, TypeError):
            return
        existing = (
            self.db.query(TenantEntitlementUsage)
            .filter(
                TenantEntitlementUsage.tenant_id == tenant.id,
                TenantEntitlementUsage.entitlement_id == eid,
            )
            .first()
        )
        if existing:
            return
        start, end = _parse_snapshot_period(snap)
        self.db.add(
            TenantEntitlementUsage(
                tenant_id=tenant.id,
                entitlement_id=eid,
                calls_count=0,
                documents_count=0,
                tokens_used=0,
                feature_usage_counts={},
                period_started_at=start,
                period_ends_at=end,
            )
        )

    def _period_bounds(
        self,
        tenant: Tenant,
        snap: Optional[Dict[str, Any]] = None,
    ) -> Tuple[datetime, datetime]:
        snap = snap or (
            tenant.subscription_plan_snapshot if isinstance(tenant.subscription_plan_snapshot, dict) else None
        )
        start, end = _parse_snapshot_period(snap)
        if start is None:
            start = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        if end is None:
            y, m = start.year, start.month
            if m == 12:
                end = datetime(y + 1, 1, 1)
            else:
                end = datetime(y, m + 1, 1)
        return start, end

    def _measure_period_window(
        self,
        tenant: Tenant,
        snap: Optional[Dict[str, Any]] = None,
    ) -> Tuple[datetime, datetime]:
        """ORM/integration counts for multi-month packages use the current 30-day month only."""
        snap = snap or (
            tenant.subscription_plan_snapshot if isinstance(tenant.subscription_plan_snapshot, dict) else None
        )
        from app.services.monthly_usage_buckets import (
            billing_period_months_from_snap,
            current_month_window_for_entitlement,
        )

        if snap and billing_period_months_from_snap(snap) > 1:
            ent = self.get_or_create_entitlement_usage(tenant, snap=snap)
            if ent:
                return current_month_window_for_entitlement(ent, snap)
        return self._period_bounds(tenant, snap)

    def _json_counts(self, tenant: Tenant) -> Dict[str, int]:
        ent = self.get_or_create_entitlement_usage(tenant)
        if ent and isinstance(ent.feature_usage_counts, dict):
            return {str(k): int(v or 0) for k, v in ent.feature_usage_counts.items() if isinstance(k, str)}
        month_year = datetime.utcnow().strftime("%Y-%m")
        legacy = (
            self.db.query(TenantUsage)
            .filter(TenantUsage.tenant_id == tenant.id, TenantUsage.month_year == month_year)
            .first()
        )
        if legacy and isinstance(legacy.feature_usage_counts, dict):
            return {str(k): int(v or 0) for k, v in legacy.feature_usage_counts.items() if isinstance(k, str)}
        return {}

    def _voice_seconds_used(
        self,
        tenant: Tenant,
        direction: str,
        *,
        snap: Optional[Dict[str, Any]] = None,
    ) -> int:
        """Sum Twilio-billable seconds for per_minute voice (all terminal attempts)."""
        start, end = self._measure_period_window(tenant, snap)
        terminal = ("completed", "no_answer", "busy", "failed", "voicemail")
        legacy_talk = case(
            (
                (Call.status == "completed")
                & Call.started_at.isnot(None)
                & Call.duration.isnot(None)
                & (Call.duration > 0),
                Call.duration,
            ),
            else_=0,
        )
        billable = func.coalesce(Call.twilio_billable_duration_sec, legacy_talk)
        secs = (
            self.db.query(func.coalesce(func.sum(billable), 0))
            .filter(
                Call.tenant_id == tenant.id,
                Call.direction == direction,
                Call.created_at >= start,
                Call.created_at < end,
                Call.status.in_(terminal),
            )
            .scalar()
        )
        return max(0, int(secs or 0))

    def _inbound_active_talk_seconds(
        self,
        tenant: Tenant,
        *,
        snap: Optional[Dict[str, Any]] = None,
    ) -> int:
        """Elapsed talk time on non-terminal inbound calls (entitlement window)."""
        start, end = self._measure_period_window(tenant, snap)
        now = datetime.utcnow()
        rows = (
            self.db.query(Call)
            .filter(
                Call.tenant_id == tenant.id,
                Call.direction == "inbound",
                Call.status.in_(ACTIVE_CALL_STATUSES),
                Call.created_at >= start,
                Call.created_at < end,
            )
            .all()
        )
        total = 0
        for call in rows:
            if call.started_at:
                total += max(0, int((now - call.started_at).total_seconds()))
            elif call.created_at:
                total += max(0, int((now - call.created_at).total_seconds()))
        return total

    def _inbound_minute_meter_seconds(
        self,
        tenant: Tenant,
        *,
        snap: Optional[Dict[str, Any]] = None,
    ) -> int:
        """Terminal billable + in-flight inbound talk for per-minute cap checks."""
        return self._voice_seconds_used(tenant, "inbound", snap=snap) + self._inbound_active_talk_seconds(
            tenant, snap=snap
        )

    def _voice_split(
        self,
        tenant: Tenant,
        *,
        snap: Optional[Dict[str, Any]] = None,
    ) -> Tuple[int, int, int]:
        plan = _resolve_plan_data(tenant, self.db, snap)
        ob: Optional[int] = None
        ib: Optional[int] = None
        if is_minute_metered_voice(plan, "outbound_calling"):
            ob = self._voice_seconds_used(tenant, "outbound", snap=snap)
        if is_minute_metered_voice(plan, "inbound_calling"):
            ib = self._voice_seconds_used(tenant, "inbound", snap=snap)

        jc = self._json_counts(tenant)
        ent = self.get_or_create_entitlement_usage(tenant)
        total_calls = int(ent.calls_count) if ent else 0
        if not ent:
            month_year = datetime.utcnow().strftime("%Y-%m")
            leg = (
                self.db.query(TenantUsage)
                .filter(TenantUsage.tenant_id == tenant.id, TenantUsage.month_year == month_year)
                .first()
            )
            total_calls = int(leg.calls_count) if leg else 0
        if ob is None or ib is None:
            if "outbound_calling" in jc or "inbound_calling" in jc or "ivr_mode" in jc:
                return (
                    ob if ob is not None else max(0, int(jc.get("outbound_calling", 0))),
                    ib if ib is not None else max(0, int(jc.get("inbound_calling", 0))),
                    max(0, int(jc.get("ivr_mode", 0))),
                )
            return (
                ob if ob is not None else max(0, total_calls),
                ib if ib is not None else 0,
                0,
            )
        return max(0, ob), max(0, ib), max(0, int(jc.get("ivr_mode", 0)))

    def _orm_count(
        self,
        tenant_id: UUID,
        table: str,
        start: datetime,
        end: datetime,
        *,
        campaign_type: Optional[str] = None,
    ) -> int:
        if table == "campaigns":
            q = self.db.query(Campaign).filter(
                Campaign.tenant_id == tenant_id,
                Campaign.created_at >= start,
                Campaign.created_at < end,
            )
            if campaign_type:
                q = q.filter(Campaign.campaign_type == campaign_type)
            return q.count()
        if table == "leads":
            return (
                self.db.query(Lead)
                .filter(Lead.tenant_id == tenant_id, Lead.created_at >= start, Lead.created_at < end)
                .count()
            )
        if table == "lists":
            return (
                self.db.query(TenantList)
                .filter(TenantList.tenant_id == tenant_id, TenantList.created_at >= start, TenantList.created_at < end)
                .count()
            )
        if table == "products":
            return (
                self.db.query(Product)
                .filter(Product.tenant_id == tenant_id, Product.created_at >= start, Product.created_at < end)
                .count()
            )
        return 0

    def _integration_count(
        self,
        tenant_id: UUID,
        provider: str,
        start: datetime,
        end: datetime,
    ) -> int:
        return (
            self.db.query(func.coalesce(func.sum(IntegrationActivity.record_count), 0))
            .filter(
                IntegrationActivity.tenant_id == tenant_id,
                IntegrationActivity.integration == provider,
                IntegrationActivity.created_at >= start,
                IntegrationActivity.created_at < end,
            )
            .scalar()
            or 0
        )

    def _calls_table_measure(
        self,
        tenant_id: UUID,
        mode: str,
        start: datetime,
        end: datetime,
    ) -> int:
        base = self.db.query(Call).filter(
            Call.tenant_id == tenant_id,
            Call.created_at >= start,
            Call.created_at < end,
        )
        if mode == "with_recording":
            return base.filter(Call.recording_url.isnot(None), Call.recording_url != "").count()
        if mode == "with_ai_notes":
            return base.filter(Call.ai_notes.isnot(None)).count()
        if mode == "minutes_outbound":
            terminal = ("completed", "no_answer", "busy", "failed", "voicemail")
            legacy_talk = case(
                (
                    (Call.status == "completed")
                    & Call.started_at.isnot(None)
                    & Call.duration.isnot(None)
                    & (Call.duration > 0),
                    Call.duration,
                ),
                else_=0,
            )
            billable = func.coalesce(Call.twilio_billable_duration_sec, legacy_talk)
            secs = (
                base.filter(Call.direction == "outbound", Call.status.in_(terminal))
                .with_entities(func.coalesce(func.sum(billable), 0))
                .scalar()
            )
            return int((secs or 0) // 60)
        if mode == "minutes_inbound":
            terminal = ("completed", "no_answer", "busy", "failed", "voicemail")
            legacy_talk = case(
                (
                    (Call.status == "completed")
                    & Call.started_at.isnot(None)
                    & Call.duration.isnot(None)
                    & (Call.duration > 0),
                    Call.duration,
                ),
                else_=0,
            )
            billable = func.coalesce(Call.twilio_billable_duration_sec, legacy_talk)
            secs = (
                base.filter(Call.direction == "inbound", Call.status.in_(terminal))
                .with_entities(func.coalesce(func.sum(billable), 0))
                .scalar()
            )
            return int((secs or 0) // 60)
        if mode == "follow_up_outbound":
            from app.utils.follow_up_call_metering import FOLLOWUP_CAMPAIGN_TYPE, FOLLOW_UP_CALL_TYPE

            followup_campaign_ids = select(Campaign.id).where(
                Campaign.tenant_id == tenant_id,
                Campaign.campaign_type == FOLLOWUP_CAMPAIGN_TYPE,
            )
            return (
                base.filter(
                    Call.direction == "outbound",
                    Call.status != "failed",
                    Call.vapi_call_id.isnot(None),
                    Call.vapi_call_id != "",
                    or_(
                        Call.call_type == FOLLOW_UP_CALL_TYPE,
                        Call.campaign_id.in_(followup_campaign_ids),
                    ),
                ).count()
            )
        return base.count()

    def _document_count(
        self,
        tenant_id: UUID,
        knowledge_base_type: str,
        start: datetime,
        end: datetime,
    ) -> int:
        q = self.db.query(Document).filter(
            Document.tenant_id == tenant_id,
            Document.created_at >= start,
            Document.created_at < end,
        )
        if knowledge_base_type == "chat_support":
            return q.filter(Document.knowledge_base_type == "chat_support").count()
        if knowledge_base_type == "ecommerce":
            return q.filter(Document.knowledge_base_type == "ecommerce").count()
        from sqlalchemy import or_

        return q.filter(
            or_(Document.knowledge_base_type == "calling", Document.knowledge_base_type.is_(None))
        ).count()

    def measure_usage(
        self,
        tenant: Tenant,
        feature_key: str,
        *,
        snap: Optional[Dict[str, Any]] = None,
    ) -> int:
        spec = FEATURE_USAGE_REGISTRY.get(feature_key)
        if not spec:
            return 0
        start, end = self._measure_period_window(tenant, snap)
        jc = self._json_counts(tenant)
        ent = self.get_or_create_entitlement_usage(tenant)

        mt = spec.measure_type
        if feature_key == "chat_projects":
            return (
                self.db.query(ChatProject)
                .filter(ChatProject.tenant_id == tenant.id, ChatProject.status == "active")
                .count()
            )
        if feature_key == "product_projects":
            return (
                self.db.query(ProductProject)
                .filter(ProductProject.tenant_id == tenant.id, ProductProject.status == "active")
                .count()
            )
        if mt == MeasureType.VOICE_OUTBOUND:
            ob, _, _ = self._voice_split(tenant, snap=snap)
            return ob
        if mt == MeasureType.VOICE_INBOUND:
            _, ib, _ = self._voice_split(tenant, snap=snap)
            return ib
        if mt == MeasureType.VOICE_IVR:
            _, _, ivr = self._voice_split(tenant, snap=snap)
            return ivr
        if mt == MeasureType.ORM_CREATE_COUNT:
            if spec.orm_table:
                return self._orm_count(tenant.id, spec.orm_table, start, end)
            return 0
        if mt == MeasureType.JSON_COUNTER:
            return max(0, int(jc.get(feature_key, 0)))
        if mt == MeasureType.DOCUMENTS:
            if feature_key == "knowledge_base_calling":
                return self._document_count(tenant.id, "calling", start, end)
            if feature_key == "knowledge_base_chat":
                return self._document_count(tenant.id, "chat_support", start, end)
            if feature_key == "knowledge_base_ecommerce":
                return self._document_count(tenant.id, "ecommerce", start, end)
            if ent:
                return int(ent.documents_count or 0)
            return 0
        if mt == MeasureType.TOKENS:
            per_key = max(0, int(jc.get(feature_key, 0)))
            if per_key > 0:
                return per_key
            if feature_key == "embed_chat_widget" and ent:
                return int(ent.tokens_used or 0)
            return 0
        if mt == MeasureType.INTEGRATION_EVENTS and spec.integration_provider:
            return int(self._integration_count(tenant.id, spec.integration_provider, start, end))
        if mt == MeasureType.PRODUCT_COUNT:
            return (
                self.db.query(Product)
                .filter(Product.tenant_id == tenant.id)
                .count()
            )
        if mt == MeasureType.CALLS_TABLE and spec.calls_table_mode:
            return self._calls_table_measure(tenant.id, spec.calls_table_mode, start, end)
        if mt in (MeasureType.BOOLEAN, MeasureType.NOT_TRACKED):
            return 0
        return 0

    def get_limit(
        self,
        tenant: Tenant,
        feature_key: str,
        *,
        snap: Optional[Dict[str, Any]] = None,
        plan: Optional[dict] = None,
    ) -> Optional[int]:
        package_lim = self.get_package_only_limit(tenant, feature_key, snap=snap, plan=plan)
        extra = 0
        credits = getattr(tenant, "addon_credits", None)
        if isinstance(credits, dict):
            extra = int(credits.get(feature_key) or 0)
        if package_lim is not None and package_lim > 0:
            return int(package_lim) + extra
        if extra > 0:
            return extra
        return package_lim

    def get_package_only_limit(
        self,
        tenant: Tenant,
        feature_key: str,
        *,
        snap: Optional[Dict[str, Any]] = None,
        plan: Optional[dict] = None,
    ) -> Optional[int]:
        """Package/subscription allowance only (excludes add-on credits)."""
        plan = plan or _resolve_plan_data(tenant, self.db, snap)
        lim = get_feature_limit_from_plan(plan, feature_key)
        if lim is not None and lim > 0:
            if is_minute_metered_voice(plan, feature_key):
                return int(lim) * 60
            return int(lim)
        if feature_key in ("outbound_calling", "inbound_calling"):
            if is_minute_metered_voice(plan, feature_key):
                return None
            cap = int(plan.get("max_calls_per_month") or 0)
            return cap if cap > 0 else None
        if feature_key in (
            "knowledge_base_calling",
            "knowledge_base_chat",
            "knowledge_base_ecommerce",
        ):
            cap = int(plan.get("max_documents") or 0)
            return cap if cap > 0 else None
        return None

    def usage_for_entitlement(
        self,
        tenant: Tenant,
        plan_feature_keys: Optional[Iterable[str]] = None,
        *,
        snap: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, int]:
        keys: List[str] = sorted(set(plan_feature_keys or []) | set(CATALOG_FEATURE_KEYS))
        out: Dict[str, int] = {}
        for fk in keys:
            fk = str(fk).strip()
            if not fk:
                continue
            out[fk] = self.measure_usage(tenant, fk, snap=snap)
        return out

    def get_entitlement_usage_row(
        self,
        tenant_id: UUID,
        entitlement_id: UUID,
    ) -> Optional[TenantEntitlementUsage]:
        return (
            self.db.query(TenantEntitlementUsage)
            .filter(
                TenantEntitlementUsage.tenant_id == tenant_id,
                TenantEntitlementUsage.entitlement_id == entitlement_id,
            )
            .first()
        )

    def get_usage_aggregates_for_entitlement_id(
        self,
        tenant: Tenant,
        entitlement_id: UUID,
    ) -> Dict[str, Any]:
        """
        Frozen usage for a past package (suspended order). Uses only stored entitlement counters -
        does not re-query live ORM tables (avoids attributing Package 2 activity to Package 1).
        """
        ent = self.get_entitlement_usage_row(tenant.id, entitlement_id)
        if not ent:
            return {
                "calls_used": 0,
                "documents_used": 0,
                "tokens_used": 0,
                "feature_usage_counts": {},
                "features": {},
                "entitlement_id": str(entitlement_id),
                "period_started_at": None,
                "period_ends_at": None,
                "usage_frozen": True,
            }
        jc = (
            {str(k): int(v or 0) for k, v in ent.feature_usage_counts.items() if isinstance(k, str)}
            if isinstance(ent.feature_usage_counts, dict)
            else {}
        )
        ob = max(0, int(jc.get("outbound_calling", 0)))
        ib = max(0, int(jc.get("inbound_calling", 0)))
        ivr = max(0, int(jc.get("ivr_mode", 0)))
        total_calls = int(ent.calls_count or 0)
        if ob == 0 and ib == 0 and ivr == 0 and total_calls > 0:
            ob = total_calls
        feats: Dict[str, int] = dict(jc)
        feats["outbound_calling"] = ob
        feats.setdefault("inbound_calling", ib)
        feats.setdefault("ivr_mode", ivr)
        docs = max(0, int(jc.get("knowledge_base_calling", 0)))
        if docs == 0:
            docs = int(ent.documents_count or 0)
        feats["knowledge_base_calling"] = docs
        if "knowledge_base_chat" not in feats:
            feats["knowledge_base_chat"] = max(0, int(jc.get("knowledge_base_chat", 0)))
        for fk in CATALOG_FEATURE_KEYS:
            feats.setdefault(fk, max(0, int(jc.get(fk, 0))))
        return {
            "calls_used": total_calls,
            "documents_used": docs,
            "tokens_used": int(ent.tokens_used or 0),
            "feature_usage_counts": dict(jc),
            "features": feats,
            "entitlement_id": str(entitlement_id),
            "period_started_at": ent.period_started_at.isoformat() if ent.period_started_at else None,
            "period_ends_at": ent.period_ends_at.isoformat() if ent.period_ends_at else None,
            "usage_frozen": True,
        }

    def get_usage_aggregates(self, tenant: Tenant) -> Dict[str, Any]:
        """Calls/docs/tokens + feature map for admin UI and settlement."""
        ent = self.get_or_create_entitlement_usage(tenant)
        if ent:
            feats = self.usage_for_entitlement(tenant, CATALOG_FEATURE_KEYS)
            calling_docs = self.measure_usage(tenant, "knowledge_base_calling")
            return {
                "calls_used": int(ent.calls_count or 0),
                "documents_used": calling_docs,
                "tokens_used": int(ent.tokens_used or 0),
                "feature_usage_counts": dict(ent.feature_usage_counts or {}),
                "features": feats,
                "entitlement_id": str(ent.entitlement_id),
                "period_started_at": ent.period_started_at.isoformat() if ent.period_started_at else None,
                "period_ends_at": ent.period_ends_at.isoformat() if ent.period_ends_at else None,
                "usage_frozen": False,
            }
        month_year = datetime.utcnow().strftime("%Y-%m")
        leg = (
            self.db.query(TenantUsage)
            .filter(TenantUsage.tenant_id == tenant.id, TenantUsage.month_year == month_year)
            .first()
        )
        calls = int(leg.calls_count or 0) if leg else 0
        feats = self.usage_for_entitlement(tenant, CATALOG_FEATURE_KEYS)
        return {
            "calls_used": calls,
            "documents_used": int(leg.documents_count or 0) if leg else 0,
            "tokens_used": int(leg.tokens_used or 0) if leg else 0,
            "feature_usage_counts": dict(leg.feature_usage_counts or {}) if leg else {},
            "features": feats,
            "entitlement_id": None,
            "period_started_at": None,
            "period_ends_at": None,
            "usage_frozen": False,
        }

    def check_call_limit(self, tenant_id: UUID) -> Tuple[bool, Optional[str], Optional[int], Optional[int]]:
        """Outbound/global voice cap before placing a call."""
        tenant = self.db.query(Tenant).filter(Tenant.id == tenant_id).first()
        if not tenant:
            return False, "Tenant not found", None, None
        if self._tenant_bypasses_limits(tenant_id):
            agg = self.get_usage_aggregates(tenant)
            return True, None, agg["calls_used"], None

        if not tenant_has_active_paid_plan(tenant):
            agg = self.get_usage_aggregates(tenant)
            return (
                False,
                "Your subscription is not active. Subscribe on Billing to place calls.",
                int(agg["calls_used"]),
                0,
            )

        plan = _resolve_plan_data(tenant, self.db)
        allowed, msg, cur, lim = self.check_allowed(tenant_id, "outbound_calling")
        if not allowed:
            return False, msg, cur, lim

        if is_minute_metered_voice(plan, "outbound_calling"):
            return True, None, cur, lim

        max_calls = effective_max_calls_per_month(plan)
        agg = self.get_usage_aggregates(tenant)
        total = int(agg["calls_used"])
        if max_calls <= 0:
            return (
                False,
                "Your plan does not include outbound calls. Please upgrade on Billing.",
                total,
                0,
            )
        if total >= max_calls:
            return (
                False,
                (
                    f"Your monthly call limit has been reached ({total}/{max_calls} calls used). "
                    "Please upgrade your plan to continue making calls."
                ),
                total,
                max_calls,
            )
        return True, None, total, max_calls if max_calls > 0 else lim

    def check_inbound_call_limit(
        self,
        tenant_id: UUID,
        *,
        ivr: bool = False,
    ) -> Tuple[bool, Optional[str], Optional[int], Optional[int]]:
        """Inbound voice cap before answering Twilio (no outbound pool fallback)."""
        tenant = self.db.query(Tenant).filter(Tenant.id == tenant_id).first()
        if not tenant:
            return False, "Tenant not found", None, None
        if self._tenant_bypasses_limits(tenant_id):
            cur = self.measure_usage(tenant, "inbound_calling")
            return True, None, cur, None

        if not tenant_has_active_paid_plan(tenant):
            return (
                False,
                "Your subscription is not active. Subscribe on Billing to receive calls.",
                0,
                0,
            )

        plan = _resolve_plan_data(tenant, self.db)
        if is_minute_metered_voice(plan, "inbound_calling"):
            secs = self._inbound_minute_meter_seconds(tenant)
            allowed, msg, cur, lim = self.check_allowed(
                tenant_id,
                "inbound_calling",
                current_override=secs,
            )
            if not allowed:
                return allowed, msg, cur, lim
            if lim is not None and lim > 0:
                rules = rules_for_call_direction(self.db, "inbound")
                min_sec = max(1, int(rules.min_billable_sec))
                if secs + min_sec > int(lim):
                    lim_min = max(1, int(lim) // 60)
                    return (
                        False,
                        (
                            f"Your inbound calling allowance is used up "
                            f"({secs}s of {lim_min} min). Please upgrade your plan."
                        ),
                        secs,
                        lim,
                    )
            if ivr:
                allowed_ivr, msg_ivr, cur_ivr, lim_ivr = self.check_allowed(tenant_id, "ivr_mode")
                if not allowed_ivr:
                    return allowed_ivr, msg_ivr, cur_ivr, lim_ivr
            return True, None, secs, lim

        voice_feature = "ivr_mode" if ivr else "inbound_calling"
        allowed, msg, cur, lim = self.check_allowed(tenant_id, voice_feature)
        return allowed, msg, cur, lim

    def check_document_limit(self, tenant_id: UUID) -> Tuple[bool, Optional[str], Optional[int], Optional[int]]:
        tenant = self.db.query(Tenant).filter(Tenant.id == tenant_id).first()
        if not tenant:
            return False, "Tenant not found", None, None
        if self._tenant_bypasses_limits(tenant_id):
            agg = self.get_usage_aggregates(tenant)
            return True, None, agg["documents_used"], None
        allowed, msg, cur, lim = self.check_allowed(tenant_id, "knowledge_base_calling")
        if not allowed:
            return (
                False,
                msg
                or (
                    f"Your document limit has been reached ({cur}/{lim} documents). "
                    "Please upgrade your plan to upload more documents."
                ),
                cur,
                lim,
            )
        return True, None, cur, lim

    def _increment_legacy_json(self, tenant_id: UUID, feature_key: str, delta: int) -> None:
        month_year = datetime.utcnow().strftime("%Y-%m")
        usage = (
            self.db.query(TenantUsage)
            .filter(TenantUsage.tenant_id == tenant_id, TenantUsage.month_year == month_year)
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
        d = dict(usage.feature_usage_counts) if isinstance(usage.feature_usage_counts, dict) else {}
        d[feature_key] = int(d.get(feature_key, 0) or 0) + int(delta)
        usage.feature_usage_counts = d
        usage.updated_at = datetime.utcnow()
        self.db.commit()

    def _increment_legacy_documents(self, tenant_id: UUID, count: int) -> None:
        month_year = datetime.utcnow().strftime("%Y-%m")
        usage = (
            self.db.query(TenantUsage)
            .filter(TenantUsage.tenant_id == tenant_id, TenantUsage.month_year == month_year)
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
        usage.documents_count = int(usage.documents_count or 0) + count
        usage.updated_at = datetime.utcnow()
        self.db.commit()

    def _increment_legacy_tokens(self, tenant_id: UUID, tokens: int) -> None:
        month_year = datetime.utcnow().strftime("%Y-%m")
        usage = (
            self.db.query(TenantUsage)
            .filter(TenantUsage.tenant_id == tenant_id, TenantUsage.month_year == month_year)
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
        usage.tokens_used = int(usage.tokens_used or 0) + tokens
        usage.updated_at = datetime.utcnow()
        self.db.commit()

    def _tenant_bypasses_limits(self, tenant_id: UUID) -> bool:
        users = self.db.query(User).filter(User.tenant_id == tenant_id).all()
        return any(user_has_full_platform_access(u) for u in users)

    def _paid_access_denial(
        self,
        tenant: Tenant,
        feature_key: str,
    ) -> Optional[Tuple[bool, str, int, Optional[int]]]:
        if self._tenant_bypasses_limits(tenant.id):
            return None
        from app.utils.subscription_access import subscription_access_revoked

        if subscription_access_revoked(self.db, tenant):
            return (
                False,
                "Your subscription was cancelled. Choose a package to continue.",
                0,
                0,
            )
        if tenant_has_active_paid_plan(tenant):
            return None
        spec = FEATURE_USAGE_REGISTRY.get(feature_key)
        if spec and spec.measure_type in _METERED_MEASURE_TYPES:
            label = feature_key.replace("_", " ")
            return (
                False,
                f"Your subscription is not active. Subscribe on Billing to use {label}.",
                0,
                0,
            )
        return None

    def check_allowed(
        self,
        tenant_id: UUID,
        feature_key: str,
        *,
        current_override: Optional[int] = None,
    ) -> Tuple[bool, Optional[str], int, Optional[int]]:
        tenant = self.db.query(Tenant).filter(Tenant.id == tenant_id).first()
        if not tenant:
            return False, "Tenant not found", 0, None
        paid_denial = self._paid_access_denial(tenant, feature_key)
        if paid_denial:
            return paid_denial
        current = (
            current_override
            if current_override is not None
            else self.measure_usage(tenant, feature_key)
        )
        if self._tenant_bypasses_limits(tenant_id):
            return True, None, current, None
        limit = self.get_limit(tenant, feature_key)
        if limit == 0:
            label = FEATURE_USAGE_REGISTRY.get(feature_key)
            name = label.key.replace("_", " ") if label else feature_key
            return (
                False,
                f"Your plan does not include {name}. Please upgrade on Billing.",
                current,
                0,
            )
        if limit is not None and current >= limit:
            label = FEATURE_USAGE_REGISTRY.get(feature_key)
            name = label.key.replace("_", " ") if label else feature_key
            plan = _resolve_plan_data(tenant, self.db)
            if is_minute_metered_voice(plan, feature_key):
                lim_min = max(1, int(limit) // 60)
                if feature_key == "inbound_calling":
                    msg = (
                        f"Your inbound calling allowance is used up "
                        f"({current}s of {lim_min} min). Please upgrade your plan."
                    )
                else:
                    msg = (
                        f"Your outbound calling allowance is used up "
                        f"({current}s of {lim_min} min). Please upgrade your plan."
                    )
            else:
                unit = feature_limit_unit(plan, feature_key)
                msg = (
                    f"Your {name} limit has been reached ({current}/{limit} {unit}). "
                    "Please upgrade your plan."
                )
            return False, msg, current, limit
        return True, None, current, limit

    def _sync_legacy_month_row(self, tenant_id: UUID, ent: TenantEntitlementUsage) -> None:
        month_year = datetime.utcnow().strftime("%Y-%m")
        leg = (
            self.db.query(TenantUsage)
            .filter(TenantUsage.tenant_id == tenant_id, TenantUsage.month_year == month_year)
            .first()
        )
        if not leg:
            leg = TenantUsage(
                tenant_id=tenant_id,
                month_year=month_year,
                calls_count=0,
                documents_count=0,
                tokens_used=0,
                feature_usage_counts={},
            )
            self.db.add(leg)
        leg.calls_count = ent.calls_count
        leg.documents_count = ent.documents_count
        leg.tokens_used = ent.tokens_used
        leg.feature_usage_counts = dict(ent.feature_usage_counts or {})
        leg.updated_at = datetime.utcnow()

    def _increment_legacy_month_voice(
        self,
        tenant_id: UUID,
        *,
        direction: str,
        ivr: bool,
        count: int,
    ) -> None:
        month_year = datetime.utcnow().strftime("%Y-%m")
        usage = (
            self.db.query(TenantUsage)
            .filter(TenantUsage.tenant_id == tenant_id, TenantUsage.month_year == month_year)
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
        d = dict(usage.feature_usage_counts) if isinstance(usage.feature_usage_counts, dict) else {}
        usage.calls_count = int(usage.calls_count or 0) + count
        if ivr and direction == "inbound":
            d["ivr_mode"] = int(d.get("ivr_mode", 0) or 0) + count
        elif direction == "inbound":
            d["inbound_calling"] = int(d.get("inbound_calling", 0) or 0) + count
        else:
            d["outbound_calling"] = int(d.get("outbound_calling", 0) or 0) + count
        usage.feature_usage_counts = d
        usage.updated_at = datetime.utcnow()
        self.db.commit()

    def increment_voice(
        self,
        tenant_id: UUID,
        *,
        direction: str = "outbound",
        ivr: bool = False,
        count: int = 1,
    ) -> None:
        tenant = self.db.query(Tenant).filter(Tenant.id == tenant_id).first()
        if not tenant:
            return
        plan = _resolve_plan_data(tenant, self.db)
        if direction == "outbound" and is_minute_metered_voice(plan, "outbound_calling"):
            return
        if direction == "inbound" and not ivr and is_minute_metered_voice(plan, "inbound_calling"):
            return
        ent = self.get_or_create_entitlement_usage(tenant)
        if not ent:
            self._increment_legacy_month_voice(tenant_id, direction=direction, ivr=ivr, count=count)
            return

        d = dict(ent.feature_usage_counts) if isinstance(ent.feature_usage_counts, dict) else {}
        fk = "ivr_mode" if ivr and direction == "inbound" else ("inbound_calling" if direction == "inbound" else "outbound_calling")
        current = int(d.get(fk, 0) or 0)
        package_lim = self.get_package_only_limit(tenant, fk)
        if package_lim is None:
            apply_count = count
        else:
            room = max(0, int(package_lim) - current)
            from_pkg = min(count, room)
            from_addon = count - from_pkg
            if from_addon > 0:
                from app.services.addon_entitlement_usage import (
                    addons_usable_for_tenant,
                    debit_tenant_addon_credit,
                )

                if not addons_usable_for_tenant(self.db, tenant) or not debit_tenant_addon_credit(
                    self.db, tenant, fk, from_addon
                ):
                    if from_pkg <= 0:
                        return
                    apply_count = from_pkg
                else:
                    apply_count = count
            else:
                apply_count = from_pkg

        ent.calls_count = int(ent.calls_count or 0) + apply_count
        if ivr and direction == "inbound":
            d["ivr_mode"] = int(d.get("ivr_mode", 0) or 0) + apply_count
        elif direction == "inbound":
            d["inbound_calling"] = int(d.get("inbound_calling", 0) or 0) + apply_count
        else:
            d["outbound_calling"] = int(d.get("outbound_calling", 0) or 0) + apply_count
        if "outbound_calling" not in d and "inbound_calling" not in d and "ivr_mode" not in d:
            d["outbound_calling"] = int(ent.calls_count or 0)
        ent.feature_usage_counts = d
        ent.updated_at = datetime.utcnow()
        self._sync_legacy_month_row(tenant_id, ent)
        self.db.commit()

    def increment_json_counter(self, tenant_id: UUID, feature_key: str, delta: int = 1) -> None:
        if delta == 0:
            return
        tenant = self.db.query(Tenant).filter(Tenant.id == tenant_id).first()
        if not tenant:
            return
        ent = self.get_or_create_entitlement_usage(tenant)
        if ent:
            d = dict(ent.feature_usage_counts) if isinstance(ent.feature_usage_counts, dict) else {}
            current = int(d.get(feature_key, 0) or 0)
            package_lim = self.get_package_only_limit(tenant, feature_key)
            if package_lim is None:
                d[feature_key] = current + int(delta)
            else:
                room = max(0, int(package_lim) - current)
                from_pkg = min(int(delta), room)
                from_addon = int(delta) - from_pkg
                if from_pkg:
                    d[feature_key] = current + from_pkg
                if from_addon:
                    from app.services.addon_entitlement_usage import (
                        addons_usable_for_tenant,
                        debit_tenant_addon_credit,
                    )

                    if not addons_usable_for_tenant(self.db, tenant) or not debit_tenant_addon_credit(
                        self.db, tenant, feature_key, from_addon
                    ):
                        if from_pkg:
                            ent.feature_usage_counts = d
                            ent.updated_at = datetime.utcnow()
                            self._sync_legacy_month_row(tenant_id, ent)
                            self.db.commit()
                        return
            ent.feature_usage_counts = d
            ent.updated_at = datetime.utcnow()
            self._sync_legacy_month_row(tenant_id, ent)
            self.db.commit()
            return
        self._increment_legacy_json(tenant_id, feature_key, delta)

    def increment_documents(self, tenant_id: UUID, count: int = 1) -> None:
        tenant = self.db.query(Tenant).filter(Tenant.id == tenant_id).first()
        if not tenant:
            return
        fk = "knowledge_base_calling"
        ent = self.get_or_create_entitlement_usage(tenant)
        if ent:
            package_lim = self.get_package_only_limit(tenant, fk)
            current = int(ent.documents_count or 0)
            if package_lim is None:
                ent.documents_count = current + count
            else:
                room = max(0, int(package_lim) - current)
                from_pkg = min(count, room)
                from_addon = count - from_pkg
                if from_pkg:
                    ent.documents_count = current + from_pkg
                if from_addon:
                    from app.services.addon_entitlement_usage import (
                        addons_usable_for_tenant,
                        debit_tenant_addon_credit,
                    )

                    if not addons_usable_for_tenant(self.db, tenant) or not debit_tenant_addon_credit(
                        self.db, tenant, fk, from_addon
                    ):
                        if from_pkg:
                            ent.updated_at = datetime.utcnow()
                            self._sync_legacy_month_row(tenant_id, ent)
                            self.db.commit()
                        return
            ent.updated_at = datetime.utcnow()
            self._sync_legacy_month_row(tenant_id, ent)
            self.db.commit()
        else:
            self._increment_legacy_documents(tenant_id, count)

    def increment_tokens(self, tenant_id: UUID, tokens: int, *, feature_key: str | None = None) -> None:
        if tokens <= 0:
            return
        tenant = self.db.query(Tenant).filter(Tenant.id == tenant_id).first()
        if not tenant:
            return
        ent = self.get_or_create_entitlement_usage(tenant)
        if ent:
            ent.tokens_used = int(ent.tokens_used or 0) + tokens
            if feature_key:
                d = dict(ent.feature_usage_counts) if isinstance(ent.feature_usage_counts, dict) else {}
                d[str(feature_key)] = int(d.get(str(feature_key), 0) or 0) + tokens
                ent.feature_usage_counts = d
            ent.updated_at = datetime.utcnow()
            self._sync_legacy_month_row(tenant_id, ent)
            self.db.commit()
        else:
            self._increment_legacy_tokens(tenant_id, tokens)


def backfill_entitlement_usage_for_all_tenants(db: Session) -> int:
    """
    Ensure every tenant with a subscription snapshot has a tenant_entitlement_usage row.
    Copies current month legacy counters into a new entitlement row when empty.
    """
    tenants = db.query(Tenant).all()
    created = 0
    for tenant in tenants:
        snap = tenant.subscription_plan_snapshot if isinstance(tenant.subscription_plan_snapshot, dict) else None
        if not snap or not snap.get("entitlement_id"):
            continue
        try:
            eid = UUID(str(snap["entitlement_id"]))
        except (ValueError, TypeError):
            continue
        existing = (
            db.query(TenantEntitlementUsage)
            .filter(
                TenantEntitlementUsage.tenant_id == tenant.id,
                TenantEntitlementUsage.entitlement_id == eid,
            )
            .first()
        )
        if existing:
            if _entitlement_row_is_empty(existing):
                seed = _legacy_seed_from_month(db, tenant.id)
                if seed["calls_count"] or seed["documents_count"] or seed["tokens_used"] or seed["feature_usage_counts"]:
                    existing.calls_count = seed["calls_count"]
                    existing.documents_count = seed["documents_count"]
                    existing.tokens_used = seed["tokens_used"]
                    existing.feature_usage_counts = seed["feature_usage_counts"]
                    existing.updated_at = datetime.utcnow()
                    created += 1
            continue
        start, end = _parse_snapshot_period(snap)
        seed = _legacy_seed_from_month(db, tenant.id)
        row = TenantEntitlementUsage(
            tenant_id=tenant.id,
            entitlement_id=eid,
            calls_count=seed["calls_count"],
            documents_count=seed["documents_count"],
            tokens_used=seed["tokens_used"],
            feature_usage_counts=seed["feature_usage_counts"],
            period_started_at=start,
            period_ends_at=end,
        )
        db.add(row)
        created += 1
    if created:
        db.commit()
    return created


def get_feature_spec(key: str) -> Optional[FeatureUsageSpec]:
    return FEATURE_USAGE_REGISTRY.get(key)
