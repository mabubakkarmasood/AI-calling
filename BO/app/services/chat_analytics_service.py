"""Chat intelligence: event ingestion and read-side aggregations."""
from __future__ import annotations

import logging
import re
import uuid
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.chat_analytics_event import ChatAnalyticsEvent
from app.models.chat_conversation import ChatConversation, ChatMessage
from app.models.chat_project_contact import ChatProjectContact

logger = logging.getLogger(__name__)

LGBM_MIN_UNIQUE_NUMBERS = 500
LGBM_MIN_SHOP_EVENTS = 2000

def country_code_from_phone(phone: str | None) -> str | None:
    from app.utils.phone_regions import country_from_phone

    return country_from_phone(phone)


def _normalize_keyword(term: str) -> str:
    t = (term or "").strip().lower()
    t = re.sub(r"\s+", " ", t)
    return t[:255]


def _keywords_from_search(last_search: dict[str, Any]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for key in ("product_search_terms", "beta_search_terms", "alpha_search_terms"):
        raw = last_search.get(key)
        if isinstance(raw, list):
            for item in raw:
                norm = _normalize_keyword(str(item))
                if norm and norm not in seen:
                    seen.add(norm)
                    out.append(norm)
    intent = _normalize_keyword(str(last_search.get("search_intent") or ""))
    if intent and intent not in seen:
        out.insert(0, intent)
    category = _normalize_keyword(str(last_search.get("category_filter") or ""))
    if category and category not in seen:
        out.append(category)
    return out[:20]


def _pick_primary_keyword(keywords: list[str], customer_body: str) -> str | None:
    if keywords:
        return keywords[0]
    body = _normalize_keyword(customer_body)
    if len(body) >= 2:
        return body[:255]
    return None


def _conversation_type(
    *,
    reply_mode: str,
    handoff: bool,
    search_catalog: bool,
    search_docs: bool,
    is_smalltalk: bool,
    products_shown: int,
) -> str:
    if handoff:
        return "handoff"
    if is_smalltalk:
        return "chat"
    if search_docs and not search_catalog:
        return "faq"
    if reply_mode == "shop" or search_catalog or products_shown > 0:
        return "shop"
    if search_docs:
        return "faq"
    return "chat"


def _product_meta(products: list[dict[str, Any]] | None) -> tuple[list[str], list[str], int]:
    if not products:
        return [], [], 0
    ids: list[str] = []
    categories: list[str] = []
    seen_cat: set[str] = set()
    for p in products:
        if not isinstance(p, dict):
            continue
        pid = str(p.get("id") or "").strip()
        if pid:
            ids.append(pid)
        cat = _normalize_keyword(str(p.get("category") or ""))
        if cat and cat not in seen_cat:
            seen_cat.add(cat)
            categories.append(cat)
    return ids, categories, len(ids)


def record_analytics_after_ai_reply(
    db: Session,
    conversation: ChatConversation,
    ai_message: ChatMessage,
    *,
    channel: str,
    cache_hit: bool = False,
    handoff_triggered: bool = False,
    tokens_used: int = 0,
    geo: dict[str, str | None] | None = None,
    event_at: datetime | None = None,
) -> ChatAnalyticsEvent | None:
    """Persist one analytics row after customer + AI messages exist."""
    try:
        db.refresh(conversation)
        customer_msg = (
            db.query(ChatMessage)
            .filter(
                ChatMessage.conversation_id == conversation.id,
                ChatMessage.sender_type == "customer",
                ChatMessage.created_at <= ai_message.created_at,
            )
            .order_by(ChatMessage.created_at.desc())
            .first()
        )
        ctx = conversation.shopping_context if isinstance(conversation.shopping_context, dict) else {}
        last_search = ctx.get("last_search") if isinstance(ctx.get("last_search"), dict) else {}
        reply_mode = str(ctx.get("last_reply_mode") or "chat").strip().lower() or "chat"

        keywords = _keywords_from_search(last_search)
        customer_body = (customer_msg.body if customer_msg else "") or ""
        primary = _pick_primary_keyword(keywords, customer_body)

        products = ai_message.products if isinstance(ai_message.products, list) else []
        product_ids, categories, products_count = _product_meta(products)

        search_catalog = bool(last_search.get("product_search_terms") or last_search.get("beta_search_terms"))
        search_docs = reply_mode == "policy"
        is_smalltalk = reply_mode == "chat" and not keywords and not products_count

        zero_result = reply_mode == "shop" and products_count == 0 and bool(keywords or search_catalog)

        payload = dict(last_search) if last_search else {}
        if products_count > 0 and isinstance(products, list):
            try:
                from app.services.chat_relevance_service import score_products_for_event

                rel = score_products_for_event(
                    customer_body,
                    search_intent=str(last_search.get("search_intent") or "") or None,
                    keywords=keywords,
                    products=products,
                )
                payload["_relevance_avg_pct"] = rel["avg_pct"]
                payload["_relevance_top_pct"] = rel["top_pct"]
            except Exception:
                pass

        conv_type = _conversation_type(
            reply_mode=reply_mode,
            handoff=handoff_triggered,
            search_catalog=search_catalog,
            search_docs=search_docs,
            is_smalltalk=is_smalltalk,
            products_shown=products_count,
        )

        phone = (conversation.customer_phone or "").strip() or None
        geo = geo or {}
        event = ChatAnalyticsEvent(
            id=uuid.uuid4(),
            tenant_id=conversation.tenant_id,
            chat_project_id=conversation.chat_project_id,
            conversation_id=conversation.id,
            customer_message_id=customer_msg.id if customer_msg else None,
            ai_message_id=ai_message.id,
            channel=(channel or conversation.channel or "embed").strip().lower(),
            customer_phone=phone,
            session_id=(conversation.session_id or "").strip() or None,
            country_code=geo.get("country_code") or country_code_from_phone(phone),
            region=geo.get("region"),
            city=geo.get("city"),
            client_ip=geo.get("client_ip"),
            customer_body=customer_body[:2000] if customer_body else None,
            search_intent=(last_search.get("search_intent") or None),
            primary_keyword=primary,
            keywords=keywords or None,
            analysis_payload=payload or None,
            reply_mode=reply_mode,
            conversation_type=conv_type,
            search_catalog=search_catalog,
            search_docs=search_docs,
            is_smalltalk=is_smalltalk,
            handoff_triggered=handoff_triggered,
            zero_result=zero_result,
            products_shown_count=products_count,
            product_ids=product_ids or None,
            categories_shown=categories or None,
            cache_hit=cache_hit,
            docs_query=(last_search.get("docs_query") or None),
            refers_recent_product=bool(last_search.get("refers_recent_product")),
            price_min=last_search.get("price_min"),
            price_max=last_search.get("price_max"),
            query_style=(last_search.get("query_style") or None),
            tokens_used=tokens_used or None,
            created_at=event_at or ai_message.created_at or datetime.utcnow(),
        )
        db.add(event)
        db.commit()
        return event
    except Exception as exc:
        logger.warning("chat analytics event failed: %s", exc)
        db.rollback()
        return None


def record_analytics_handoff(
    db: Session,
    conversation: ChatConversation,
    customer_message: ChatMessage,
    *,
    channel: str,
) -> ChatAnalyticsEvent | None:
    try:
        phone = (conversation.customer_phone or "").strip() or None
        body = (customer_message.body or "").strip()
        event = ChatAnalyticsEvent(
            id=uuid.uuid4(),
            tenant_id=conversation.tenant_id,
            chat_project_id=conversation.chat_project_id,
            conversation_id=conversation.id,
            customer_message_id=customer_message.id,
            ai_message_id=None,
            channel=(channel or conversation.channel or "embed").strip().lower(),
            customer_phone=phone,
            session_id=(conversation.session_id or "").strip() or None,
            country_code=country_code_from_phone(phone),
            customer_body=body[:2000] if body else None,
            primary_keyword=_pick_primary_keyword([], body),
            reply_mode="chat",
            conversation_type="handoff",
            handoff_triggered=True,
            created_at=datetime.utcnow(),
        )
        db.add(event)
        db.commit()
        return event
    except Exception as exc:
        logger.warning("chat analytics handoff event failed: %s", exc)
        db.rollback()
        return None


def _parse_dt(value: datetime | None, default: datetime) -> datetime:
    return value if value is not None else default


def count_unique_whatsapp_numbers(db: Session, project_id: UUID) -> dict[str, int]:
    """Distinct WhatsApp phones in analytics vs live chat conversations."""
    in_analytics = (
        db.query(func.count(func.distinct(ChatAnalyticsEvent.customer_phone)))
        .filter(
            ChatAnalyticsEvent.chat_project_id == project_id,
            ChatAnalyticsEvent.customer_phone.isnot(None),
            ChatAnalyticsEvent.customer_phone != "",
            ChatAnalyticsEvent.channel == "whatsapp",
        )
        .scalar()
        or 0
    )
    in_chats = (
        db.query(func.count(func.distinct(ChatConversation.customer_phone)))
        .filter(
            ChatConversation.chat_project_id == project_id,
            ChatConversation.channel == "whatsapp",
            ChatConversation.customer_phone.isnot(None),
            ChatConversation.customer_phone != "",
        )
        .scalar()
        or 0
    )
    # Progress bar: show numbers actually receiving WhatsApp (Chat Records source).
    # ML training still requires enough rows in chat_analytics_events.
    display = max(int(in_analytics), int(in_chats))
    return {
        "unique_whatsapp_numbers": display,
        "unique_whatsapp_numbers_analytics": int(in_analytics),
        "unique_whatsapp_numbers_chats": int(in_chats),
    }


def _engine_status(db: Session, project_id: UUID) -> dict[str, Any]:
    counts = count_unique_whatsapp_numbers(db, project_id)
    unique_numbers = counts["unique_whatsapp_numbers"]
    shop_events = (
        db.query(func.count(ChatAnalyticsEvent.id))
        .filter(
            ChatAnalyticsEvent.chat_project_id == project_id,
            ChatAnalyticsEvent.conversation_type == "shop",
        )
        .scalar()
        or 0
    )
    if unique_numbers >= LGBM_MIN_UNIQUE_NUMBERS and shop_events >= LGBM_MIN_SHOP_EVENTS:
        status = "ai_ready"
        label = "AI-ready (LightGBM auto when pipeline enabled)"
    elif unique_numbers >= 100 or shop_events >= 200:
        status = "collecting"
        label = "Collecting data"
    else:
        status = "standard"
        label = "Standard (rules-based scores)"
    return {
        "engine": status,
        "engine_label": label,
        "unique_whatsapp_numbers": int(unique_numbers),
        "unique_whatsapp_numbers_analytics": counts["unique_whatsapp_numbers_analytics"],
        "unique_whatsapp_numbers_chats": counts["unique_whatsapp_numbers_chats"],
        "shop_events_total": int(shop_events),
        "lightgbm_min_numbers": LGBM_MIN_UNIQUE_NUMBERS,
        "lightgbm_min_shop_events": LGBM_MIN_SHOP_EVENTS,
    }


def get_analysis_overview(
    db: Session,
    project_id: UUID,
    *,
    from_dt: datetime | None = None,
    to_dt: datetime | None = None,
    channel: str | None = None,
    rows: list[Any] | None = None,
) -> dict[str, Any]:
    now = datetime.utcnow()
    start = _parse_dt(from_dt, now - timedelta(days=30))
    end = _parse_dt(to_dt, now)

    ch = (channel or "").strip().lower()
    if rows is None:
        q = db.query(ChatAnalyticsEvent).filter(
            ChatAnalyticsEvent.chat_project_id == project_id,
            ChatAnalyticsEvent.created_at >= start,
            ChatAnalyticsEvent.created_at <= end,
        )
        if ch in ("embed", "whatsapp"):
            q = q.filter(ChatAnalyticsEvent.channel == ch)
        rows = q.all()
    total_events = len(rows)
    type_counts: Counter[str] = Counter()
    channel_counts: Counter[str] = Counter()
    zero_results = 0
    handoffs = 0
    for r in rows:
        type_counts[r.conversation_type or "chat"] += 1
        channel_counts[r.channel or "embed"] += 1
        if r.zero_result:
            zero_results += 1
        if r.handoff_triggered:
            handoffs += 1

    unique_wa = len({r.customer_phone for r in rows if r.customer_phone and r.channel == "whatsapp"})
    unique_web = len({r.session_id for r in rows if r.session_id and r.channel == "embed"})
    unique_searchers = unique_wa + unique_web

    contacts_total = (
        db.query(func.count(ChatProjectContact.id))
        .filter(ChatProjectContact.chat_project_id == project_id)
        .scalar()
        or 0
    )

    engine = _engine_status(db, project_id)

    shop_pct = round(100.0 * type_counts.get("shop", 0) / total_events, 1) if total_events else 0.0
    faq_pct = round(100.0 * type_counts.get("faq", 0) / total_events, 1) if total_events else 0.0
    chat_pct = round(100.0 * type_counts.get("chat", 0) / total_events, 1) if total_events else 0.0
    handoff_pct = round(100.0 * type_counts.get("handoff", 0) / total_events, 1) if total_events else 0.0

    daily: dict[str, int] = defaultdict(int)
    for r in rows:
        day = r.created_at.strftime("%Y-%m-%d") if r.created_at else ""
        if day:
            daily[day] += 1
    daily_series = [{"date": d, "events": daily[d]} for d in sorted(daily.keys())]

    return {
        "from": start.isoformat(),
        "to": end.isoformat(),
        "channel_filter": ch or "all",
        "total_events": total_events,
        "unique_whatsapp_numbers": unique_wa,
        "unique_website_sessions": unique_web,
        "unique_searchers": unique_searchers,
        "whatsapp_contacts_total": int(contacts_total),
        "zero_result_events": zero_results,
        "handoff_events": handoffs,
        "conversation_types": {
            "shop": type_counts.get("shop", 0),
            "faq": type_counts.get("faq", 0),
            "chat": type_counts.get("chat", 0),
            "handoff": type_counts.get("handoff", 0),
        },
        "conversation_types_pct": {
            "shop": shop_pct,
            "faq": faq_pct,
            "chat": chat_pct,
            "handoff": handoff_pct,
        },
        "channel_split": {
            "embed": channel_counts.get("embed", 0),
            "whatsapp": channel_counts.get("whatsapp", 0),
        },
        "daily_events": daily_series,
        **engine,
    }


def _keyword_score(count: int, zero_results: int, shop_count: int) -> float:
    return _keyword_score_v2(count, zero_results, shop_count, 0, 0)


def _keyword_score_v2(
    count: int,
    zero_results: int,
    shop_count: int,
    handoff_count: int,
    prev_week_count: int = 0,
) -> float:
    if count <= 0:
        return 0.0
    success_rate = max(0, shop_count - zero_results) / count
    shop_rate = shop_count / count
    handoff_penalty = 1.0 - min(1.0, handoff_count / max(1, count))
    if prev_week_count > 0:
        wow = min(2.0, count / prev_week_count)
    elif count >= 5:
        wow = 1.2
    else:
        wow = 1.0
    volume_factor = min(1.0, count / 25.0)
    return round(
        min(
            100.0,
            25.0 * volume_factor
            + 35.0 * success_rate
            + 20.0 * shop_rate
            + 10.0 * handoff_penalty
            + 10.0 * min(1.0, wow / 2.0),
        ),
        1,
    )


def rule_intent_score(
    shop_count: int,
    message_count: int,
    handoff_count: int,
    zero_result_count: int,
) -> float:
    if message_count <= 0:
        return 0.0
    shop_ratio = shop_count / message_count
    engagement = min(1.0, message_count / 10.0)
    handoff_boost = 0.15 if handoff_count > 0 else 0.0
    zero_penalty = (zero_result_count / message_count) * 0.2
    return round(min(100.0, 50.0 * shop_ratio + 40.0 * engagement + handoff_boost * 100 - zero_penalty * 100), 1)


def hybrid_intent_score(rule_score: float, ml_score: float | None, confidence: str) -> float:
    if ml_score is None or confidence == "low":
        return rule_score
    return round(0.4 * rule_score + 0.6 * ml_score, 1)


def mask_phone(phone: str | None) -> str | None:
    if not phone:
        return None
    digits = re.sub(r"\D", "", phone)
    if len(digits) <= 4:
        return "***"
    return f"{'*' * (len(digits) - 4)}{digits[-4:]}"


def get_analysis_keywords(
    db: Session,
    project_id: UUID,
    *,
    from_dt: datetime | None = None,
    to_dt: datetime | None = None,
    channel: str | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 50,
    rows: list[Any] | None = None,
) -> dict[str, Any]:
    now = datetime.utcnow()
    start = _parse_dt(from_dt, now - timedelta(days=30))
    end = _parse_dt(to_dt, now)
    page = max(1, page)
    page_size = min(max(1, page_size), 200)

    ch = (channel or "").strip().lower()
    needle = (search or "").strip().lower()
    if rows is None:
        q = db.query(ChatAnalyticsEvent).filter(
            ChatAnalyticsEvent.chat_project_id == project_id,
            ChatAnalyticsEvent.created_at >= start,
            ChatAnalyticsEvent.created_at <= end,
            ChatAnalyticsEvent.primary_keyword.isnot(None),
        )
        if ch in ("embed", "whatsapp"):
            q = q.filter(ChatAnalyticsEvent.channel == ch)
        rows = q.all()
    else:
        rows = [r for r in rows if r.primary_keyword]

    stats: dict[str, dict[str, Any]] = {}
    for r in rows:
        kw = _normalize_keyword(r.primary_keyword or "")
        if not kw:
            continue
        if needle and needle not in kw:
            continue
        bucket = stats.setdefault(
            kw,
            {
                "keyword": kw,
                "count": 0,
                "zero_results": 0,
                "shop_count": 0,
                "handoff_count": 0,
                "channels": Counter(),
                "product_ids": Counter(),
                "phones": set(),
                "sessions": set(),
            },
        )
        bucket["count"] += 1
        if r.zero_result:
            bucket["zero_results"] += 1
        if r.conversation_type == "shop":
            bucket["shop_count"] += 1
        if r.handoff_triggered:
            bucket["handoff_count"] += 1
        bucket["channels"][r.channel or "embed"] += 1
        if r.customer_phone:
            bucket["phones"].add(r.customer_phone)
        if r.session_id:
            bucket["sessions"].add(r.session_id)
        if isinstance(r.product_ids, list):
            for pid in r.product_ids[:5]:
                bucket["product_ids"][str(pid)] += 1

    ranked = []
    for kw, data in stats.items():
        top_products = [
            {"product_id": pid, "count": cnt}
            for pid, cnt in data["product_ids"].most_common(5)
        ]
        ranked.append({
            "keyword": kw,
            "count": data["count"],
            "unique_searchers": len(data.get("phones", set())) + len(data.get("sessions", set())),
            "score": _keyword_score_v2(
                data["count"],
                data["zero_results"],
                data["shop_count"],
                data["handoff_count"],
            ),
            "zero_results": data["zero_results"],
            "shop_count": data["shop_count"],
            "handoff_count": data["handoff_count"],
            "channel_split": dict(data["channels"]),
            "top_products": top_products,
        })
    ranked.sort(key=lambda x: (-x["score"], -x["count"], x["keyword"]))

    total = len(ranked)
    offset = (page - 1) * page_size
    page_rows = ranked[offset : offset + page_size]
    total_pages = max(1, (total + page_size - 1) // page_size)

    return {
        "from": start.isoformat(),
        "to": end.isoformat(),
        "channel_filter": ch or "all",
        "search": needle or None,
        "keywords": page_rows,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
    }


def get_analytics_health(db: Session, project_id: UUID) -> dict[str, int | bool]:
    """Compare analytics events vs existing AI messages (for empty-dashboard diagnosis)."""
    events_total = (
        db.query(func.count(ChatAnalyticsEvent.id))
        .filter(ChatAnalyticsEvent.chat_project_id == project_id)
        .scalar()
        or 0
    )
    ai_messages_total = (
        db.query(func.count(ChatMessage.id))
        .filter(
            ChatMessage.chat_project_id == project_id,
            ChatMessage.sender_type == "ai",
        )
        .scalar()
        or 0
    )
    conversations_total = (
        db.query(func.count(ChatConversation.id))
        .filter(ChatConversation.chat_project_id == project_id)
        .scalar()
        or 0
    )
    return {
        "analytics_events_total": int(events_total),
        "ai_messages_total": int(ai_messages_total),
        "conversations_total": int(conversations_total),
        "needs_backfill": int(ai_messages_total) > 0 and int(events_total) < int(ai_messages_total),
    }


def run_analytics_backfill(
    db: Session,
    project_id: UUID,
    *,
    limit: int = 10000,
) -> dict[str, int]:
    """Create analytics events from historical AI replies (idempotent per ai_message_id)."""
    from app.services.chat_analytics_aggregation_service import run_project_aggregations

    created = 0
    skipped = 0
    convs = (
        db.query(ChatConversation)
        .filter(ChatConversation.chat_project_id == project_id)
        .order_by(ChatConversation.created_at.asc())
        .all()
    )
    for conv in convs:
        ai_msgs = (
            db.query(ChatMessage)
            .filter(
                ChatMessage.conversation_id == conv.id,
                ChatMessage.sender_type == "ai",
            )
            .order_by(ChatMessage.created_at.asc())
            .all()
        )
        for ai in ai_msgs:
            exists = (
                db.query(ChatAnalyticsEvent.id)
                .filter(ChatAnalyticsEvent.ai_message_id == ai.id)
                .first()
            )
            if exists:
                skipped += 1
                continue
            event = record_analytics_after_ai_reply(
                db,
                conv,
                ai,
                channel=conv.channel or "embed",
                event_at=ai.created_at,
            )
            if event:
                created += 1
            if created >= limit:
                break
        if created >= limit:
            break

    if created > 0:
        run_project_aggregations(db, project_id)

    return {"created_events": created, "skipped_existing": skipped}
