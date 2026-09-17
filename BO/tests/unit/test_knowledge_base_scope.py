"""Pinecone KB scope: chat_support + ecommerce only; no catalog vectors."""
import pytest

pytest.importorskip("pinecone")

from app.services.knowledge_base import BLOCKED_KB_TYPES, CHAT_KB_TYPES, KnowledgeBaseService


def _kb_without_init() -> KnowledgeBaseService:
    return object.__new__(KnowledgeBaseService)


def test_chat_kb_types_defined():
    assert CHAT_KB_TYPES == frozenset({"chat_support", "ecommerce"})
    assert "catalog" in BLOCKED_KB_TYPES


def test_assert_chat_kb_type_blocks_catalog():
    with pytest.raises(ValueError, match="not allowed for chat"):
        KnowledgeBaseService.assert_chat_kb_type("catalog")


def test_query_for_chat_rejects_calling_namespace():
    kb = _kb_without_init()
    with pytest.raises(ValueError, match="Chat KB queries must use"):
        kb.query_for_chat("tenant-1", "returns", knowledge_base_type="calling")


def test_query_rejects_product_catalog_namespace():
    kb = _kb_without_init()
    with pytest.raises(ValueError, match="not allowed for chat"):
        kb.query("tenant-1", "perfume", knowledge_base_type="product_catalog")
