"""Aggregate query-product relevance analytics."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.chat_analytics_event import ChatAnalyticsEvent
from app.services.chat_analytics_service import _normalize_keyword, _parse_dt


def _relevance_from_event(event: ChatAnalyticsEvent) -> dict[str, Any] | None:
    payload = event.analysis_payload if isinstance(event.analysis_payload, dict) else {}
    avg = payload.get("_relevance_avg_pct")
    if avg is None:
        return None
    return {
        "avg_pct": float(avg),
        "top_pct": float(payload.get("_relevance_top_pct") or avg),
        "product_scores": payload.get("_relevance_product_scores") or [],
    }


def get_relevance_analytics(
    db: Session,
    project_id: UUID,
    *,
    from_dt=None,
    to_dt=None,
    channel: str | None = None,
    keyword_limit: int = 25,
) -> dict[str, Any]:
    now = datetime.utcnow()
    start = _parse_dt(from_dt, now - timedelta(days=30))
    end = _parse_dt(to_dt, now)

    q = db.query(ChatAnalyticsEvent).filter(
        ChatAnalyticsEvent.chat_project_id == project_id,
        ChatAnalyticsEvent.created_at >= start,
        ChatAnalyticsEvent.created_at <= end,
        ChatAnalyticsEvent.conversation_type == "shop",
        ChatAnalyticsEvent.products_shown_count > 0,
    )
    if channel and channel.lower() not in ("all", ""):
        q = q.filter(ChatAnalyticsEvent.channel == channel.lower())

    rows = q.order_by(ChatAnalyticsEvent.created_at.asc()).all()

    daily_buckets: dict[str, list[float]] = defaultdict(list)
    keyword_buckets: dict[str, list[float]] = defaultdict(list)
    all_scores: list[float] = []
    low_examples: list[dict[str, Any]] = []
    unscored = 0

    for event in rows:
        rel = _relevance_from_event(event)
        if rel is None:
            unscored += 1
            continue
        avg = rel["avg_pct"]
        if avg <= 0:
            continue
        day = event.created_at.strftime("%Y-%m-%d") if event.created_at else "unknown"
        daily_buckets[day].append(avg)
        kw = _normalize_keyword(event.primary_keyword or event.customer_body or "unknown") or "unknown"
        keyword_buckets[kw].append(avg)
        all_scores.append(avg)

        if avg < 50 and len(low_examples) < 15:
            low_examples.append({
                "query": (event.customer_body or "")[:200],
                "keyword": kw,
                "avg_relevance_pct": avg,
                "products": rel.get("product_scores") or [],
            })

    daily_series = [
        {
            "date": d,
            "avg_relevance_pct": round(sum(v) / len(v), 1),
            "searches": len(v),
        }
        for d, v in sorted(daily_buckets.items())
    ]

    keyword_rows = []
    for kw, scores in keyword_buckets.items():
        avg = round(sum(scores) / len(scores), 1)
        keyword_rows.append({
            "keyword": kw,
            "searches": len(scores),
            "avg_relevance_pct": avg,
            "low_relevance_count": sum(1 for s in scores if s < 60),
        })
    keyword_rows.sort(key=lambda r: (r["avg_relevance_pct"], -r["searches"]))

    overall = round(sum(all_scores) / len(all_scores), 1) if all_scores else 0.0
    good_rate = (
        round(100.0 * sum(1 for s in all_scores if s >= 70) / len(all_scores), 1)
        if all_scores
        else 0.0
    )

    return {
        "project_id": str(project_id),
        "from": start.isoformat(),
        "to": end.isoformat(),
        "channel_filter": channel or "all",
        "has_data": len(all_scores) > 0,
        "needs_score_backfill": unscored > 0,
        "unscored_shop_searches": unscored,
        "overall_avg_relevance_pct": overall,
        "good_match_rate_pct": good_rate,
        "shop_searches_with_products": len(all_scores),
        "target_relevance_pct": 70.0,
        "daily_series": daily_series,
        "keywords": keyword_rows[:keyword_limit],
        "low_relevance_examples": low_examples,
        "chart_keywords": [
            {"keyword": r["keyword"][:40], "avg_relevance_pct": r["avg_relevance_pct"], "searches": r["searches"]}
            for r in keyword_rows[:12]
        ],
    }


def backfill_relevance_scores(
    db: Session,
    project_id: UUID,
    *,
    from_dt=None,
    to_dt=None,
    channel: str | None = None,
    limit: int = 5000,
) -> dict[str, Any]:
    """Compute and persist _relevance_* on shop events that lack stored scores."""
    from sqlalchemy.orm.attributes import flag_modified

    from app.models.product import Product

    now = datetime.utcnow()
    start = _parse_dt(from_dt, now - timedelta(days=90))
    end = _parse_dt(to_dt, now)

    q = db.query(ChatAnalyticsEvent).filter(
        ChatAnalyticsEvent.chat_project_id == project_id,
        ChatAnalyticsEvent.created_at >= start,
        ChatAnalyticsEvent.created_at <= end,
        ChatAnalyticsEvent.conversation_type == "shop",
        ChatAnalyticsEvent.products_shown_count > 0,
    )
    if channel and channel.lower() not in ("all", ""):
        q = q.filter(ChatAnalyticsEvent.channel == channel.lower())

    rows = q.order_by(ChatAnalyticsEvent.created_at.desc()).limit(limit).all()

    product_ids: list[UUID] = []
    seen: set[str] = set()
    for event in rows:
        ids = event.product_ids if isinstance(event.product_ids, list) else []
        for pid in ids:
            key = str(pid)
            if key in seen:
                continue
            try:
                product_ids.append(UUID(key))
                seen.add(key)
            except (ValueError, TypeError):
                continue

    product_by_id: dict[str, dict[str, Any]] = {}
    if product_ids:
        for p in db.query(Product).filter(Product.id.in_(product_ids)).all():
            product_by_id[str(p.id)] = {"name": p.name, "category": p.category or ""}

    def products_for_event(event: ChatAnalyticsEvent) -> list[dict[str, Any]]:
        ids = event.product_ids if isinstance(event.product_ids, list) else []
        out: list[dict[str, Any]] = []
        for pid in ids:
            product = product_by_id.get(str(pid))
            if product:
                out.append(product)
        return out

    from app.services.chat_relevance_service import score_products_for_event

    updated = 0
    skipped = 0
    for event in rows:
        payload = event.analysis_payload if isinstance(event.analysis_payload, dict) else {}
        if payload.get("_relevance_avg_pct") is not None:
            skipped += 1
            continue

        products = products_for_event(event)
        if not products:
            skipped += 1
            continue

        rel = score_products_for_event(
            event.customer_body or "",
            search_intent=event.search_intent,
            keywords=event.keywords if isinstance(event.keywords, list) else None,
            products=products,
        )
        if rel["avg_pct"] <= 0:
            skipped += 1
            continue

        new_payload = dict(payload)
        new_payload["_relevance_avg_pct"] = rel["avg_pct"]
        new_payload["_relevance_top_pct"] = rel["top_pct"]
        event.analysis_payload = new_payload
        flag_modified(event, "analysis_payload")
        updated += 1

    if updated:
        db.commit()

    return {
        "project_id": str(project_id),
        "from": start.isoformat(),
        "to": end.isoformat(),
        "channel_filter": channel or "all",
        "updated": updated,
        "skipped": skipped,
        "scanned": len(rows),
    }
