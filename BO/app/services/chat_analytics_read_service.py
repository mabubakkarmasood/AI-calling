"""Read-side chat analysis APIs (overview extensions, numbers, map, predictions, etc.)."""
from __future__ import annotations

import csv
import io
import math
import uuid
from collections import Counter, defaultdict
from datetime import datetime, timedelta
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
from app.models.product_project import ProductProject
from app.services.chat_analytics_service import (
    _engine_status,
    _keyword_score_v2,
    _normalize_keyword,
    _parse_dt,
    get_analysis_keywords,
    get_analysis_overview,
    mask_phone,
)
from app.services.chat_analytics_service import hybrid_intent_score
from app.services.chat_ml_service import get_active_model, predict_ml_score
from app.services.chat_trends_service import fetch_keyword_trend, fetch_regional_interest

LIVE_TRENDING_HOURS = 24


def get_conversation_types(
    db: Session,
    project_id: UUID,
    *,
    from_dt: datetime | None = None,
    to_dt: datetime | None = None,
    channel: str | None = None,
    rows: list[Any] | None = None,
    overview: dict[str, Any] | None = None,
) -> dict[str, Any]:
    now = datetime.utcnow()
    start = _parse_dt(from_dt, now - timedelta(days=30))
    end = _parse_dt(to_dt, now)
    ch = (channel or "").strip().lower()
    if overview is None:
        overview = get_analysis_overview(
            db, project_id, from_dt=from_dt, to_dt=to_dt, channel=channel, rows=rows,
        )
    if rows is None:
        q = db.query(ChatAnalyticsEvent).filter(
            ChatAnalyticsEvent.chat_project_id == project_id,
            ChatAnalyticsEvent.created_at >= start,
            ChatAnalyticsEvent.created_at <= end,
        )
        if ch in ("embed", "whatsapp"):
            q = q.filter(ChatAnalyticsEvent.channel == ch)
        rows = q.all()
    daily_by_type: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for r in rows:
        day = r.created_at.strftime("%Y-%m-%d") if r.created_at else ""
        daily_by_type[day][r.conversation_type or "chat"] += 1
        daily_by_type[day][f"channel_{r.channel or 'embed'}"] += 1

    series = []
    for day in sorted(daily_by_type.keys()):
        row = daily_by_type[day]
        series.append({
            "date": day,
            "shop": row.get("shop", 0),
            "faq": row.get("faq", 0),
            "chat": row.get("chat", 0),
            "handoff": row.get("handoff", 0),
            "embed": row.get("channel_embed", 0),
            "whatsapp": row.get("channel_whatsapp", 0),
        })

    return {
        "from": start.isoformat(),
        "to": end.isoformat(),
        "conversation_types": overview["conversation_types"],
        "conversation_types_pct": overview["conversation_types_pct"],
        "channel_split": overview["channel_split"],
        "daily_series": series,
    }


def get_live_trending(db: Session, project_id: UUID) -> dict[str, Any]:
    since = datetime.utcnow() - timedelta(hours=LIVE_TRENDING_HOURS)
    week_ago = datetime.utcnow() - timedelta(days=7)
    rows = (
        db.query(ChatAnalyticsEvent)
        .filter(
            ChatAnalyticsEvent.chat_project_id == project_id,
            ChatAnalyticsEvent.created_at >= since,
            ChatAnalyticsEvent.primary_keyword.isnot(None),
        )
        .all()
    )
    counts: Counter[str] = Counter()
    for r in rows:
        kw = _normalize_keyword(r.primary_keyword or "")
        if kw:
            counts[kw] += 1

    first_seen: dict[str, datetime] = {}
    for r in (
        db.query(ChatAnalyticsEvent)
        .filter(
            ChatAnalyticsEvent.chat_project_id == project_id,
            ChatAnalyticsEvent.primary_keyword.isnot(None),
        )
        .order_by(ChatAnalyticsEvent.created_at.asc())
        .limit(5000)
        .all()
    ):
        kw = _normalize_keyword(r.primary_keyword or "")
        if kw and kw not in first_seen and r.created_at:
            first_seen[kw] = r.created_at

    new_this_week = [
        kw for kw, ts in first_seen.items() if ts >= week_ago
    ][:20]

    trending = [{"keyword": k, "count_24h": c} for k, c in counts.most_common(20)]
    return {"trending_24h": trending, "new_terms_this_week": new_this_week}


def get_analysis_numbers(
    db: Session,
    project_id: UUID,
    *,
    page: int = 1,
    page_size: int = 50,
    sort: str = "intent_score",
    search: str | None = None,
) -> dict[str, Any]:
    page = max(1, page)
    page_size = min(max(1, page_size), 200)
    q = db.query(AnalyticsNumberRollup).filter(AnalyticsNumberRollup.chat_project_id == project_id)
    needle = (search or "").strip()
    if needle:
        q = q.filter(AnalyticsNumberRollup.phone_e164.ilike(f"%{needle}%"))

    rows = q.all()
    project = db.query(ChatProject).filter(ChatProject.id == project_id).first()
    force_rules = bool(project and project.analytics_force_rules_only)
    ml_active = get_active_model(db, project_id) is not None and not force_rules

    enriched = []
    for n in rows:
        rule = n.intent_score_rule or 0.0
        ml = n.intent_score_ml
        conf = n.confidence or "low"
        score = hybrid_intent_score(rule, ml, conf) if ml_active else rule
        enriched.append({
            "phone": mask_phone(n.phone_e164),
            "phone_e164": n.phone_e164,
            "message_count": n.message_count,
            "shop_count": n.shop_count,
            "faq_count": n.faq_count,
            "handoff_count": n.handoff_count,
            "zero_result_count": n.zero_result_count,
            "intent_score": score,
            "intent_score_rule": rule,
            "intent_score_ml": ml,
            "confidence": conf,
            "country_code": n.country_code,
            "top_keywords": n.top_keywords or [],
            "first_seen_at": n.first_seen_at.isoformat() if n.first_seen_at else None,
            "last_seen_at": n.last_seen_at.isoformat() if n.last_seen_at else None,
        })

    sort_key = sort.strip().lower()
    if sort_key == "messages":
        enriched.sort(key=lambda x: (-x["message_count"], x["phone_e164"]))
    elif sort_key == "recent":
        enriched.sort(key=lambda x: (x["last_seen_at"] or "", x["phone_e164"]), reverse=True)
    else:
        enriched.sort(key=lambda x: (-x["intent_score"], -x["message_count"]))

    total = len(enriched)
    offset = (page - 1) * page_size
    page_rows = enriched[offset : offset + page_size]

    return {
        "numbers": page_rows,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": max(1, (total + page_size - 1) // page_size),
        "ml_active": ml_active,
    }


def get_number_detail(db: Session, project_id: UUID, phone: str) -> dict[str, Any] | None:
    row = (
        db.query(AnalyticsNumberRollup)
        .filter(
            AnalyticsNumberRollup.chat_project_id == project_id,
            AnalyticsNumberRollup.phone_e164 == phone,
        )
        .first()
    )
    if not row:
        return None

    events = (
        db.query(ChatAnalyticsEvent)
        .filter(
            ChatAnalyticsEvent.chat_project_id == project_id,
            ChatAnalyticsEvent.customer_phone == phone,
        )
        .order_by(ChatAnalyticsEvent.created_at.desc())
        .limit(100)
        .all()
    )
    timeline = [
        {
            "at": e.created_at.isoformat() if e.created_at else None,
            "type": e.conversation_type,
            "keyword": e.primary_keyword,
            "zero_result": e.zero_result,
            "conversation_id": str(e.conversation_id),
        }
        for e in events
    ]
    return {
        "phone": mask_phone(phone),
        "phone_raw": phone,
        "message_count": row.message_count,
        "shop_count": row.shop_count,
        "faq_count": row.faq_count,
        "handoff_count": row.handoff_count,
        "intent_score": row.intent_score_rule,
        "confidence": row.confidence,
        "top_keywords": row.top_keywords or [],
        "timeline": timeline,
    }


def get_analysis_visitors(
    db: Session,
    project_id: UUID,
    *,
    page: int = 1,
    page_size: int = 50,
) -> dict[str, Any]:
    page = max(1, page)
    page_size = min(max(1, page_size), 200)
    rows = (
        db.query(AnalyticsSessionRollup)
        .filter(AnalyticsSessionRollup.chat_project_id == project_id)
        .order_by(AnalyticsSessionRollup.last_seen_at.desc())
        .all()
    )
    visitors = [
        {
            "session_id": r.session_id,
            "message_count": r.message_count,
            "shop_count": r.shop_count,
            "faq_count": r.faq_count,
            "handoff_count": r.handoff_count,
            "intent_score": r.intent_score_rule,
            "country_code": r.country_code,
            "region": r.region,
            "top_keywords": r.top_keywords or [],
            "first_seen_at": r.first_seen_at.isoformat() if r.first_seen_at else None,
            "last_seen_at": r.last_seen_at.isoformat() if r.last_seen_at else None,
        }
        for r in rows
    ]
    total = len(visitors)
    offset = (page - 1) * page_size
    return {
        "visitors": visitors[offset : offset + page_size],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": max(1, (total + page_size - 1) // page_size),
    }


def get_visitor_detail(db: Session, project_id: UUID, session_id: str) -> dict[str, Any] | None:
    row = (
        db.query(AnalyticsSessionRollup)
        .filter(
            AnalyticsSessionRollup.chat_project_id == project_id,
            AnalyticsSessionRollup.session_id == session_id,
        )
        .first()
    )
    if not row:
        return None
    events = (
        db.query(ChatAnalyticsEvent)
        .filter(
            ChatAnalyticsEvent.chat_project_id == project_id,
            ChatAnalyticsEvent.session_id == session_id,
        )
        .order_by(ChatAnalyticsEvent.created_at.desc())
        .limit(50)
        .all()
    )
    return {
        "session_id": session_id,
        "message_count": row.message_count,
        "shop_count": row.shop_count,
        "faq_count": row.faq_count,
        "top_keywords": row.top_keywords or [],
        "events": [
            {
                "at": e.created_at.isoformat() if e.created_at else None,
                "type": e.conversation_type,
                "keyword": e.primary_keyword,
                "conversation_id": str(e.conversation_id),
            }
            for e in events
        ],
    }


def get_analysis_map(
    db: Session,
    project_id: UUID,
    *,
    keyword: str | None = None,
    layer: str = "chat",
) -> dict[str, Any]:
    project = db.query(ChatProject).filter(ChatProject.id == project_id).first()
    kw = _normalize_keyword(keyword) if keyword else None

    if layer == "market" and project and project.analytics_external_market_enabled and kw:
        return {
            "layer": "market",
            "keyword": kw,
            "regions": fetch_regional_interest(kw),
        }

    q = db.query(AnalyticsGeoRollup).filter(AnalyticsGeoRollup.chat_project_id == project_id)
    if kw:
        q = q.filter(AnalyticsGeoRollup.keyword == kw)
    else:
        q = q.filter(AnalyticsGeoRollup.keyword.is_(None))

    points = [
        {
            "country_code": r.country_code,
            "region": r.region,
            "event_count": r.event_count,
            "unique_phones": r.unique_phones,
        }
        for r in q.all()
    ]
    return {"layer": "chat", "keyword": kw, "points": points}


def get_zero_result_keywords(
    db: Session,
    project_id: UUID,
    *,
    limit: int = 50,
    from_dt: datetime | None = None,
    to_dt: datetime | None = None,
    channel: str | None = None,
    rows: list[Any] | None = None,
) -> dict[str, Any]:
    if rows is not None:
        rows = [r for r in rows if r.zero_result and r.primary_keyword]
    else:
        now = datetime.utcnow()
        start = _parse_dt(from_dt, now - timedelta(days=30))
        end = _parse_dt(to_dt, now)
        q = db.query(ChatAnalyticsEvent).filter(
            ChatAnalyticsEvent.chat_project_id == project_id,
            ChatAnalyticsEvent.zero_result.is_(True),
            ChatAnalyticsEvent.primary_keyword.isnot(None),
            ChatAnalyticsEvent.created_at >= start,
            ChatAnalyticsEvent.created_at <= end,
        )
        if channel and channel.lower() not in ("all", ""):
            q = q.filter(ChatAnalyticsEvent.channel == channel.lower())
        rows = q.all()
    counts: Counter[str] = Counter()
    for r in rows:
        kw = _normalize_keyword(r.primary_keyword or "")
        if kw:
            counts[kw] += 1
    items = [{"keyword": k, "count": c} for k, c in counts.most_common(limit)]
    return {"zero_result_keywords": items, "total": len(items)}


def get_term_products(db: Session, project_id: UUID, term: str) -> dict[str, Any]:
    from uuid import UUID as PyUUID

    from app.models.product import Product
    from app.services.catalog_checkout_url import build_checkout_url

    kw = _normalize_keyword(term)
    rows = (
        db.query(ChatAnalyticsEvent)
        .filter(
            ChatAnalyticsEvent.chat_project_id == project_id,
            ChatAnalyticsEvent.primary_keyword == kw,
        )
        .all()
    )
    product_counts: Counter[str] = Counter()
    for r in rows:
        if isinstance(r.product_ids, list):
            for pid in r.product_ids:
                product_counts[str(pid)] += 1

    uuid_ids: list[PyUUID] = []
    for pid in product_counts:
        try:
            uuid_ids.append(PyUUID(str(pid)))
        except (ValueError, TypeError):
            continue

    by_id: dict[str, Product] = {}
    if uuid_ids:
        for p in db.query(Product).filter(Product.id.in_(uuid_ids)).all():
            by_id[str(p.id)] = p

    catalog = None
    chat_project = db.query(ChatProject).filter(ChatProject.id == project_id).first()
    if chat_project and chat_project.product_project_id:
        catalog = (
            db.query(ProductProject)
            .filter(ProductProject.id == chat_project.product_project_id)
            .first()
        )

    products = []
    for pid, count in product_counts.most_common(20):
        prod = by_id.get(pid)
        url = None
        title = None
        if prod:
            title = prod.name
            if prod.store_url and str(prod.store_url).strip():
                url = str(prod.store_url).strip()
            elif catalog:
                built = build_checkout_url(catalog, prod)
                if built:
                    url = built
        products.append({
            "product_id": pid,
            "count": count,
            "title": title,
            "product_url": url,
        })

    return {
        "keyword": kw,
        "products": products,
    }


def get_keyword_searchers(
    db: Session,
    project_id: UUID,
    term: str,
    *,
    from_dt: datetime | None = None,
    to_dt: datetime | None = None,
    channel: str | None = None,
) -> dict[str, Any]:
    """Per-searcher breakdown for one keyword (phones, questions, counts)."""
    kw = _normalize_keyword(term)
    now = datetime.utcnow()
    start = _parse_dt(from_dt, now - timedelta(days=30))
    end = _parse_dt(to_dt, now)

    q = db.query(ChatAnalyticsEvent).filter(
        ChatAnalyticsEvent.chat_project_id == project_id,
        ChatAnalyticsEvent.primary_keyword == kw,
        ChatAnalyticsEvent.created_at >= start,
        ChatAnalyticsEvent.created_at <= end,
    )
    ch = (channel or "").strip().lower()
    if ch in ("embed", "whatsapp"):
        q = q.filter(ChatAnalyticsEvent.channel == ch)

    rows = q.order_by(ChatAnalyticsEvent.created_at.desc()).all()

    buckets: dict[str, dict[str, Any]] = {}
    for r in rows:
        if r.customer_phone:
            key = f"phone:{r.customer_phone}"
            id_type = "phone"
            identifier = r.customer_phone
        elif r.session_id:
            key = f"session:{r.session_id}"
            id_type = "session"
            identifier = r.session_id
        else:
            key = f"anon:{r.id}"
            id_type = "anonymous"
            identifier = "Unknown"

        bucket = buckets.setdefault(
            key,
            {
                "identifier": identifier,
                "identifier_type": id_type,
                "phone": r.customer_phone,
                "session_id": r.session_id if id_type == "session" else None,
                "channel": r.channel or "embed",
                "search_count": 0,
                "questions": [],
            },
        )
        bucket["search_count"] += 1
        body = (r.customer_body or "").strip()
        if body and body not in bucket["questions"] and len(bucket["questions"]) < 5:
            bucket["questions"].append(body)

    searchers = sorted(buckets.values(), key=lambda x: (-x["search_count"], str(x["identifier"])))
    for s in searchers:
        qs = s.pop("questions", [])
        s["last_question"] = qs[0] if qs else None
        s["sample_questions"] = qs

    return {
        "keyword": kw,
        "from": start.isoformat(),
        "to": end.isoformat(),
        "searchers": searchers,
        "total_searchers": len(searchers),
        "total_searches": sum(s["search_count"] for s in searchers),
    }


def get_recommended_actions(db: Session, project_id: UUID) -> dict[str, Any]:
    zero = get_zero_result_keywords(db, project_id, limit=10)
    actions: list[dict[str, str]] = []
    for item in zero["zero_result_keywords"][:5]:
        actions.append({
            "type": "add_skus",
            "title": f"Add SKUs for '{item['keyword']}'",
            "detail": f"{item['count']} zero-result shop searches",
        })

    handoffs = (
        db.query(func.count(ChatAnalyticsEvent.id))
        .filter(
            ChatAnalyticsEvent.chat_project_id == project_id,
            ChatAnalyticsEvent.channel == "whatsapp",
            ChatAnalyticsEvent.handoff_triggered.is_(True),
        )
        .scalar()
        or 0
    )
    shop_wa = (
        db.query(func.count(ChatAnalyticsEvent.id))
        .filter(
            ChatAnalyticsEvent.chat_project_id == project_id,
            ChatAnalyticsEvent.channel == "whatsapp",
            ChatAnalyticsEvent.conversation_type == "shop",
        )
        .scalar()
        or 0
    )
    if handoffs > 0 and shop_wa > 0 and handoffs / shop_wa > 0.15:
        actions.append({
            "type": "review_faq",
            "title": "Review FAQ coverage on WhatsApp",
            "detail": f"Handoff rate {round(100 * handoffs / shop_wa, 1)}% on shop chats",
        })

    return {"actions": actions}


def get_predictions(db: Session, project_id: UUID) -> dict[str, Any]:
    live = get_live_trending(db, project_id)
    rollups = (
        db.query(AnalyticsKeywordRollup)
        .filter(AnalyticsKeywordRollup.chat_project_id == project_id)
        .order_by(AnalyticsKeywordRollup.day.desc())
        .limit(500)
        .all()
    )
    by_kw: dict[str, list[int]] = defaultdict(list)
    for r in rollups:
        by_kw[r.keyword].append(r.count)

    forecasts = []
    for kw, counts in by_kw.items():
        if len(counts) < 3:
            continue
        avg = sum(counts[:7]) / min(7, len(counts))
        forecasts.append({"keyword": kw, "forecast_7d": round(avg * 7, 1), "recent_avg_daily": round(avg, 2)})

    forecasts.sort(key=lambda x: -x["forecast_7d"])
    daily = (
        db.query(AnalyticsDailyRollup)
        .filter(AnalyticsDailyRollup.chat_project_id == project_id, AnalyticsDailyRollup.channel == "all")
        .order_by(AnalyticsDailyRollup.day.desc())
        .limit(14)
        .all()
    )
    handoff_spike = None
    if len(daily) >= 7:
        recent = sum(r.handoff_count for r in daily[:3])
        prior = sum(r.handoff_count for r in daily[3:7])
        if prior > 0 and recent / prior > 1.5:
            handoff_spike = {
                "alert": "handoff_spike",
                "recent_3d": recent,
                "prior_4d": prior,
            }

    return {
        "trending_terms": live["trending_24h"],
        "forecasts": forecasts[:15],
        "alerts": [handoff_spike] if handoff_spike else [],
    }


def get_analysis_settings(db: Session, project: ChatProject) -> dict[str, Any]:
    engine = _engine_status(db, project.id)
    return {
        "analytics_hybrid_enabled": project.analytics_hybrid_enabled,
        "analytics_geo_enabled": project.analytics_geo_enabled,
        "analytics_external_market_enabled": project.analytics_external_market_enabled,
        "analytics_retention_days": project.analytics_retention_days,
        "analytics_force_rules_only": project.analytics_force_rules_only,
        **engine,
    }


def update_analysis_settings(db: Session, project: ChatProject, payload: dict[str, Any]) -> dict[str, Any]:
    for field in (
        "analytics_hybrid_enabled",
        "analytics_geo_enabled",
        "analytics_external_market_enabled",
        "analytics_force_rules_only",
    ):
        if field in payload and payload[field] is not None:
            setattr(project, field, bool(payload[field]))
    if "analytics_retention_days" in payload and payload["analytics_retention_days"] is not None:
        project.analytics_retention_days = max(30, min(365, int(payload["analytics_retention_days"])))
    db.commit()
    db.refresh(project)
    return get_analysis_settings(db, project)


def get_combined_keywords(
    db: Session,
    project_id: UUID,
    *,
    page: int = 1,
    page_size: int = 50,
) -> dict[str, Any]:
    kws = get_analysis_keywords(db, project_id, page=page, page_size=page_size)
    project = db.query(ChatProject).filter(ChatProject.id == project_id).first()
    if not project or not project.analytics_external_market_enabled:
        return {**kws, "market_enabled": False}

    combined = []
    for row in kws["keywords"]:
        trend = fetch_keyword_trend(row["keyword"])
        combined.append({**row, "market_interest_index": trend.get("interest_index"), "trend_direction": trend.get("trend_direction")})
    return {**kws, "keywords": combined, "market_enabled": True}


def export_analysis_csv(db: Session, project_id: UUID, export_type: str) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    if export_type == "numbers":
        data = get_analysis_numbers(db, project_id, page=1, page_size=10000)
        writer.writerow(["phone", "messages", "shop", "faq", "handoffs", "intent_score", "confidence"])
        for n in data["numbers"]:
            writer.writerow([
                n["phone"],
                n["message_count"],
                n["shop_count"],
                n["faq_count"],
                n["handoff_count"],
                n["intent_score"],
                n["confidence"],
            ])
    else:
        data = get_analysis_keywords(db, project_id, page=1, page_size=10000)
        writer.writerow(["keyword", "count", "score", "zero_results", "shop_count"])
        for k in data["keywords"]:
            writer.writerow([k["keyword"], k["count"], k["score"], k["zero_results"], k["shop_count"]])
    return buf.getvalue()


def record_conversion(db: Session, project_id: UUID, *, session_id: str | None, phone: str | None, order_ref: str) -> dict[str, Any]:
    q = db.query(ChatAnalyticsEvent).filter(ChatAnalyticsEvent.chat_project_id == project_id)
    if phone:
        q = q.filter(ChatAnalyticsEvent.customer_phone == phone)
    elif session_id:
        q = q.filter(ChatAnalyticsEvent.session_id == session_id)
    else:
        return {"updated": 0}

    row = q.order_by(ChatAnalyticsEvent.created_at.desc()).first()
    if not row:
        return {"updated": 0}

    payload = dict(row.analysis_payload or {})
    payload["converted"] = True
    payload["conversion_order_ref"] = order_ref
    payload["converted_at"] = datetime.utcnow().isoformat()
    row.analysis_payload = payload
    db.commit()
    return {"updated": 1, "event_id": str(row.id)}


def cluster_keywords(db: Session, project_id: UUID, *, limit: int = 30) -> dict[str, Any]:
    kws = get_analysis_keywords(db, project_id, page=1, page_size=limit)
    terms = [k["keyword"] for k in kws["keywords"]]
    clusters: list[dict[str, Any]] = []
    used: set[str] = set()
    for i, term in enumerate(terms):
        if term in used:
            continue
        words = set(term.split())
        group = [term]
        used.add(term)
        for other in terms[i + 1 :]:
            if other in used:
                continue
            ow = set(other.split())
            if words and ow and len(words & ow) / max(1, len(words | ow)) >= 0.5:
                group.append(other)
                used.add(other)
        clusters.append({"label": term, "terms": group, "size": len(group)})
    return {"clusters": clusters}


def detect_anomalies(db: Session, project_id: UUID) -> dict[str, Any]:
    daily = (
        db.query(AnalyticsDailyRollup)
        .filter(AnalyticsDailyRollup.chat_project_id == project_id, AnalyticsDailyRollup.channel == "all")
        .order_by(AnalyticsDailyRollup.day.asc())
        .limit(30)
        .all()
    )
    if len(daily) < 5:
        return {"anomalies": []}

    counts = [d.event_count for d in daily]
    mean = sum(counts) / len(counts)
    variance = sum((c - mean) ** 2 for c in counts) / len(counts)
    std = math.sqrt(variance) if variance else 1.0
    anomalies = []
    for d, c in zip(daily, counts):
        z = (c - mean) / std if std else 0
        if abs(z) >= 2.0:
            anomalies.append({
                "date": d.day.isoformat(),
                "event_count": c,
                "z_score": round(z, 2),
                "type": "spike" if z > 0 else "drop",
            })
    return {"anomalies": anomalies}
