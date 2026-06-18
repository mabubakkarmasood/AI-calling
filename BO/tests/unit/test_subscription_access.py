"""Unit tests for main-app subscription access after cancellation revoke."""
from datetime import datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.utils.subscription_access import (
    build_user_subscription_fields,
    require_main_app_access,
    subscription_access_revoked,
    user_has_main_app_access,
)


def _tenant(*, plan="free", tenant_id=None):
    return SimpleNamespace(
        id=tenant_id or uuid4(),
        subscription_plan=plan,
    )


def _user(*, tenant_id=None, full_platform=False):
    return SimpleNamespace(
        id=uuid4(),
        tenant_id=tenant_id or uuid4(),
        full_platform_access=full_platform,
    )


class TestSubscriptionAccessRevoked:
    def test_false_without_tenant(self):
        assert subscription_access_revoked(SimpleNamespace(), None) is False

    def test_true_when_revoked_and_unpaid(self, monkeypatch):
        tenant = _tenant(plan="free")
        monkeypatch.setattr(
            "app.utils.subscription_access.tenant_has_revoked_cancellation_access",
            lambda db, tid: True,
        )
        assert subscription_access_revoked(SimpleNamespace(), tenant) is True

    def test_false_when_repurchased(self, monkeypatch):
        tenant = _tenant(plan="paid-pack")
        monkeypatch.setattr(
            "app.utils.subscription_access.tenant_has_revoked_cancellation_access",
            lambda db, tid: False,
        )
        assert subscription_access_revoked(SimpleNamespace(), tenant) is False


class TestUserHasMainAppAccess:
    def test_full_platform_bypass(self, monkeypatch):
        user = _user(full_platform=True)
        monkeypatch.setattr(
            "app.utils.subscription_access.user_has_full_platform_access",
            lambda u: True,
        )
        assert user_has_main_app_access(SimpleNamespace(), user) is True

    def test_revoked_blocks_access(self, monkeypatch):
        tenant_id = uuid4()
        user = _user(tenant_id=tenant_id)
        tenant = _tenant(plan="free", tenant_id=tenant_id)

        class _Q:
            def filter(self, *a, **k):
                return self

            def first(self):
                return tenant

        db = SimpleNamespace(query=lambda *a, **k: _Q())
        monkeypatch.setattr(
            "app.utils.subscription_access.user_has_full_platform_access",
            lambda u: False,
        )
        monkeypatch.setattr(
            "app.utils.subscription_access.subscription_access_revoked",
            lambda db, t: True,
        )
        assert user_has_main_app_access(db, user) is False

    def test_paid_plan_allows_access(self, monkeypatch):
        tenant_id = uuid4()
        user = _user(tenant_id=tenant_id)
        tenant = _tenant(plan="paid-pack", tenant_id=tenant_id)

        class _Q:
            def filter(self, *a, **k):
                return self

            def first(self):
                return tenant

        db = SimpleNamespace(query=lambda *a, **k: _Q())
        monkeypatch.setattr(
            "app.utils.subscription_access.user_has_full_platform_access",
            lambda u: False,
        )
        monkeypatch.setattr(
            "app.utils.subscription_access.subscription_access_revoked",
            lambda db, t: False,
        )
        monkeypatch.setattr(
            "app.utils.subscription_access.tenant_has_active_paid_plan",
            lambda t: True,
        )
        assert user_has_main_app_access(db, user) is True


class TestBuildUserSubscriptionFields:
    def test_revoked_user_requires_plan_selection(self, monkeypatch):
        tenant_id = uuid4()
        user = _user(tenant_id=tenant_id)
        tenant = _tenant(plan="free", tenant_id=tenant_id)

        class _Q:
            def filter(self, *a, **k):
                return self

            def first(self):
                return tenant

        db = SimpleNamespace(query=lambda *a, **k: _Q())
        monkeypatch.setattr(
            "app.utils.subscription_access.user_has_full_platform_access",
            lambda u: False,
        )
        monkeypatch.setattr(
            "app.utils.subscription_access.subscription_access_revoked",
            lambda db, t: True,
        )

        fields = build_user_subscription_fields(db, user)
        assert fields["subscription_plan"] == "free"
        assert fields["subscription_access_revoked"] is True
        assert fields["requires_plan_selection"] is True
        assert fields["full_platform_access"] is False


class TestRequireMainAppAccess:
    def test_raises_revoked_message(self, monkeypatch):
        tenant_id = uuid4()
        user = _user(tenant_id=tenant_id)
        tenant = _tenant(plan="free", tenant_id=tenant_id)

        class _Q:
            def filter(self, *a, **k):
                return self

            def first(self):
                return tenant

        db = SimpleNamespace(query=lambda *a, **k: _Q())
        monkeypatch.setattr(
            "app.utils.subscription_access.user_has_main_app_access",
            lambda db, u: False,
        )
        monkeypatch.setattr(
            "app.utils.subscription_access.subscription_access_revoked",
            lambda db, t: True,
        )

        with pytest.raises(HTTPException) as exc:
            require_main_app_access(current_user=user, db=db)
        assert exc.value.status_code == 403
        assert "cancelled" in exc.value.detail.lower()

    def test_raises_generic_unpaid_message(self, monkeypatch):
        tenant_id = uuid4()
        user = _user(tenant_id=tenant_id)
        tenant = _tenant(plan="free", tenant_id=tenant_id)

        class _Q:
            def filter(self, *a, **k):
                return self

            def first(self):
                return tenant

        db = SimpleNamespace(query=lambda *a, **k: _Q())
        monkeypatch.setattr(
            "app.utils.subscription_access.user_has_main_app_access",
            lambda db, u: False,
        )
        monkeypatch.setattr(
            "app.utils.subscription_access.subscription_access_revoked",
            lambda db, t: False,
        )

        with pytest.raises(HTTPException) as exc:
            require_main_app_access(current_user=user, db=db)
        assert exc.value.status_code == 403
        assert "Choose a package" in exc.value.detail

    def test_returns_user_when_allowed(self, monkeypatch):
        user = _user()
        db = SimpleNamespace()
        monkeypatch.setattr(
            "app.utils.subscription_access.user_has_main_app_access",
            lambda db, u: True,
        )
        assert require_main_app_access(current_user=user, db=db) is user
