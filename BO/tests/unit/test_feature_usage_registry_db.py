"""Registry behavior tests with database fixtures."""
from datetime import datetime
from uuid import uuid4

import pytest

pytest.importorskip("httpx")

from app.models.tenant import Tenant
from app.models.tenant_entitlement_usage import TenantEntitlementUsage
from app.services.feature_usage_registry import (
    FeatureUsageRegistry,
    backfill_entitlement_usage_for_all_tenants,
)


def _tenant_with_entitlement(db_session, *, entitlement_id=None):
    eid = entitlement_id or uuid4()
    snap = {
        "plan_slug": "test-pack",
        "entitlement_id": str(eid),
        "captured_at": datetime.utcnow().isoformat() + "Z",
        "billing_period_months": 3,
        "feature_limits": {"outbound_calling": {"value": 100, "unit": "calls"}},
        "builder_line_items": [],
    }
    tenant = Tenant(
        name="Registry Test Tenant",
        subscription_plan="test-pack",
        subscription_entitlement_id=eid,
        subscription_plan_snapshot=snap,
    )
    db_session.add(tenant)
    db_session.commit()
    db_session.refresh(tenant)
    return tenant, eid, snap


def test_voice_split_inbound_not_outbound(db_session):
    tenant, _, _ = _tenant_with_entitlement(db_session)
    reg = FeatureUsageRegistry(db_session)
    reg.increment_voice(tenant.id, direction="outbound", count=2)
    reg.increment_voice(tenant.id, direction="inbound", count=1)
    db_session.refresh(tenant)

    assert reg.measure_usage(tenant, "outbound_calling") == 2
    assert reg.measure_usage(tenant, "inbound_calling") == 1
    assert reg.measure_usage(tenant, "ivr_mode") == 0


def test_new_entitlement_row_starts_empty(db_session):
    tenant, eid, snap = _tenant_with_entitlement(db_session)
    reg = FeatureUsageRegistry(db_session)
    reg.increment_voice(tenant.id, direction="outbound", count=5)

    new_eid = uuid4()
    new_snap = {**snap, "entitlement_id": str(new_eid), "captured_at": datetime.utcnow().isoformat() + "Z"}
    reg.ensure_entitlement_usage_on_purchase(tenant, new_snap)
    db_session.commit()

    row = (
        db_session.query(TenantEntitlementUsage)
        .filter(
            TenantEntitlementUsage.tenant_id == tenant.id,
            TenantEntitlementUsage.entitlement_id == new_eid,
        )
        .first()
    )
    assert row is not None
    assert int(row.calls_count or 0) == 0
    assert dict(row.feature_usage_counts or {}) == {}


def test_backfill_copies_legacy_and_splits_outbound(db_session):
    from app.models.tenant_usage import TenantUsage

    tenant, eid, _ = _tenant_with_entitlement(db_session)
    month_year = datetime.utcnow().strftime("%Y-%m")
    db_session.add(
        TenantUsage(
            tenant_id=tenant.id,
            month_year=month_year,
            calls_count=7,
            documents_count=2,
            tokens_used=100,
            feature_usage_counts={},
        )
    )
    db_session.commit()

    created = backfill_entitlement_usage_for_all_tenants(db_session)
    assert created == 1

    row = (
        db_session.query(TenantEntitlementUsage)
        .filter(
            TenantEntitlementUsage.tenant_id == tenant.id,
            TenantEntitlementUsage.entitlement_id == eid,
        )
        .first()
    )
    assert row is not None
    assert int(row.calls_count or 0) == 7
    jc = dict(row.feature_usage_counts or {})
    assert jc.get("outbound_calling") == 7
    assert jc.get("inbound_calling") == 0


def test_per_minute_outbound_sums_twilio_billable_seconds(db_session):
    from app.models.call import Call

    snap = {
        "plan_slug": "minute-pack",
        "entitlement_id": str(uuid4()),
        "captured_at": datetime.utcnow().isoformat() + "Z",
        "billing_period_months": 1,
        "feature_limits": {"outbound_calling": {"value": 10, "unit": "minutes"}},
        "builder_line_items": [
            {
                "feature_key": "outbound_calling",
                "data_limit": 10,
                "price_unit": "per_minute",
                "data_limit_unit": "minutes",
            }
        ],
    }
    tenant = Tenant(
        name="Minute Pack Tenant",
        subscription_plan="minute-pack",
        subscription_entitlement_id=uuid4(),
        subscription_plan_snapshot=snap,
    )
    db_session.add(tenant)
    db_session.commit()
    db_session.refresh(tenant)

    db_session.add(
        Call(
            tenant_id=tenant.id,
            direction="outbound",
            status="no_answer",
            twilio_duration_sec=13,
            twilio_billable_duration_sec=60,
        )
    )
    db_session.add(
        Call(
            tenant_id=tenant.id,
            direction="outbound",
            status="completed",
            started_at=datetime.utcnow(),
            duration=90,
            twilio_duration_sec=90,
            twilio_billable_duration_sec=120,
        )
    )
    db_session.commit()

    reg = FeatureUsageRegistry(db_session)
    assert reg.measure_usage(tenant, "outbound_calling") == 180
    reg.increment_voice(tenant.id, direction="outbound", count=1)
    assert reg.measure_usage(tenant, "outbound_calling") == 180


def test_check_allowed_blocks_at_limit(db_session):
    tenant, _, snap = _tenant_with_entitlement(db_session)
    snap["feature_limits"] = {"lead_management": {"value": 1, "unit": "leads"}}
    tenant.subscription_plan_snapshot = snap
    db_session.commit()

    from app.models.lead import Lead

    db_session.add(Lead(tenant_id=tenant.id, name="A", phone="+15550001111"))
    db_session.commit()

    reg = FeatureUsageRegistry(db_session)
    allowed, _, cur, lim = reg.check_allowed(tenant.id, "lead_management")
    assert not allowed
    assert cur == 1
    assert lim == 1
