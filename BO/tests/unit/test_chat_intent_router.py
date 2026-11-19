"""Unit tests for chat intent router (Phase 1 orchestrator)."""
from uuid import uuid4

import pytest

from app.services.chat_orchestrator.intent_router import route_chat_message
from app.services.chat_orchestrator.models import ChatAgentId, ChatIntent


class _FakeProject:
    def __init__(self, *, catalog: bool = True):
        self.id = uuid4()
        self.use_products_enabled = catalog
        self.product_project_id = uuid4() if catalog else None


class _FakeTenant:
    id = uuid4()
    agent_voice_preset = "customer_support"


class _FakeDB:
    pass


@pytest.fixture(autouse=True)
def _entitlements(monkeypatch):
    monkeypatch.setattr(
        "app.services.chat_orchestrator.intent_router._resolve_entitled_agents",
        lambda tenant, db: ["customer_support", "ecommerce_order_taker"],
    )


def test_payment_issue_routes_support_not_shop():
    decision = route_chat_message(
        "payment issue",
        tenant=_FakeTenant(),
        project=_FakeProject(),
        db=_FakeDB(),
    )
    assert decision.intent == ChatIntent.SUPPORT
    assert decision.agent_id == ChatAgentId.CUSTOMER_SUPPORT
    assert decision.catalog_allowed is False


def test_my_payment_failed_routes_support():
    decision = route_chat_message(
        "my payment failed",
        tenant=_FakeTenant(),
        project=_FakeProject(),
        db=_FakeDB(),
    )
    assert decision.intent == ChatIntent.SUPPORT
    assert decision.agent_id == ChatAgentId.CUSTOMER_SUPPORT


def test_red_bra_routes_shop_when_catalog_linked():
    decision = route_chat_message(
        "red bra",
        tenant=_FakeTenant(),
        project=_FakeProject(catalog=True),
        db=_FakeDB(),
    )
    assert decision.intent == ChatIntent.SHOP
    assert decision.agent_id == ChatAgentId.ECOMMERCE_ORDER_TAKER
    assert decision.catalog_allowed is True


def test_mixed_policy_and_product():
    decision = route_chat_message(
        "do you have sports bras and what is your return policy",
        tenant=_FakeTenant(),
        project=_FakeProject(catalog=True),
        db=_FakeDB(),
    )
    assert decision.intent == ChatIntent.MIXED
    assert decision.catalog_allowed is True
    assert decision.kb_allowed is True


def test_shop_without_catalog_falls_back_to_support():
    decision = route_chat_message(
        "red lipstick",
        tenant=_FakeTenant(),
        project=_FakeProject(catalog=False),
        db=_FakeDB(),
    )
    assert decision.intent == ChatIntent.SUPPORT
    assert decision.catalog_allowed is False


def test_smalltalk():
    decision = route_chat_message(
        "thanks!",
        tenant=_FakeTenant(),
        project=_FakeProject(),
        db=_FakeDB(),
    )
    assert decision.intent == ChatIntent.SMALLTALK


def test_services_routes_support_not_shop():
    decision = route_chat_message(
        "Services",
        tenant=_FakeTenant(),
        project=_FakeProject(catalog=True),
        db=_FakeDB(),
    )
    assert decision.intent == ChatIntent.SUPPORT
    assert decision.agent_id == ChatAgentId.CUSTOMER_SUPPORT
    assert decision.catalog_allowed is False
    assert decision.kb_allowed is True


def test_what_are_your_services_routes_support():
    decision = route_chat_message(
        "What are your service",
        tenant=_FakeTenant(),
        project=_FakeProject(catalog=True),
        db=_FakeDB(),
    )
    assert decision.intent == ChatIntent.SUPPORT
    assert decision.kb_allowed is True


def test_apply_shopping_fallback_respects_support_routing():
    from app.services.support_chat_service import QueryAnalysis, _apply_shopping_fallback

    analysis = QueryAnalysis(search_catalog=True, search_docs=False)
    out = _apply_shopping_fallback(
        "payment issue",
        analysis,
        catalog_enabled=True,
        routing_intent="support",
    )
    assert out.search_catalog is False
    assert out.search_docs is True
    assert out.docs_query == "payment issue"


def test_support_routing_keeps_catalog_for_a_product_question():
    """Routing is a hint: a support-worded product ask still searches the catalog."""
    from app.services.support_chat_service import QueryAnalysis, _apply_shopping_fallback

    analysis = QueryAnalysis(search_catalog=True, search_docs=False)
    out = _apply_shopping_fallback(
        "my strap tore, do you have another nighty",
        analysis,
        catalog_enabled=True,
        routing_intent="support",
    )
    assert out.search_catalog is True
    assert out.search_docs is True


def test_shop_routing_keeps_kb_for_a_policy_question():
    """"do you have X and can I return it" needs both sources, not just catalog."""
    from app.services.support_chat_service import QueryAnalysis, _apply_shopping_fallback

    analysis = QueryAnalysis(search_catalog=True, search_docs=True, docs_query="return policy")
    out = _apply_shopping_fallback(
        "do you have black nighties and what is your return policy",
        analysis,
        catalog_enabled=True,
        routing_intent="shop",
    )
    assert out.search_catalog is True
    assert out.search_docs is True
    assert out.docs_query


def test_message_suggests_catalog_search_shop_caption():
    from app.services.chat_orchestrator.intent_router import message_suggests_catalog_search

    assert message_suggests_catalog_search("do you have this in black?", catalog_linked=True)


def test_message_suggests_catalog_search_you_sell():
    from app.services.chat_orchestrator.intent_router import message_suggests_catalog_search

    assert message_suggests_catalog_search(
        "You sell nighties, short nighties or fancy nighties.",
        catalog_linked=True,
    )


def test_message_suggests_catalog_search_support_only():
    from app.services.chat_orchestrator.intent_router import message_suggests_catalog_search

    assert not message_suggests_catalog_search("I need a refund", catalog_linked=True)
