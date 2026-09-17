"""Unit tests for chat token pool allocation and consumption."""
from types import SimpleNamespace
from uuid import uuid4

from app.services.chat_token_service import CACHE_TOKEN_COST, ChatTokenService


class _FakeProject:
    def __init__(self, allocated=0, used=0, from_addon=0):
        self.id = uuid4()
        self.tokens_allocated = allocated
        self.tokens_used = used
        self.tokens_from_addon = from_addon
        self.company_name = "Test Co"


class TestChatTokenHelpers:
    def test_project_remaining(self):
        p = _FakeProject(allocated=1000, used=300)
        assert ChatTokenService.project_remaining(p) == 700

    def test_project_stopped_zero_allocation(self):
        p = _FakeProject(allocated=0, used=0)
        assert ChatTokenService.project_is_stopped(p) is True

    def test_project_stopped_depleted(self):
        p = _FakeProject(allocated=100, used=100)
        assert ChatTokenService.project_is_stopped(p) is True

    def test_project_active(self):
        p = _FakeProject(allocated=100, used=50)
        assert ChatTokenService.project_is_stopped(p) is False

    def test_cache_token_cost_constant(self):
        assert CACHE_TOKEN_COST == 5


class TestSubscriptionReserved:
    def test_reserved_counts_only_unused_subscription_allocation(self):
        svc = ChatTokenService(db=SimpleNamespace())  # type: ignore[arg-type]
        projects = [_FakeProject(allocated=2000, used=2000)]
        assert svc._subscription_reserved_on_projects(projects) == 0

    def test_reserved_full_when_allocated_not_used(self):
        svc = ChatTokenService(db=SimpleNamespace())  # type: ignore[arg-type]
        projects = [_FakeProject(allocated=2000, used=0)]
        assert svc._subscription_reserved_on_projects(projects) == 2000

    def test_reserved_partial_use(self):
        svc = ChatTokenService(db=SimpleNamespace())  # type: ignore[arg-type]
        projects = [_FakeProject(allocated=2000, used=800)]
        assert svc._subscription_reserved_on_projects(projects) == 1200

    def test_reserved_ignores_addon_sourced_allocation(self):
        svc = ChatTokenService(db=SimpleNamespace())  # type: ignore[arg-type]
        projects = [_FakeProject(allocated=500, used=100, from_addon=500)]
        assert svc._subscription_reserved_on_projects(projects) == 0
