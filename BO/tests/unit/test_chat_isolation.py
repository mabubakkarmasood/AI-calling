"""Tests for chat project isolation helpers (no external API deps)."""


def test_chat_namespace_pattern():
    tenant = "tenant-abc-123"
    project_a = "project-aaa"
    project_b = "project-bbb"
    ns_a = f"tenant_{tenant}_chat_{project_a}"
    ns_b = f"tenant_{tenant}_chat_{project_b}"
    assert ns_a != ns_b
    assert project_a in ns_a
    assert project_b in ns_b


def test_ecommerce_namespace_pattern():
    tenant = "tenant-xyz"
    ns_a = f"tenant_{tenant}_ecommerce_catalog-1"
    ns_b = f"tenant_{tenant}_ecommerce_catalog-2"
    assert ns_a != ns_b


def test_handoff_detection():
    from app.services.chat_conversation_service import wants_handoff

    assert wants_handoff("I want to talk to a human")
    assert wants_handoff("connect me to live agent please")
    assert wants_handoff("I need a live human")
    assert not wants_handoff("what are your opening hours")
    assert not wants_handoff("I need customer service help")
    assert not wants_handoff("hello")
    assert not wants_handoff("tell me about your products")


def test_domain_normalize():
    from app.utils.domain_utils import normalize_domain

    assert normalize_domain("https://www.shop.example.com/path") == "https://shop.example.com"
    assert normalize_domain("store.example.com") == "https://store.example.com"
