"""Chat token reset on new package entitlement."""
from types import SimpleNamespace
from uuid import uuid4

from app.services.chat_token_service import ChatTokenService


class _FakeProject:
    def __init__(self, *, allocated=0, used=0, from_addon=0, status="active"):
        self.id = uuid4()
        self.company_name = "Test Co"
        self.status = status
        self.tokens_allocated = allocated
        self.tokens_used = used
        self.tokens_from_addon = from_addon
        self.created_at = None


class _FakePool:
    def __init__(self, addon_balance=0):
        self.addon_balance = addon_balance
        self.subscription_tokens_used = 9100
        self.addon_pool_locked = False
        self.last_subscription_expiry_at = None


class _FakeTenant:
    def __init__(self, sub_limit=3000):
        self.id = uuid4()
        self.subscription_plan_snapshot = {"entitlement_id": str(uuid4())}
        self._sub_limit = sub_limit


def _svc_with_limit(sub_limit: int) -> ChatTokenService:
    svc = ChatTokenService(db=SimpleNamespace())  # type: ignore[arg-type]
    svc.get_subscription_limit = lambda _tenant: sub_limit  # type: ignore[method-assign]
    return svc


class TestSubscriptionExhausted:
    def test_exhausted_when_used_meets_limit(self):
        tenant = _FakeTenant(sub_limit=3000)
        pool = _FakePool()
        pool.subscription_tokens_used = 3000
        svc = _svc_with_limit(3000)
        assert svc._subscription_exhausted(tenant, pool) is True

    def test_not_exhausted_when_room_remains(self):
        tenant = _FakeTenant(sub_limit=3000)
        pool = _FakePool()
        pool.subscription_tokens_used = 500
        svc = _svc_with_limit(3000)
        assert svc._subscription_exhausted(tenant, pool) is False


class TestSubscriptionRoom:
    def test_room_after_new_entitlement_reset(self):
        """After package switch, projects are cleared - full subscription limit available."""
        tenant = _FakeTenant(sub_limit=3000)
        pool = _FakePool()
        pool.subscription_tokens_used = 0
        projects = [_FakeProject(allocated=0, used=0)]

        svc = _svc_with_limit(3000)
        svc.get_or_create_pool = lambda _tid: pool  # type: ignore[method-assign]
        room = svc._subscription_room(tenant, projects)
        assert room == 3000

    def test_room_zero_when_old_allocation_not_yet_reset(self):
        tenant = _FakeTenant(sub_limit=3000)
        pool = _FakePool()
        pool.subscription_tokens_used = 10000
        projects = [_FakeProject(allocated=10000, used=10000)]

        svc = _svc_with_limit(3000)
        svc.get_or_create_pool = lambda _tid: pool  # type: ignore[method-assign]
        room = svc._subscription_room(tenant, projects)
        assert room == 0

    def test_room_after_full_project_use_leaves_unallocated_pool(self):
        """3000 package, 2000 allocated & fully used -> 1000 still allocatable."""
        tenant = _FakeTenant(sub_limit=3000)
        pool = _FakePool()
        pool.subscription_tokens_used = 2000
        projects = [_FakeProject(allocated=2000, used=2000)]

        svc = _svc_with_limit(3000)
        svc.get_or_create_pool = lambda _tid: pool  # type: ignore[method-assign]
        room = svc._subscription_room(tenant, projects)
        assert room == 1000


class TestSyncAddonLock:
    def test_locks_addon_while_subscription_has_room(self):
        tenant = _FakeTenant(sub_limit=3000)
        pool = _FakePool(addon_balance=900)
        pool.subscription_tokens_used = 0
        svc = _svc_with_limit(3000)
        svc._sync_addon_pool_lock(tenant, pool)
        assert pool.addon_pool_locked is True

    def test_unlocks_addon_when_subscription_exhausted(self):
        tenant = _FakeTenant(sub_limit=3000)
        pool = _FakePool(addon_balance=900)
        pool.subscription_tokens_used = 3000
        svc = _svc_with_limit(3000)
        svc._sync_addon_pool_lock(tenant, pool)
        assert pool.addon_pool_locked is False
