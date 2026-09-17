"""Integration-style tests with fed mock data (no SQLite db required)."""
from datetime import datetime, timedelta
from unittest.mock import MagicMock
from uuid import uuid4

from app.models.chat_analytics_event import ChatAnalyticsEvent
from app.services.chat_relevance_analytics_service import get_relevance_analytics
from app.services.chat_zero_result_audit_service import audit_zero_result_keywords


def _make_zero_event(project_id, conv_id, tenant_id, keyword, hours_ago=2):
    return ChatAnalyticsEvent(
        id=uuid4(),
        tenant_id=tenant_id,
        chat_project_id=project_id,
        conversation_id=conv_id,
        channel="whatsapp",
        customer_body=keyword,
        primary_keyword=keyword,
        keywords=keyword.split()[:5],
        conversation_type="shop",
        reply_mode="shop",
        search_catalog=True,
        zero_result=True,
        products_shown_count=0,
        created_at=datetime.utcnow() - timedelta(hours=hours_ago),
    )


def _make_shop_event(project_id, conv_id, tenant_id, body, product_id, relevance=None, hours_ago=1):
    payload = None
    if relevance is not None:
        payload = {"_relevance_avg_pct": relevance, "_relevance_top_pct": relevance}
    return ChatAnalyticsEvent(
        id=uuid4(),
        tenant_id=tenant_id,
        chat_project_id=project_id,
        conversation_id=conv_id,
        channel="whatsapp",
        customer_body=body,
        primary_keyword=body,
        keywords=["serum"],
        conversation_type="shop",
        reply_mode="shop",
        search_catalog=True,
        zero_result=False,
        products_shown_count=1,
        product_ids=[str(product_id)],
        analysis_payload=payload,
        created_at=datetime.utcnow() - timedelta(hours=hours_ago),
    )


def test_relevance_analytics_fed_mock_rows():
    project_id = uuid4()
    conv_id = uuid4()
    tenant_id = uuid4()
    serum_id = uuid4()

    rows = [
        _make_shop_event(project_id, conv_id, tenant_id, "hair serum", serum_id, relevance=88.0),
        _make_shop_event(project_id, conv_id, tenant_id, "hair serum please", serum_id, relevance=72.0, hours_ago=0),
    ]

    db = MagicMock()

    def _query(model):
        mq = MagicMock()
        if model is ChatAnalyticsEvent:
            mq.filter.return_value = mq
            mq.order_by.return_value.all.return_value = rows
        return mq

    db.query.side_effect = _query

    result = get_relevance_analytics(db, project_id, channel="whatsapp")
    assert result["shop_searches_with_products"] >= 1
    assert result["has_data"] is True
    assert result["channel_filter"] == "whatsapp"
    assert result["overall_avg_relevance_pct"] > 0
    assert len(result["daily_series"]) >= 1


def test_zero_audit_fed_mock_rows(monkeypatch):
    project_id = uuid4()

    db = MagicMock()
    project = MagicMock()
    project.product_project_id = uuid4()
    project.use_products_enabled = True
    db.query.return_value.filter.return_value.first.return_value = project

    monkeypatch.setattr(
        "app.services.chat_zero_result_audit_service.get_zero_result_keywords",
        lambda _db, _pid, **kw: {"zero_result_keywords": [{"keyword": "nightwear for general use", "count": 2}]},
    )
    monkeypatch.setattr(
        "app.services.chat_zero_result_audit_service._catalog_search_count",
        lambda _db, _cid, kw, _pid=None: (3, ["Nighty A", "Nighty B"]) if "nightwear" in kw else (0, []),
    )
    monkeypatch.setattr(
        "app.services.chat_zero_result_audit_service._sample_queries",
        lambda _db, _pid, _kw, **kw: ["show more options"],
    )

    audit = audit_zero_result_keywords(db, project_id, limit=10, channel="whatsapp")
    assert audit["catalog_connected"] is True
    assert audit["channel_filter"] == "whatsapp"
    assert len(audit["items"]) == 1
    assert audit["items"][0]["catalog_match_count"] == 3
    assert audit["items"][0]["reason"] == "catalog_match_not_shown"
    assert audit["has_data"] is True
