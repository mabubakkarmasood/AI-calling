"""Tests for relevance scoring and zero-result audit helpers."""
from unittest.mock import MagicMock
from uuid import uuid4

from app.models.chat_analytics_event import ChatAnalyticsEvent
from app.services.chat_relevance_analytics_service import backfill_relevance_scores
from app.services.chat_relevance_service import score_product_relevance, score_products_for_event
from app.services.chat_zero_result_audit_service import REASON_LABELS, _classify_reason


def test_serum_query_matches_serum_product():
    score = score_product_relevance("hair serum for dry hair", "Loreal Elvive Hair Serum 100ml", category="Hair Care")
    assert score >= 50


def test_serum_query_low_match_nighty():
    serum = score_product_relevance("hair serum", "Loreal Hair Serum", category="Hair")
    nighty = score_product_relevance("hair serum", "Red Cotton Nighty Set", category="Nightwear")
    assert serum > nighty


def test_score_products_for_event_avg():
    result = score_products_for_event(
        "cotton bra size 36",
        products=[
            {"name": "Cotton Bra Size 36", "category": "Bras"},
            {"name": "Random Perfume", "category": "Fragrance"},
        ],
    )
    assert result["avg_pct"] > 0
    assert result["top_pct"] >= result["avg_pct"]
    assert len(result["product_scores"]) == 2


def test_classify_reason_no_catalog_match():
    assert _classify_reason(catalog_connected=True, catalog_match_count=0, fix_row=None) == "no_catalog_match"


def test_classify_reason_fix_not_configured():
    reason = _classify_reason(
        catalog_connected=True,
        catalog_match_count=3,
        fix_row={"keyword": "x", "show_products": []},
    )
    assert reason == "fix_not_configured"


def test_classify_reason_catalog_match_not_shown():
    reason = _classify_reason(catalog_connected=True, catalog_match_count=2, fix_row=None)
    assert reason == "catalog_match_not_shown"
    assert reason in REASON_LABELS


def test_nighties_query_scores_nightwear():
    nighty = score_product_relevance("red nighties", "Red Satin Nighty", category="Nightwear")
    perfume = score_product_relevance("red nighties", "Chanel No 5", category="Fragrance")
    assert nighty > perfume


def test_backfill_relevance_scores_updates_payload():
    from datetime import datetime, timedelta
    from app.models.product import Product

    project_id = uuid4()
    product_id = uuid4()
    event = ChatAnalyticsEvent(
        id=uuid4(),
        tenant_id=uuid4(),
        chat_project_id=project_id,
        conversation_id=uuid4(),
        channel="whatsapp",
        customer_body="hair serum",
        primary_keyword="hair serum",
        conversation_type="shop",
        products_shown_count=1,
        product_ids=[str(product_id)],
        analysis_payload={},
        created_at=datetime.utcnow() - timedelta(hours=1),
    )

    product = MagicMock()
    product.id = product_id
    product.name = "Loreal Hair Serum"
    product.category = "Hair Care"

    db = MagicMock()

    def _query(model):
        mq = MagicMock()
        if model is ChatAnalyticsEvent:
            mq.filter.return_value = mq
            mq.order_by.return_value.limit.return_value.all.return_value = [event]
        elif model is Product:
            mq.filter.return_value.all.return_value = [product]
        return mq

    db.query.side_effect = _query

    result = backfill_relevance_scores(db, project_id)
    assert result["updated"] == 1
    assert event.analysis_payload.get("_relevance_avg_pct") is not None
    db.commit.assert_called_once()
