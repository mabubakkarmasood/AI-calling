"""Cancelled / free tenants must not pass metered feature checks."""
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.services.feature_usage_registry import FeatureUsageRegistry, tenant_has_active_paid_plan


def test_tenant_has_active_paid_plan():
    assert tenant_has_active_paid_plan(SimpleNamespace(subscription_plan="paid-pack")) is True
    assert tenant_has_active_paid_plan(SimpleNamespace(subscription_plan="free")) is False
    assert tenant_has_active_paid_plan(SimpleNamespace(subscription_plan=None)) is False


def test_check_allowed_denies_free_tenant_metered():
    tenant_id = uuid4()
    tenant = SimpleNamespace(
        id=tenant_id,
        subscription_plan="free",
        subscription_plan_snapshot=None,
        subscription_entitlement_id=None,
    )
    db = SimpleNamespace()
    db.query = lambda *a, **k: SimpleNamespace(
        filter=lambda *a, **k: SimpleNamespace(first=lambda: tenant),
        all=lambda: [],
    )
    reg = FeatureUsageRegistry(db)
    reg._tenant_bypasses_limits = lambda _tid: False  # type: ignore[method-assign]
    reg.measure_usage = lambda *a, **k: 0  # type: ignore[method-assign]
    allowed, msg, cur, lim = reg.check_allowed(tenant_id, "lead_management")
    assert allowed is False
    assert msg and "not active" in msg.lower()
    assert cur == 0
    assert lim == 0
