"""Zero-result keyword catalog audit - why searches returned no products."""
from __future__ import annotations

import logging
import re
from collections import Counter
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.chat_analytics_event import ChatAnalyticsEvent
from app.models.chat_project import ChatProject
from app.services.chat_analytics_read_service import get_zero_result_keywords
from app.services.chat_analytics_service import _normalize_keyword, _parse_dt

logger = logging.getLogger(__name__)

REASON_LABELS: dict[str, str] = {
    "no_catalog_connected": "Catalog not connected to this chat project",
    "no_catalog_match": "No matching products in catalog",
    "catalog_match_not_shown": "Products exist in catalog but search showed zero",
    "fix_not_configured": "Failed search logged - add products in Search hints",
    "fix_configured": "Fix configured - should improve on next search",
}

_MAX_AUDIT_KEYWORDS = 200

_AUDIT_TERM_STOP = frozenset({
    "the", "and", "for", "with", "more", "info", "this", "that", "from", "your",
    "can", "get", "how", "what", "when", "where", "please", "about", "have",
    "need", "want", "show", "any", "some", "related", "request", "inquire",
    "specific", "details", "options", "products", "product", "items", "general",
    "use", "application", "seeking", "looking", "price", "photo", "images",
    "mentioned", "size", "color", "shade", "women", "mens", "men",
    "no", "or", "not",
})


def _audit_search_terms(keyword: str, project_id: UUID | None) -> list[str]:
    del project_id
    search_text = keyword
    raw = [
        t
        for t in re.findall(r"[a-z0-9]+", (search_text or "").lower())
        if len(t) >= 2 and t not in _AUDIT_TERM_STOP
    ]
    long_terms = sorted({t for t in raw if len(t) >= 4}, key=lambda t: (-len(t), t))
    short_terms = sorted({t for t in raw if 2 <= len(t) <= 3}, key=lambda t: (-len(t), t))
    picked: list[str] = []
    for token in [*long_terms, *short_terms]:
        if token not in picked:
            picked.append(token)
        if len(picked) >= 4:
            break
    if not picked:
        bare = (keyword or "").strip().lower()
        if len(bare) >= 2:
            picked = [bare]
    return picked


def _term_in_blob(term: str, blob: str) -> bool:
    if not term or not blob:
        return False
    return re.search(rf"\b{re.escape(term)}\b", blob) is not None


def _product_blob(product: Any) -> str:
    return " ".join(
        filter(
            None,
            [
                getattr(product, "name", "") or "",
                getattr(product, "category", "") or "",
                getattr(product, "brand", "") or "",
            ],
        )
    ).lower()


def _product_matches_audit_terms(product: Any, terms: list[str]) -> bool:
    blob = _product_blob(product)
    if not blob or not terms:
        return False
    hits = sum(1 for term in terms if _term_in_blob(term, blob))
    return hits >= min(len(terms), 2)


def _catalog_search_count(
    db: Session,
    catalog_id: UUID,
    keyword: str,
    project_id: UUID | None = None,
) -> tuple[int, list[str]]:
    """Relevance-ranked catalog matches for failed-search audit (not naive OR token search)."""
    from sqlalchemy import or_

    from app.models.product import Product
    from app.services.chat_relevance_service import score_product_relevance

    terms = _audit_search_terms(keyword, project_id)
    if not terms:
        return 0, []

    try:
        clauses = []
        for term in terms:
            pattern = f"%{term}%"
            clauses.extend([
                Product.name.ilike(pattern),
                Product.category.ilike(pattern),
                Product.brand.ilike(pattern),
            ])

        rows = (
            db.query(Product)
            .filter(
                Product.product_project_id == catalog_id,
                Product.is_active.is_(True),
                or_(*clauses),
            )
            .limit(200)
            .all()
        )
        if not rows:
            return 0, []

        scored: list[tuple[float, Product]] = []
        for product in rows:
            if not _product_matches_audit_terms(product, terms):
                continue
            score = score_product_relevance(
                keyword,
                product.name or "",
                category=product.category or "",
                search_intent=keyword,
            )
            if score >= 30.0:
                scored.append((score, product))

        scored.sort(key=lambda pair: (-pair[0], (pair[1].name or "").lower()))
        type_terms = [t for t in terms if 3 <= len(t) <= 5]
        if type_terms:
            typed = [
                pair
                for pair in scored
                if any(_term_in_blob(term, _product_blob(pair[1])) for term in type_terms)
            ]
            if typed:
                scored = typed
        titles = [str(p.name) for _, p in scored[:3] if p.name]
        return len(scored), titles
    except Exception as exc:
        logger.debug("catalog audit search failed kw=%s: %s", keyword, exc)
        return 0, []


def _norm(text: str) -> str:
    return _normalize_keyword(text)


def _sample_queries(
    db: Session,
    project_id: UUID,
    keyword: str,
    *,
    limit: int = 3,
    channel: str | None = None,
) -> list[str]:
    kw = _norm(keyword)
    q = db.query(ChatAnalyticsEvent.customer_body).filter(
        ChatAnalyticsEvent.chat_project_id == project_id,
        ChatAnalyticsEvent.zero_result.is_(True),
        ChatAnalyticsEvent.primary_keyword == kw,
    )
    if channel and channel.lower() not in ("all", ""):
        q = q.filter(ChatAnalyticsEvent.channel == channel.lower())
    rows = q.order_by(ChatAnalyticsEvent.created_at.desc()).limit(limit).all()
    out: list[str] = []
    for (body,) in rows:
        text = (body or "").strip()
        if text and text not in out:
            out.append(text[:200])
    return out


def _classify_reason(
    *,
    catalog_connected: bool,
    catalog_match_count: int,
    fix_row: dict[str, Any] | None,
) -> str:
    if not catalog_connected:
        return "no_catalog_connected"
    if catalog_match_count == 0:
        return "no_catalog_match"
    if fix_row:
        if fix_row.get("show_products"):
            return "fix_configured"
        return "fix_not_configured"
    return "catalog_match_not_shown"


def audit_zero_result_keywords(
    db: Session,
    project_id: UUID,
    *,
    from_dt=None,
    to_dt=None,
    channel: str | None = None,
    limit: int = 30,
    page: int = 1,
    page_size: int = 10,
) -> dict[str, Any]:
    from datetime import datetime, timedelta

    now = datetime.utcnow()
    start = _parse_dt(from_dt, now - timedelta(days=30))
    end = _parse_dt(to_dt, now)
    page = max(1, page)
    page_size = max(1, min(page_size, 50))

    project = db.query(ChatProject).filter(ChatProject.id == project_id).first()
    catalog_id = project.product_project_id if project and project.use_products_enabled else None

    zero_rows = get_zero_result_keywords(
        db, project_id, limit=_MAX_AUDIT_KEYWORDS, from_dt=start, to_dt=end, channel=channel,
    )
    all_keywords = zero_rows.get("zero_result_keywords") or []
    total_items = len(all_keywords)
    start_idx = (page - 1) * page_size
    page_keywords = all_keywords[start_idx : start_idx + page_size]

    fix_by_key: dict[str, dict[str, Any]] = {}

    items: list[dict[str, Any]] = []
    reason_counts: Counter[str] = Counter()
    catalog_cache: dict[str, tuple[int, list[str]]] = {}

    for z in all_keywords:
        kw = str(z.get("keyword") or "").strip()
        if not kw:
            continue
        count = int(z.get("count") or 0)
        fix_row = fix_by_key.get(_norm(kw))
        catalog_count = 0
        if catalog_id and not (fix_row and fix_row.get("show_products")):
            if kw not in catalog_cache:
                catalog_cache[kw] = _catalog_search_count(db, catalog_id, kw, project_id)
            catalog_count, _ = catalog_cache[kw]
        reason = _classify_reason(
            catalog_connected=bool(catalog_id),
            catalog_match_count=catalog_count,
            fix_row=fix_row,
        )
        reason_counts[reason] += count

    for z in page_keywords:
        kw = str(z.get("keyword") or "").strip()
        if not kw:
            continue
        count = int(z.get("count") or 0)
        fix_row = fix_by_key.get(_norm(kw))

        catalog_count = 0
        catalog_samples: list[str] = []
        if catalog_id and not (fix_row and fix_row.get("show_products")):
            if kw not in catalog_cache:
                catalog_cache[kw] = _catalog_search_count(db, catalog_id, kw, project_id)
            catalog_count, catalog_samples = catalog_cache[kw]

        reason = _classify_reason(
            catalog_connected=bool(catalog_id),
            catalog_match_count=catalog_count,
            fix_row=fix_row,
        )

        items.append({
            "keyword": kw,
            "zero_count": count,
            "catalog_match_count": catalog_count,
            "catalog_sample_products": catalog_samples,
            "reason": reason,
            "reason_label": REASON_LABELS.get(reason, reason),
            "fix_configured": bool(fix_row and fix_row.get("show_products")),
            "sample_queries": _sample_queries(db, project_id, kw, channel=channel),
        })

    chart = [
        {"reason": k, "label": REASON_LABELS.get(k, k), "count": v}
        for k, v in reason_counts.most_common()
    ]

    return {
        "project_id": str(project_id),
        "from": start.isoformat(),
        "to": end.isoformat(),
        "channel_filter": channel or "all",
        "catalog_connected": bool(catalog_id),
        "has_data": total_items > 0,
        "items": items,
        "total_items": total_items,
        "page": page,
        "page_size": page_size,
        "summary": dict(reason_counts),
        "chart": chart,
        "total_zero_events": sum(int(z.get("count") or 0) for z in all_keywords),
    }
