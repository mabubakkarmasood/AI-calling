"""Nightly rollups and analytics retention for chat intelligence."""
from __future__ import annotations

import logging
import uuid
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.chat_analytics_event import ChatAnalyticsEvent
from app.models.chat_analytics_rollup import (
    AnalyticsDailyRollup,
    AnalyticsGeoRollup,
    AnalyticsKeywordRollup,
    AnalyticsNumberRollup,
    AnalyticsSessionRollup,
)
from app.models.chat_project import ChatProject
from app.services.chat_analytics_service import _keyword_score_v2, _normalize_keyword, rule_intent_score

logger = logging.getLogger(__name__)


def purge_old_analytics_events(db: Session, *, retention_days: int | None = None) -> dict[str, int]:
    """Delete analytics events older than project retention (default 90d)."""
    projects = db.query(ChatProject.id, ChatProject.analytics_retention_days).all()
    total_deleted = 0
    now = datetime.utcnow()
    for project_id, days in projects:
        keep_days = max(30, min(365, int(days or 90)))
        if retention_days is not None:
            keep_days = max(30, min(365, retention_days))
        cutoff = now - timedelta(days=keep_days)
        deleted = (
            db.query(ChatAnalyticsEvent)
            .filter(
                ChatAnalyticsEvent.chat_project_id == project_id,
                ChatAnalyticsEvent.created_at < cutoff,
            )
            .delete(synchronize_session=False)
        )
        total_deleted += deleted
    db.commit()
    logger.info("Analytics retention: deleted %s events", total_deleted)
    return {"deleted_events": total_deleted}


def _upsert_daily(
    db: Session,
    *,
    tenant_id: UUID,
    project_id: UUID,
    day: date,
    channel: str,
    stats: dict[str, Any],
) -> None:
    row = (
        db.query(AnalyticsDailyRollup)
        .filter(
            AnalyticsDailyRollup.chat_project_id == project_id,
            AnalyticsDailyRollup.day == day,
            AnalyticsDailyRollup.channel == channel,
        )
        .first()
    )
    if not row:
        row = AnalyticsDailyRollup(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            chat_project_id=project_id,
            day=day,
            channel=channel,
        )
        db.add(row)
    row.event_count = stats["event_count"]
    row.shop_count = stats["shop_count"]
    row.faq_count = stats["faq_count"]
    row.chat_count = stats["chat_count"]
    row.handoff_count = stats["handoff_count"]
    row.zero_result_count = stats["zero_result_count"]
    row.unique_phones = stats["unique_phones"]
    row.unique_sessions = stats["unique_sessions"]
    row.updated_at = datetime.utcnow()


def run_project_aggregations(
    db: Session,
    project_id: UUID,
    *,
    days_back: int = 35,
) -> dict[str, int]:
    """Rebuild rollups for one project over recent days."""
    project = db.query(ChatProject).filter(ChatProject.id == project_id).first()
    if not project:
        return {"events_processed": 0}

    since = datetime.utcnow() - timedelta(days=max(1, days_back))
    rows = (
        db.query(ChatAnalyticsEvent)
        .filter(
            ChatAnalyticsEvent.chat_project_id == project_id,
            ChatAnalyticsEvent.created_at >= since,
        )
        .all()
    )

    daily: dict[tuple[date, str], dict[str, Any]] = {}
    kw_daily: dict[tuple[date, str, str], dict[str, Any]] = {}
    numbers: dict[str, dict[str, Any]] = {}
    sessions: dict[str, dict[str, Any]] = {}
    geo: dict[tuple[str, str, str | None], dict[str, Any]] = {}

    for r in rows:
        day = r.created_at.date() if r.created_at else date.today()
        ch = r.channel or "embed"
        for channel_key in ("all", ch):
            key = (day, channel_key)
            bucket = daily.setdefault(
                key,
                {
                    "event_count": 0,
                    "shop_count": 0,
                    "faq_count": 0,
                    "chat_count": 0,
                    "handoff_count": 0,
                    "zero_result_count": 0,
                    "phones": set(),
                    "sessions": set(),
                },
            )
            bucket["event_count"] += 1
            ctype = r.conversation_type or "chat"
            if ctype == "shop":
                bucket["shop_count"] += 1
            elif ctype == "faq":
                bucket["faq_count"] += 1
            elif ctype == "handoff":
                bucket["handoff_count"] += 1
            else:
                bucket["chat_count"] += 1
            if r.zero_result:
                bucket["zero_result_count"] += 1
            if r.customer_phone:
                bucket["phones"].add(r.customer_phone)
            if r.session_id:
                bucket["sessions"].add(r.session_id)

        kw = _normalize_keyword(r.primary_keyword or "")
        if kw:
            for channel_key in ("all", ch):
                kkey = (day, kw, channel_key)
                kb = kw_daily.setdefault(
                    kkey,
                    {"count": 0, "zero_results": 0, "shop_count": 0, "handoff_count": 0, "products": Counter()},
                )
                kb["count"] += 1
                if r.zero_result:
                    kb["zero_results"] += 1
                if r.conversation_type == "shop":
                    kb["shop_count"] += 1
                if r.handoff_triggered:
                    kb["handoff_count"] += 1
                if isinstance(r.product_ids, list):
                    for pid in r.product_ids[:5]:
                        kb["products"][str(pid)] += 1

        if r.customer_phone and r.channel == "whatsapp":
            nb = numbers.setdefault(
                r.customer_phone,
                {
                    "message_count": 0,
                    "shop_count": 0,
                    "faq_count": 0,
                    "handoff_count": 0,
                    "zero_result_count": 0,
                    "keywords": Counter(),
                    "country_code": r.country_code,
                    "first_seen": r.created_at,
                    "last_seen": r.created_at,
                },
            )
            nb["message_count"] += 1
            if r.conversation_type == "shop":
                nb["shop_count"] += 1
            elif r.conversation_type == "faq":
                nb["faq_count"] += 1
            if r.handoff_triggered:
                nb["handoff_count"] += 1
            if r.zero_result:
                nb["zero_result_count"] += 1
            if kw:
                nb["keywords"][kw] += 1
            if r.created_at and (not nb["first_seen"] or r.created_at < nb["first_seen"]):
                nb["first_seen"] = r.created_at
            if r.created_at and (not nb["last_seen"] or r.created_at > nb["last_seen"]):
                nb["last_seen"] = r.created_at

        if r.session_id and r.channel == "embed":
            sb = sessions.setdefault(
                r.session_id,
                {
                    "message_count": 0,
                    "shop_count": 0,
                    "faq_count": 0,
                    "handoff_count": 0,
                    "keywords": Counter(),
                    "country_code": r.country_code,
                    "region": r.region,
                    "first_seen": r.created_at,
                    "last_seen": r.created_at,
                },
            )
            sb["message_count"] += 1
            if r.conversation_type == "shop":
                sb["shop_count"] += 1
            elif r.conversation_type == "faq":
                sb["faq_count"] += 1
            if r.handoff_triggered:
                sb["handoff_count"] += 1
            if kw:
                sb["keywords"][kw] += 1
            if r.created_at and (not sb["first_seen"] or r.created_at < sb["first_seen"]):
                sb["first_seen"] = r.created_at
            if r.created_at and (not sb["last_seen"] or r.created_at > sb["last_seen"]):
                sb["last_seen"] = r.created_at

        cc = (r.country_code or "")[:8]
        reg = (r.region or "")[:64]
        gkey = (cc, reg, kw or None)
        gb = geo.setdefault(gkey, {"event_count": 0, "phones": set()})
        gb["event_count"] += 1
        if r.customer_phone:
            gb["phones"].add(r.customer_phone)

    for (day, channel), stats in daily.items():
        _upsert_daily(
            db,
            tenant_id=project.tenant_id,
            project_id=project_id,
            day=day,
            channel=channel,
            stats={
                "event_count": stats["event_count"],
                "shop_count": stats["shop_count"],
                "faq_count": stats["faq_count"],
                "chat_count": stats["chat_count"],
                "handoff_count": stats["handoff_count"],
                "zero_result_count": stats["zero_result_count"],
                "unique_phones": len(stats["phones"]),
                "unique_sessions": len(stats["sessions"]),
            },
        )

    db.query(AnalyticsKeywordRollup).filter(
        AnalyticsKeywordRollup.chat_project_id == project_id,
        AnalyticsKeywordRollup.day >= since.date(),
    ).delete(synchronize_session=False)

    prev_week_start = since - timedelta(days=7)
    prev_counts: Counter[str] = Counter()
    for r in rows:
        if r.created_at and r.created_at >= prev_week_start and r.created_at < since:
            pk = _normalize_keyword(r.primary_keyword or "")
            if pk:
                prev_counts[pk] += 1

    for (day, keyword, channel), stats in kw_daily.items():
        score = _keyword_score_v2(
            stats["count"],
            stats["zero_results"],
            stats["shop_count"],
            stats["handoff_count"],
            prev_week_count=prev_counts.get(keyword, 0),
        )
        top_products = [{"product_id": p, "count": c} for p, c in stats["products"].most_common(5)]
        db.add(
            AnalyticsKeywordRollup(
                id=uuid.uuid4(),
                tenant_id=project.tenant_id,
                chat_project_id=project_id,
                day=day,
                keyword=keyword,
                channel=channel,
                count=stats["count"],
                zero_results=stats["zero_results"],
                shop_count=stats["shop_count"],
                handoff_count=stats["handoff_count"],
                score=score,
                top_product_ids=top_products or None,
            )
        )

    for phone, stats in numbers.items():
        rule_score = rule_intent_score(
            stats["shop_count"],
            stats["message_count"],
            stats["handoff_count"],
            stats["zero_result_count"],
        )
        row = (
            db.query(AnalyticsNumberRollup)
            .filter(
                AnalyticsNumberRollup.chat_project_id == project_id,
                AnalyticsNumberRollup.phone_e164 == phone,
            )
            .first()
        )
        top_kw = [{"keyword": k, "count": c} for k, c in stats["keywords"].most_common(10)]
        if not row:
            row = AnalyticsNumberRollup(
                id=uuid.uuid4(),
                tenant_id=project.tenant_id,
                chat_project_id=project_id,
                phone_e164=phone,
            )
            db.add(row)
        row.message_count = stats["message_count"]
        row.shop_count = stats["shop_count"]
        row.faq_count = stats["faq_count"]
        row.handoff_count = stats["handoff_count"]
        row.zero_result_count = stats["zero_result_count"]
        row.top_keywords = top_kw or None
        row.intent_score_rule = rule_score
        row.country_code = stats["country_code"]
        row.first_seen_at = stats["first_seen"]
        row.last_seen_at = stats["last_seen"]
        row.updated_at = datetime.utcnow()

    for session_id, stats in sessions.items():
        rule_score = rule_intent_score(
            stats["shop_count"],
            stats["message_count"],
            stats["handoff_count"],
            0,
        )
        row = (
            db.query(AnalyticsSessionRollup)
            .filter(
                AnalyticsSessionRollup.chat_project_id == project_id,
                AnalyticsSessionRollup.session_id == session_id,
            )
            .first()
        )
        top_kw = [{"keyword": k, "count": c} for k, c in stats["keywords"].most_common(10)]
        if not row:
            row = AnalyticsSessionRollup(
                id=uuid.uuid4(),
                tenant_id=project.tenant_id,
                chat_project_id=project_id,
                session_id=session_id,
            )
            db.add(row)
        row.message_count = stats["message_count"]
        row.shop_count = stats["shop_count"]
        row.faq_count = stats["faq_count"]
        row.handoff_count = stats["handoff_count"]
        row.top_keywords = top_kw or None
        row.intent_score_rule = rule_score
        row.country_code = stats["country_code"]
        row.region = stats["region"]
        row.first_seen_at = stats["first_seen"]
        row.last_seen_at = stats["last_seen"]
        row.updated_at = datetime.utcnow()

    db.query(AnalyticsGeoRollup).filter(AnalyticsGeoRollup.chat_project_id == project_id).delete(
        synchronize_session=False
    )
    for (cc, reg, keyword), stats in geo.items():
        db.add(
            AnalyticsGeoRollup(
                id=uuid.uuid4(),
                tenant_id=project.tenant_id,
                chat_project_id=project_id,
                country_code=cc,
                region=reg,
                keyword=keyword,
                event_count=stats["event_count"],
                unique_phones=len(stats["phones"]),
            )
        )

    db.commit()
    return {"events_processed": len(rows)}


def run_all_project_aggregations(db: Session) -> dict[str, Any]:
    project_ids = [row[0] for row in db.query(ChatProject.id).filter(ChatProject.status == "active").all()]
    totals = {"projects": len(project_ids), "events_processed": 0}
    for pid in project_ids:
        result = run_project_aggregations(db, pid)
        totals["events_processed"] += result.get("events_processed", 0)
    return totals
