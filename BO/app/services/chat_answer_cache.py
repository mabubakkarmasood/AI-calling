"""Redis + FAQ semantic cache for chat replies (cache-first, zero LLM tokens on hit)."""
from __future__ import annotations

import hashlib
import logging
import math
import re
from typing import Optional

from sqlalchemy.orm import Session

from app.utils.cache import cache_get, cache_set

logger = logging.getLogger(__name__)

_ANSWER_CACHE_TTL = 86400 * 7  # 7 days


def _faq_similarity_threshold() -> float:
    from app.config import get_settings

    return float(get_settings().CHAT_FAQ_SEMANTIC_THRESHOLD or 0.82)


def _normalize_question(text: str) -> str:
    t = (text or "").lower().strip()
    t = re.sub(r"[^\w\s]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def _cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


def _embed_question(text: str) -> list[float]:
    from app.utils.openai_client import openai_client

    client = openai_client()
    resp = client.embeddings.create(
        model="text-embedding-3-small",
        input=[text],
        dimensions=1024,
    )
    return resp.data[0].embedding


def _exact_cache_key(tenant_id: str, project_id: str, message: str) -> str:
    norm = _normalize_question(message)
    digest = hashlib.sha256(norm.encode()).hexdigest()[:16]
    return f"chat:answer:exact:{tenant_id}:{project_id}:{digest}"


def lookup_cached_answer(
    db: Session,
    tenant_id: str,
    chat_project_id: str,
    message: str,
    product_project_id: str | None = None,
) -> Optional[str]:
    """Return cached answer if exact or semantic FAQ match found."""
    norm = _normalize_question(message)
    if not norm:
        return None

    exact_key = _exact_cache_key(tenant_id, chat_project_id, message)
    hit = cache_get(exact_key)
    if isinstance(hit, dict) and hit.get("answer"):
        return str(hit["answer"])

    try:
        query_emb = _embed_question(message)
    except Exception as e:
        logger.warning("chat cache: embedding failed: %s", e)
        return None

    from app.models.faq_entry import FaqEntry
    from sqlalchemy import or_
    from uuid import UUID

    q = db.query(FaqEntry).filter(FaqEntry.tenant_id == tenant_id)
    scope_filters = [FaqEntry.chat_project_id == UUID(chat_project_id)]
    if product_project_id:
        scope_filters.append(FaqEntry.product_project_id == UUID(product_project_id))
    q = q.filter(or_(*scope_filters))
    entries = q.limit(500).all()

    best_score = 0.0
    best_answer: str | None = None
    for entry in entries:
        emb = entry.question_embedding
        if not emb:
            continue
        score = _cosine(query_emb, emb)
        if score > best_score:
            best_score = score
            best_answer = entry.answer

    if best_answer and best_score >= _faq_similarity_threshold():
        cache_set(exact_key, {"answer": best_answer, "score": best_score}, ttl=_ANSWER_CACHE_TTL)
        return best_answer

    return None


def store_answer_cache(tenant_id: str, chat_project_id: str, message: str, answer: str) -> None:
    """Persist LLM answer for future exact lookups."""
    key = _exact_cache_key(tenant_id, chat_project_id, message)
    cache_set(key, {"answer": answer}, ttl=_ANSWER_CACHE_TTL)
