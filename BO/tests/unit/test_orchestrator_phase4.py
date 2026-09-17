"""Phase 4 orchestrator tests."""
import sys
import types
import uuid
from datetime import datetime
from unittest.mock import MagicMock

import pytest

from app.services.agent_escalation_service import maybe_escalate_routing
from app.services.agent_token_budget_service import (
    check_agent_budget_allowed,
    get_agent_budget_status,
    record_agent_token_usage,
)
from app.services.chat_orchestrator.models import ChatAgentId, ChatIntent, ChatRoutingDecision


class _Profile:
    id = uuid.uuid4()
    preset_id = "customer_support"
    monthly_token_budget = 1000


class _RoutingLog:
    def __init__(self, preset_id: str):
        self.agent_preset_id = preset_id
        self.created_at = datetime.utcnow()


class _FakeQuery:
    def __init__(self, row=None, rows=None):
        self._row = row
        self._rows = rows or []

    def filter(self, *args, **kwargs):
        return self

    def order_by(self, *args, **kwargs):
        return self

    def first(self):
        return self._row

    def all(self):
        return self._rows


class _FakeDB:
    def __init__(self, routing_log=None, usage_row=None):
        self._routing_log = routing_log
        self._usage_row = usage_row
        self.added = []
        self.committed = False

    def query(self, model):
        name = getattr(model, "__name__", str(model))
        if name == "ConversationRoutingLog":
            return _FakeQuery(row=self._routing_log)
        if name == "AgentUsageLog":
            return _FakeQuery(row=self._usage_row)
        return _FakeQuery()

    def add(self, obj):
        self.added.append(obj)

    def commit(self):
        self.committed = True

    def rollback(self):
        pass


def test_escalation_shop_to_support():
    db = _FakeDB(routing_log=_RoutingLog("ecommerce_order_taker"))
    routing = ChatRoutingDecision(
        intent=ChatIntent.SHOP,
        agent_id=ChatAgentId.ECOMMERCE_ORDER_TAKER,
        confidence=0.9,
        reason="shop_signal",
        catalog_allowed=True,
    )
    result = maybe_escalate_routing(
        db,
        tenant_id=uuid.uuid4(),
        chat_project_id=uuid.uuid4(),
        conversation_id=uuid.uuid4(),
        channel="embed",
        message="I need a refund for my order",
        routing=routing,
    )
    assert result.intent == ChatIntent.SUPPORT
    assert result.agent_id == ChatAgentId.CUSTOMER_SUPPORT
    assert result.reason == "shop_to_support_escalation"
    assert len(db.added) == 1


def test_escalation_skipped_without_support_signal():
    db = _FakeDB(routing_log=_RoutingLog("ecommerce_order_taker"))
    routing = ChatRoutingDecision(
        intent=ChatIntent.SHOP,
        agent_id=ChatAgentId.ECOMMERCE_ORDER_TAKER,
        confidence=0.9,
        reason="shop_signal",
        catalog_allowed=True,
    )
    result = maybe_escalate_routing(
        db,
        tenant_id=uuid.uuid4(),
        chat_project_id=uuid.uuid4(),
        conversation_id=uuid.uuid4(),
        channel="embed",
        message="show me red shoes",
        routing=routing,
    )
    assert result.intent == ChatIntent.SHOP
    assert len(db.added) == 0


def test_agent_budget_unlimited():
    db = _FakeDB()
    profile = _Profile()
    profile.monthly_token_budget = None
    status = get_agent_budget_status(
        db,
        tenant_id=uuid.uuid4(),
        agent_preset_id="customer_support",
        channel="embed",
        profile=profile,
    )
    assert status.allowed is True
    assert status.budget is None


def test_agent_budget_enforcement():
    usage = types.SimpleNamespace(tokens_used=1000, message_count=10, agent_profile_id=None)
    db = _FakeDB(usage_row=usage)
    profile = _Profile()
    profile.monthly_token_budget = 1000
    assert check_agent_budget_allowed(
        db,
        tenant_id=uuid.uuid4(),
        agent_preset_id="customer_support",
        channel="embed",
        profile=profile,
    ) is False


def test_agent_catalog_has_eight_agents():
    from app.services.agent_feature_keys import AGENT_MODULE_CATALOG

    assert len(AGENT_MODULE_CATALOG) == 8
    preset_ids = {row[3] for row in AGENT_MODULE_CATALOG}
    assert "marketing_pro" in preset_ids
    assert "executive" in preset_ids
    assert "customer_support" in preset_ids
    assert "ecommerce_order_taker" in preset_ids
