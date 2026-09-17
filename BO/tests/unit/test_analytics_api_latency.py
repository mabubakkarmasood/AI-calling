"""Analytics services must complete within reasonable time (no HTTP hang)."""
import time
from unittest.mock import MagicMock
from uuid import uuid4

from app.models.chat_analytics_event import ChatAnalyticsEvent
from app.services.chat_relevance_analytics_service import get_relevance_analytics
from app.services.chat_zero_result_audit_service import audit_zero_result_keywords

SERVICE_BUDGET_SEC = 5.0


def test_relevance_analytics_completes_under_budget():
    project_id = uuid4()
    conv_id = uuid4()
    tenant_id = uuid4()
    product_id = uuid4()

    from datetime import datetime, timedelta

    rows = [
        ChatAnalyticsEvent(
            id=uuid4(),
            tenant_id=tenant_id,
            chat_project_id=project_id,
            conversation_id=conv_id,
            channel="whatsapp",
            customer_body="hair serum",
            primary_keyword="hair serum",
            conversation_type="shop",
            products_shown_count=1,
            product_ids=[str(product_id)],
            analysis_payload={"_relevance_avg_pct": 75.0, "_relevance_top_pct": 80.0},
            created_at=datetime.utcnow() - timedelta(hours=1),
        ),
    ]

    db = MagicMock()

    def _query(model):
        mq = MagicMock()
        if model is ChatAnalyticsEvent:
            mq.filter.return_value = mq
            mq.order_by.return_value.all.return_value = rows
        return mq

    db.query.side_effect = _query

    start = time.perf_counter()
    result = get_relevance_analytics(db, project_id)
    elapsed = time.perf_counter() - start

    assert elapsed < SERVICE_BUDGET_SEC, f"relevance took {elapsed:.2f}s"
    assert result["shop_searches_with_products"] >= 1


def test_zero_audit_completes_under_budget(monkeypatch):
    project_id = uuid4()
    db = MagicMock()
    project = MagicMock()
    project.product_project_id = uuid4()
    project.use_products_enabled = True
    db.query.return_value.filter.return_value.first.return_value = project

    monkeypatch.setattr(
        "app.services.chat_zero_result_audit_service.get_zero_result_keywords",
        lambda _db, _pid, **kw: {"zero_result_keywords": [{"keyword": "test kw", "count": 1}]},
    )
    monkeypatch.setattr(
        "app.services.chat_zero_result_audit_service._catalog_search_count",
        lambda _db, _cid, kw, _pid=None: (0, []),
    )
    monkeypatch.setattr(
        "app.services.chat_zero_result_audit_service._sample_queries",
        lambda _db, _pid, _kw, **kw: [],
    )

    start = time.perf_counter()
    audit = audit_zero_result_keywords(db, project_id, limit=10)
    elapsed = time.perf_counter() - start

    assert elapsed < SERVICE_BUDGET_SEC, f"audit took {elapsed:.2f}s"
    assert len(audit["items"]) == 1
