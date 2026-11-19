"""Generate and store FAQ pairs from KB documents and products."""
from __future__ import annotations

import json
import logging
import re
from typing import Optional
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.faq_entry import FaqEntry
from app.models.product import Product

logger = logging.getLogger(__name__)

def _default_document_faq_count() -> int:
    from app.config import get_settings

    return int(get_settings().CHAT_KB_DOCUMENT_FAQ_COUNT or 50)
PRODUCT_FAQ_TEMPLATES = [
    ("Do you have {name}?", "{name} is available{price_part}.{desc_part}"),
    ("What is the price of {name}?", "The price of {name} is {price_str}."),
    ("Tell me about {name}", "{name}{price_part}.{desc_part}"),
    ("Products in {category}", "We have {name} in the {category} category{price_part}."),
]


def _embed_questions(questions: list[str]) -> list[list[float]]:
    from app.utils.openai_client import openai_client

    if not questions:
        return []
    client = openai_client()
    resp = client.embeddings.create(
        model="text-embedding-3-small",
        input=questions,
        dimensions=1024,
    )
    return [item.embedding for item in resp.data]


def _generate_faqs_from_segment(
    text: str,
    company: str,
    max_pairs: int,
    *,
    model: str,
) -> list[tuple[str, str]]:
    from app.utils.openai_client import openai_client

    client = openai_client(timeout=90.0)
    prompt = (
        f"You are building a FAQ cache for {company}. From the documentation below, "
        f"generate up to {max_pairs} question-answer pairs customers commonly ask. "
        "Return ONLY a JSON array of objects with keys question and answer. "
        "Questions should vary in wording but cover the same topics. "
        "When listing services or categories, include EVERY item from the text; do not omit any. "
        "Answers must be factual and based only on the text - never invent details. "
        "Format each answer for chat: short opener, bullet lines with '- ' for lists.\n\n"
        f"Documentation:\n{text}"
    )
    resp = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        max_tokens=4000,
        temperature=0.3,
    )
    raw = (resp.choices[0].message.content or "").strip()
    match = re.search(r"\[[\s\S]*\]", raw)
    if not match:
        return []
    try:
        data = json.loads(match.group())
    except json.JSONDecodeError:
        return []
    pairs: list[tuple[str, str]] = []
    for row in data:
        if not isinstance(row, dict):
            continue
        q = str(row.get("question") or "").strip()
        a = str(row.get("answer") or "").strip()
        if q and a:
            pairs.append((q, a))
    return pairs[:max_pairs]


def _generate_faqs_from_text(
    text: str,
    company: str,
    max_pairs: int | None = None,
) -> list[tuple[str, str]]:
    """Use LLM at ingest to build FAQ pairs from document text (multi-segment for long docs)."""
    from app.config import get_settings

    settings = get_settings()
    if max_pairs is None:
        max_pairs = _default_document_faq_count()
    model = (settings.CHAT_KB_INGEST_MODEL or "").strip() or "gpt-4o-mini"
    segment_chars = int(settings.CHAT_KB_INGEST_SEGMENT_CHARS or 12000)

    segments: list[str] = []
    t = text or ""
    if len(t) <= segment_chars:
        segments = [t]
    else:
        start = 0
        while start < len(t):
            segments.append(t[start : start + segment_chars])
            start += segment_chars

    per_seg = max(5, max_pairs // max(1, len(segments)))
    seen: set[str] = set()
    out: list[tuple[str, str]] = []
    for seg in segments:
        for q, a in _generate_faqs_from_segment(seg, company, per_seg, model=model):
            key = q.lower()
            if key in seen:
                continue
            seen.add(key)
            out.append((q, a))
            if len(out) >= max_pairs:
                return out
    return out


def clear_document_faqs(db: Session, document_id: UUID) -> None:
    db.query(FaqEntry).filter(FaqEntry.document_id == document_id).delete(synchronize_session=False)
    db.commit()


def save_faq_pairs(
    db: Session,
    tenant_id: UUID,
    pairs: list[tuple[str, str]],
    *,
    chat_project_id: UUID | None = None,
    product_project_id: UUID | None = None,
    document_id: UUID | None = None,
    product_id: UUID | None = None,
    source_type: str = "kb_document",
) -> int:
    if not pairs:
        return 0
    questions = [p[0] for p in pairs]
    try:
        embeddings = _embed_questions(questions)
    except Exception as e:
        logger.warning("FAQ embedding batch failed: %s", e)
        embeddings = [None] * len(pairs)

    for i, (question, answer) in enumerate(pairs):
        db.add(
            FaqEntry(
                tenant_id=tenant_id,
                chat_project_id=chat_project_id,
                product_project_id=product_project_id,
                document_id=document_id,
                product_id=product_id,
                question=question,
                answer=answer,
                question_embedding=embeddings[i] if i < len(embeddings) else None,
                source_type=source_type,
            )
        )
    db.commit()
    return len(pairs)


def generate_document_faqs(
    db: Session,
    tenant_id: UUID,
    document_id: UUID,
    chat_project_id: UUID,
    text: str,
    company_name: str,
    max_pairs: int | None = None,
) -> int:
    if max_pairs is None:
        max_pairs = _default_document_faq_count()
    clear_document_faqs(db, document_id)
    pairs = _generate_faqs_from_text(text, company_name, max_pairs=max_pairs)
    return save_faq_pairs(
        db,
        tenant_id,
        pairs,
        chat_project_id=chat_project_id,
        document_id=document_id,
        source_type="kb_document",
    )


def generate_product_faqs(db: Session, tenant_id: UUID, product: Product) -> int:
    if not product.product_project_id:
        return 0
    db.query(FaqEntry).filter(FaqEntry.product_id == product.id).delete(synchronize_session=False)
    db.commit()

    price_str = f"{float(product.price)} {(product.currency or 'USD').upper()}" if product.price else "price on request"
    price_part = f" - {price_str}" if product.price else ""
    desc = (product.description or "").strip()
    desc_part = f" {desc[:300]}" if desc else ""
    category = (product.category or "General").strip()

    pairs: list[tuple[str, str]] = []
    for q_tpl, a_tpl in PRODUCT_FAQ_TEMPLATES:
        q = q_tpl.format(name=product.name, category=category)
        a = a_tpl.format(
            name=product.name,
            category=category,
            price_str=price_str,
            price_part=price_part,
            desc_part=desc_part,
        )
        pairs.append((q, a))

    return save_faq_pairs(
        db,
        tenant_id,
        pairs,
        product_project_id=product.product_project_id,
        product_id=product.id,
        source_type="product",
    )
