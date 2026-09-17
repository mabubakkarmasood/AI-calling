"""Unit tests for chat analytics helpers and aggregation logic."""
from datetime import datetime, timedelta
from unittest.mock import MagicMock
from uuid import uuid4

from app.models.chat_analytics_event import ChatAnalyticsEvent
from app.models.chat_conversation import ChatConversation, ChatMessage
from app.services.chat_analytics_service import (
    country_code_from_phone,
    get_analysis_keywords,
    get_analysis_overview,
    record_analytics_after_ai_reply,
    _keyword_score_v2,
    _keywords_from_search,
    _normalize_keyword,
)


def test_country_code_from_phone_pakistan():
    assert country_code_from_phone("+923001234567") == "PK"


def test_keywords_from_search_merges_terms():
    terms = _keywords_from_search({
        "search_intent": "red bra",
        "product_search_terms": ["bra", "red"],
        "beta_search_terms": ["lingerie"],
        "category_filter": "Bras",
    })
    assert _normalize_keyword("red bra") in terms
    assert "bra" in terms


def test_keyword_score_increases_with_volume_and_success():
    low = _keyword_score_v2(2, 1, 2, 0)
    high = _keyword_score_v2(20, 0, 20, 0)
    assert high > low


def test_record_analytics_after_ai_reply_persists_shop_event():
    tenant_id = uuid4()
    project_id = uuid4()
    conv_id = uuid4()
    conv = ChatConversation(
        id=conv_id,
        tenant_id=tenant_id,
        chat_project_id=project_id,
        channel="whatsapp",
        customer_phone="+923001112233",
        status="active",
        shopping_context={
            "last_reply_mode": "shop",
            "last_search": {
                "search_intent": "black bra",
                "product_search_terms": ["bra"],
            },
        },
    )
    customer_id = uuid4()
    ai_id = uuid4()
    customer = ChatMessage(
        id=customer_id,
        conversation_id=conv_id,
        tenant_id=tenant_id,
        chat_project_id=project_id,
        sender_type="customer",
        body="black bra size 34",
        created_at=datetime.utcnow(),
    )
    ai = ChatMessage(
        id=ai_id,
        conversation_id=conv_id,
        tenant_id=tenant_id,
        chat_project_id=project_id,
        sender_type="ai",
        body="Here are options",
        products=[{"id": str(uuid4()), "name": "Bra", "category": "Bras"}],
        created_at=datetime.utcnow(),
    )

    db = MagicMock()
    db.refresh = MagicMock()

    query_mock = MagicMock()
    filter_mock = MagicMock()
    order_mock = MagicMock()
    db.query.return_value = query_mock
    query_mock.filter.return_value = filter_mock
    filter_mock.order_by.return_value = order_mock
    order_mock.first.return_value = customer

    captured: dict = {}

    def _add(obj):
        captured["event"] = obj

    db.add = _add
    db.commit = MagicMock()
    db.rollback = MagicMock()

    event = record_analytics_after_ai_reply(db, conv, ai, channel="whatsapp")
    assert event is not None
    assert captured["event"].conversation_type == "shop"
    assert captured["event"].country_code == "PK"
    db.commit.assert_called_once()


def test_get_analysis_overview_empty_project():
    db = MagicMock()
    query = MagicMock()
    db.query.return_value = query
    query.filter.return_value = query
    query.all.return_value = []
    query.scalar.return_value = 0

    project_id = uuid4()
    overview = get_analysis_overview(db, project_id)
    assert overview["total_events"] == 0
    assert overview["engine"] == "standard"


def test_get_analysis_keywords_groups_from_rows():
    project_id = uuid4()
    now = datetime.utcnow()
    rows = [
        ChatAnalyticsEvent(
            id=uuid4(),
            tenant_id=uuid4(),
            chat_project_id=project_id,
            conversation_id=uuid4(),
            channel="whatsapp",
            primary_keyword="bra",
            conversation_type="shop",
            reply_mode="shop",
            zero_result=False,
            products_shown_count=1,
            product_ids=[str(uuid4())],
            created_at=now,
        )
        for _ in range(3)
    ]

    db = MagicMock()
    query = MagicMock()
    db.query.return_value = query
    query.filter.return_value = query
    query.all.return_value = rows

    kws = get_analysis_keywords(db, project_id)
    assert kws["total"] == 1
    assert kws["keywords"][0]["keyword"] == "bra"
    assert kws["keywords"][0]["count"] == 3
