"""Stripe reconcile must not restore paid plan after cancellation access revoked."""
from datetime import datetime
from types import SimpleNamespace
from uuid import uuid4

from app.services.stripe_tenant_sync import maybe_reconcile_missed_checkout_completion


def test_maybe_reconcile_skips_when_cancellation_access_revoked(monkeypatch):
    tenant_id = uuid4()
    tenant = SimpleNamespace(
        id=tenant_id,
        stripe_customer_id="cus_test",
        subscription_plan="free",
        subscription_plan_snapshot=None,
        stripe_subscription_id=None,
    )
    appeal = SimpleNamespace(
        tenant_id=tenant_id,
        status="accepted",
        access_revoked_at=datetime.utcnow(),
    )

    class _Q:
        def filter(self, *a, **k):
            return self

        def first(self):
            return appeal

    db = SimpleNamespace(query=lambda *a, **k: _Q())

    monkeypatch.setattr(
        "app.services.stripe_tenant_sync.get_settings",
        lambda: SimpleNamespace(STRIPE_SECRET_KEY="sk_test"),
    )
    called = {"sync": False}

    def _sync(*a, **k):
        called["sync"] = True
        return True

    monkeypatch.setattr("app.services.stripe_tenant_sync.sync_tenant_plan_from_stripe", _sync)

    assert maybe_reconcile_missed_checkout_completion(db, tenant) is False
    assert called["sync"] is False


def test_tenant_has_revoked_false_after_repurchase():
    from app.models.cancellation_appeal import CancellationAppeal
    from app.models.tenant import Tenant
    from app.services.cancellation_accept import tenant_has_revoked_cancellation_access

    tenant_id = uuid4()
    tenant = SimpleNamespace(id=tenant_id, subscription_plan="paid-pack")
    appeal = SimpleNamespace(
        tenant_id=tenant_id,
        status="accepted",
        access_revoked_at=datetime.utcnow(),
    )

    class _Q:
        def __init__(self, model):
            self._model = model

        def filter(self, *a, **k):
            return self

        def first(self):
            if self._model is Tenant:
                return tenant
            return appeal

    db = SimpleNamespace(
        query=lambda model: _Q(Tenant if model is Tenant else CancellationAppeal)
    )

    assert tenant_has_revoked_cancellation_access(db, tenant_id) is False
