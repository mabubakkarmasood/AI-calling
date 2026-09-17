"""Unit tests for shopping session memory."""
from uuid import uuid4

from app.models.chat_conversation import ChatConversation
from app.services.chat_shopping_context import (
    ShoppingContext,
    increment_customer_message,
    rotation_exclude_ids,
    update_after_reply,
)


def test_rotation_excludes_last_five_messages():
    ctx = ShoppingContext(customer_message_count=6)
    ctx.shown_product_ids = [
        {"id": "old", "at_customer_message_index": 1},
        {"id": "recent", "at_customer_message_index": 5},
    ]
    excluded = rotation_exclude_ids(ctx, unless_refers_recent=False)
    assert "recent" in excluded
    assert "old" not in excluded


def test_rotation_skipped_when_refers_recent():
    ctx = ShoppingContext(customer_message_count=3)
    ctx.shown_product_ids = [{"id": "p1", "at_customer_message_index": 2}]
    assert rotation_exclude_ids(ctx, unless_refers_recent=True) == set()


def test_update_after_reply_tracks_products():
    ctx = increment_customer_message(ShoppingContext())
    ctx = update_after_reply(
        ctx,
        analysis_dict={"search_intent": "perfume for her"},
        shown_products=[{"id": "abc", "name": "YSL Libre"}],
    )
    assert ctx.last_search["search_intent"] == "perfume for her"
    assert ctx.last_shown_products[0]["id"] == "abc"
    assert ctx.shown_product_ids[-1]["id"] == "abc"


def test_paging_excludes_already_shown_ids_for_same_search():
    from app.services.chat_shopping_context import paging_exclude_ids, paging_search_key

    ctx = increment_customer_message(ShoppingContext())
    key = paging_search_key(terms=["widget"], color="", size="")
    ctx = update_after_reply(
        ctx,
        shown_products=[{"id": "a", "name": "A"}, {"id": "b", "name": "B"}],
        search_key=key,
    )
    excluded = paging_exclude_ids(ctx, key)
    assert excluded == {"a", "b"}
    other = paging_search_key(terms=["lamp"])
    assert paging_exclude_ids(ctx, other) == set()


def test_paging_cycle_clears_shown_ids():
    from app.services.chat_shopping_context import paging_exclude_ids, paging_search_key

    ctx = increment_customer_message(ShoppingContext())
    key = paging_search_key(terms=["widget"])
    ctx = update_after_reply(
        ctx,
        shown_products=[{"id": "a", "name": "A"}],
        search_key=key,
    )
    ctx = update_after_reply(
        ctx,
        shown_products=[{"id": "a", "name": "A"}],
        search_key=key,
        paging_cycled=True,
    )
    assert ctx.paged_shown_ids == ["a"]
    assert paging_exclude_ids(ctx, key) == {"a"}


class _FakeSession:
    def __init__(self):
        self.committed = False

    def add(self, obj):
        pass

    def commit(self):
        self.committed = True


def test_save_shopping_context_on_conversation():
    from app.services.chat_shopping_context import save_shopping_context

    conv = ChatConversation(
        id=uuid4(),
        tenant_id=uuid4(),
        chat_project_id=uuid4(),
        channel="embed",
    )
    ctx = ShoppingContext(customer_message_count=2)
    db = _FakeSession()
    save_shopping_context(db, conv, ctx)
    assert conv.shopping_context["customer_message_count"] == 2
    assert db.committed is True
