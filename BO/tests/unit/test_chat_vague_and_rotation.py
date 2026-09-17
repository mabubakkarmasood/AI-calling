"""Tests for vague-message handlers, show-more expansion, and rotation helpers."""
from uuid import uuid4

from app.services.chat_shopping_context import (
    ShoppingContext,
    increment_customer_message,
    last_reply_product_ids,
    rotation_exclude_ids,
    update_after_reply,
)
from app.services.support_chat_service import (
    QueryAnalysis,
    _apply_rotation_filter,
    _is_price_only_message,
    _is_show_more_request,
    _is_vague_more_info_request,
    _should_skip_rotation,
    refers_to_recent_product,
)


def test_last_reply_product_ids_from_last_shown():
    ctx = increment_customer_message(ShoppingContext())
    ctx = update_after_reply(
        ctx,
        shown_products=[
            {"id": "a", "name": "A"},
            {"id": "b", "name": "B"},
        ],
    )
    assert last_reply_product_ids(ctx) == {"a", "b"}


def test_last_reply_product_ids_from_message_index():
    ctx = ShoppingContext(customer_message_count=4)
    ctx.shown_product_ids = [
        {"id": "old", "at_customer_message_index": 2},
        {"id": "p1", "at_customer_message_index": 3},
        {"id": "p2", "at_customer_message_index": 3},
    ]
    assert last_reply_product_ids(ctx) == {"p1", "p2"}


def test_vague_more_info_detected():
    assert _is_vague_more_info_request("Hello! Can I get more info on this?")
    assert _is_vague_more_info_request("more info on this")
    assert _is_vague_more_info_request("more information on that please")
    assert not _is_vague_more_info_request("hair serum")
    assert not _is_vague_more_info_request("more info on blossom bra")


def test_vague_more_info_asks_for_product_name_without_categories():
    from app.services.support_chat_service import _VAGUE_MORE_INFO_REPLY

    assert "product name" in _VAGUE_MORE_INFO_REPLY.lower()
    for leaked in ("after shave", "baby care", "bb cream", "we stock"):
        assert leaked not in _VAGUE_MORE_INFO_REPLY.lower()


def test_price_only_detected():
    assert _is_price_only_message("price")
    assert _is_price_only_message("what is the price")
    assert _is_price_only_message("pricing?")
    assert not _is_price_only_message("hair serum price")
    assert not _is_price_only_message("price of ysl libre")


def test_show_more_includes_pics():
    assert _is_show_more_request("show pics")
    assert _is_show_more_request("show pictures please")
    assert _is_show_more_request("send pics")


def test_should_skip_rotation_only_for_this_one():
    analysis = QueryAnalysis(refers_recent_product=True, product_search_terms=["hair", "serum"])
    assert not _should_skip_rotation("hair serum", analysis)
    assert _should_skip_rotation("this one", analysis)
    assert refers_to_recent_product("this one")


def test_rotation_still_applies_on_repeat_search():
    ctx = ShoppingContext(customer_message_count=2)
    ctx.shown_product_ids = [{"id": "p1", "at_customer_message_index": 1}]
    excluded = rotation_exclude_ids(ctx, unless_refers_recent=False)
    assert "p1" in excluded


def test_apply_rotation_filter_strict():
    products = [{"id": "1"}, {"id": "2"}, {"id": "3"}]
    out = _apply_rotation_filter(
        products,
        rotation_exclude={"1", "2"},
        strict_rotation=True,
        limit=5,
    )
    assert [p["id"] for p in out] == ["3"]
    empty = _apply_rotation_filter(
        products,
        rotation_exclude={"1", "2", "3"},
        strict_rotation=True,
        limit=5,
    )
    assert empty == []


def test_apply_rotation_filter_non_strict_fallback():
    products = [{"id": "1"}, {"id": "2"}]
    out = _apply_rotation_filter(
        products,
        rotation_exclude={"1", "2"},
        strict_rotation=False,
        limit=5,
    )
    assert [p["id"] for p in out] == ["1", "2"]
