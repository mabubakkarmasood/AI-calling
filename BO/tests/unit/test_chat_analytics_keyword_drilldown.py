"""Tests for keyword searchers and enriched term products."""
from datetime import datetime
from unittest.mock import MagicMock
from uuid import uuid4

from app.models.chat_analytics_event import ChatAnalyticsEvent
from app.models.product import Product
from app.services.chat_analytics_read_service import get_keyword_searchers, get_term_products


def test_get_keyword_searchers_groups_by_phone():
    project_id = uuid4()
    db = MagicMock()
    phone = "923001234567"
    rows = [
        ChatAnalyticsEvent(
            id=uuid4(),
            chat_project_id=project_id,
            customer_phone=phone,
            channel="whatsapp",
            primary_keyword="hair serum",
            customer_body="do you have hair serum",
            created_at=datetime(2026, 6, 1, 10, 0),
        ),
        ChatAnalyticsEvent(
            id=uuid4(),
            chat_project_id=project_id,
            customer_phone=phone,
            channel="whatsapp",
            primary_keyword="hair serum",
            customer_body="hair serum for dry hair",
            created_at=datetime(2026, 6, 2, 10, 0),
        ),
    ]
    q = MagicMock()
    q.filter.return_value = q
    q.order_by.return_value = q
    q.all.return_value = rows
    db.query.return_value = q

    result = get_keyword_searchers(db, project_id, "hair serum")
    assert result["total_searchers"] == 1
    assert result["total_searches"] == 2
    assert result["searchers"][0]["phone"] == phone
    assert result["searchers"][0]["search_count"] == 2


def test_get_term_products_includes_title_and_url():
    project_id = uuid4()
    pid = uuid4()
    db = MagicMock()

    event = ChatAnalyticsEvent(
        id=uuid4(),
        chat_project_id=project_id,
        primary_keyword="nursing bra",
        product_ids=[str(pid)],
    )
    product = Product(
        id=pid,
        tenant_id=uuid4(),
        name="Blossom Nursing Bra",
        store_url="https://shop.example.com/blossom-bra",
    )

    def query_side_effect(model):
        m = MagicMock()
        if model is ChatAnalyticsEvent:
            m.filter.return_value = m
            m.all.return_value = [event]
        elif model is Product:
            m.filter.return_value = m
            m.all.return_value = [product]
        return m

    db.query.side_effect = query_side_effect

    result = get_term_products(db, project_id, "nursing bra")
    assert result["products"][0]["title"] == "Blossom Nursing Bra"
    assert result["products"][0]["product_url"] == "https://shop.example.com/blossom-bra"
