"""Extended tests for chat analytics (P0–P3 coverage)."""
from datetime import datetime
from unittest.mock import MagicMock
from uuid import uuid4

from app.models.chat_analytics_event import ChatAnalyticsEvent
from app.services.chat_analytics_read_service import cluster_keywords, detect_anomalies
from app.services.chat_analytics_service import (
    _keyword_score_v2,
    mask_phone,
    rule_intent_score,
)


def test_mask_phone_hides_most_digits():
    assert mask_phone("+923001234567") == "********4567"


def test_keyword_score_v2_handoff_penalty():
    with_handoff = _keyword_score_v2(10, 1, 8, 5)
    without = _keyword_score_v2(10, 1, 8, 0)
    assert without > with_handoff


def test_rule_intent_score_shop_heavy():
    high = rule_intent_score(shop_count=8, message_count=10, handoff_count=1, zero_result_count=0)
    low = rule_intent_score(shop_count=1, message_count=10, handoff_count=0, zero_result_count=5)
    assert high > low


def test_cluster_keywords_groups_similar():
    project_id = uuid4()
    db = MagicMock()

    from app.services import chat_analytics_read_service

    original = chat_analytics_read_service.get_analysis_keywords
    chat_analytics_read_service.get_analysis_keywords = lambda *a, **k: {
        "keywords": [
            {"keyword": "red bra", "count": 5, "score": 80, "zero_results": 0, "shop_count": 5, "handoff_count": 0, "channel_split": {}, "top_products": []},
            {"keyword": "black bra", "count": 3, "score": 70, "zero_results": 0, "shop_count": 3, "handoff_count": 0, "channel_split": {}, "top_products": []},
        ],
        "total": 2,
    }
    try:
        result = cluster_keywords(db, project_id)
        assert len(result["clusters"]) >= 1
    finally:
        chat_analytics_read_service.get_analysis_keywords = original


def test_detect_anomalies_empty_when_few_days():
    db = MagicMock()
    query = MagicMock()
    db.query.return_value = query
    query.filter.return_value = query
    query.order_by.return_value = query
    query.limit.return_value = query
    query.all.return_value = []
    assert detect_anomalies(db, uuid4())["anomalies"] == []
