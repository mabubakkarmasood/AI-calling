"""Usage log package status: suspend prior orders, historical entitlement usage."""
import pytest

pytest.importorskip("httpx")

from uuid import UUID, uuid4

from app.models.tenant import Tenant
from app.models.tenant_entitlement_usage import TenantEntitlementUsage
from app.models.usage_log_order import UsageLogOrder
from app.services.feature_usage_registry import FeatureUsageRegistry
from app.services.usage_log_order_service import (
    USAGE_LOG_STATUS_ACTIVE,
    USAGE_LOG_STATUS_SUSPENDED,
    entitlement_id_from_snapshot,
    record_usage_log_order,
    resolve_package_status_for_order,
    suspend_prior_usage_log_orders,
)


def _snap(eid: str, slug: str = "paid-pack") -> dict:
    return {
        "entitlement_id": eid,
        "plan_slug": slug,
        "plan_name": "Paid Pack",
        "captured_at": "2025-01-01T00:00:00Z",
        "billing_period_months": 1,
        "price_monthly": 99.0,
        "feature_limits": {},
        "builder_line_items": [],
    }


def test_suspend_prior_orders_on_second_purchase(db_session):
    tenant = Tenant(name="Test 96", subscription_plan="paid-pack")
    db_session.add(tenant)
    db_session.flush()

    eid1 = str(uuid4())
    eid2 = str(uuid4())
    snap1 = _snap(eid1)
    snap2 = _snap(eid2)

    row1 = record_usage_log_order(
        db_session,
        tenant_id=tenant.id,
        frozen_plan_snapshot=snap1,
        feature_rates_snapshot={},
        source="test",
        stripe_invoice_id="in_test_1",
    )
    db_session.commit()
    assert row1 is not None
    assert row1.status == USAGE_LOG_STATUS_ACTIVE

    row2 = record_usage_log_order(
        db_session,
        tenant_id=tenant.id,
        frozen_plan_snapshot=snap2,
        feature_rates_snapshot={},
        source="test",
        stripe_invoice_id="in_test_2",
    )
    db_session.commit()

    db_session.refresh(row1)
    assert row1.status == USAGE_LOG_STATUS_SUSPENDED
    assert row1.ended_at is not None
    assert row2.status == USAGE_LOG_STATUS_ACTIVE

    tenant.subscription_entitlement_id = UUID(eid2)
    db_session.commit()
    assert resolve_package_status_for_order(row1, tenant.subscription_entitlement_id) == USAGE_LOG_STATUS_SUSPENDED
    assert resolve_package_status_for_order(row2, tenant.subscription_entitlement_id) == USAGE_LOG_STATUS_ACTIVE


def test_historical_usage_does_not_use_active_entitlement(db_session):
    tenant = Tenant(name="Hist", subscription_plan="paid-pack")
    db_session.add(tenant)
    db_session.flush()

    eid_old = uuid4()
    eid_new = uuid4()
    tenant.subscription_entitlement_id = eid_new
    tenant.subscription_plan_snapshot = _snap(str(eid_new))

    db_session.add(
        TenantEntitlementUsage(
            tenant_id=tenant.id,
            entitlement_id=eid_old,
            calls_count=20,
            documents_count=5,
            tokens_used=100,
            feature_usage_counts={"outbound_calling": 20, "products_catalog": 10},
        )
    )
    db_session.add(
        TenantEntitlementUsage(
            tenant_id=tenant.id,
            entitlement_id=eid_new,
            calls_count=0,
            documents_count=0,
            tokens_used=0,
            feature_usage_counts={},
        )
    )
    db_session.commit()

    reg = FeatureUsageRegistry(db_session)
    old_agg = reg.get_usage_aggregates_for_entitlement_id(tenant, eid_old)
    new_agg = reg.get_usage_aggregates(tenant)

    assert old_agg["calls_used"] == 20
    assert old_agg["features"]["products_catalog"] == 10
    assert old_agg.get("usage_frozen") is True
    assert new_agg["calls_used"] == 0


def test_entitlement_id_from_snapshot():
    eid = str(uuid4())
    assert entitlement_id_from_snapshot(_snap(eid)) == UUID(eid)
