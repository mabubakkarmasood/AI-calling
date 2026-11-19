"""Build per-chat-project KB digest + canonical FAQs from uploaded documents (LLM at ingest)."""
from __future__ import annotations

import json
import logging
import os
import re
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.chat_project import ChatProject
from app.models.document import Document
from app.models.faq_entry import FaqEntry
from app.services.document_service import DocumentService, UPLOAD_DIR
from app.services.faq_service import save_faq_pairs

logger = logging.getLogger(__name__)

SOURCE_PROJECT_PROFILE = "project_kb_profile"


def _ingest_model() -> str:
    settings = get_settings()
    return (settings.CHAT_KB_INGEST_MODEL or "").strip() or "gpt-4o-mini"


def collect_chat_project_kb_text(db: Session, chat_project_id: UUID) -> str:
    """Concatenate text from all ready chat_support documents for this project."""
    docs = (
        db.query(Document)
        .filter(
            Document.chat_project_id == chat_project_id,
            Document.knowledge_base_type == "chat_support",
            Document.status == "ready",
        )
        .order_by(Document.created_at.asc())
        .all()
    )
    if not docs:
        return ""

    settings = get_settings()
    max_chars = int(settings.CHAT_KB_PROFILE_MAX_INPUT_CHARS or 48000)
    svc = DocumentService()
    parts: list[str] = []
    used = 0
    for doc in docs:
        filepath = os.path.join(UPLOAD_DIR, doc.filename)
        if not os.path.isfile(filepath):
            continue
        try:
            text = svc._extract_text(filepath, doc.file_type)
        except Exception:
            logger.warning("KB profile: could not read document %s", doc.id, exc_info=True)
            continue
        text = (text or "").strip()
        if not text:
            continue
        header = f"--- Document: {doc.original_filename or doc.id} ---\n"
        block = header + text
        if used + len(block) > max_chars:
            remaining = max_chars - used - len(header) - 20
            if remaining <= 200:
                break
            block = header + text[:remaining] + "\n[truncated]"
        parts.append(block)
        used += len(block)
        if used >= max_chars:
            break
    return "\n\n".join(parts)


def _split_segments(text: str, segment_chars: int) -> list[str]:
    if len(text) <= segment_chars:
        return [text]
    segments: list[str] = []
    start = 0
    while start < len(text):
        segments.append(text[start : start + segment_chars])
        start += segment_chars
    return segments


def _parse_profile_json(raw: str) -> dict[str, Any] | None:
    raw = (raw or "").strip()
    match = re.search(r"\{[\s\S]*\}", raw)
    if not match:
        return None
    try:
        data = json.loads(match.group())
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def _build_markdown_from_profile(data: dict[str, Any], company_name: str) -> str:
    lines = [f"# Knowledge profile - {company_name}", ""]
    summary = (data.get("company_summary") or data.get("summary") or "").strip()
    if summary:
        lines.extend(["## Company overview", summary, ""])

    services = data.get("primary_services") or data.get("services") or []
    if isinstance(services, list) and services:
        lines.append("## Services we offer")
        for item in services:
            if isinstance(item, str) and item.strip():
                lines.append(f"- {item.strip()}")
            elif isinstance(item, dict):
                name = (item.get("name") or item.get("title") or "").strip()
                desc = (item.get("description") or item.get("summary") or "").strip()
                if name and desc:
                    lines.append(f"- **{name}**: {desc}")
                elif name:
                    lines.append(f"- {name}")
        lines.append("")

    topics = data.get("key_topics") or []
    if isinstance(topics, list) and topics:
        lines.append("## Key topics")
        for t in topics:
            if str(t).strip():
                lines.append(f"- {str(t).strip()}")
        lines.append("")

    return "\n".join(lines).strip()


def _llm_build_profile(
    documentation: str,
    company_name: str,
    *,
    max_faqs: int,
) -> dict[str, Any] | None:
    from app.utils.openai_client import openai_client

    if not documentation.strip():
        return None

    client = openai_client(timeout=120.0)
    prompt = (
        f"You are building a canonical knowledge profile for customer chat at {company_name}. "
        "Read the documentation and return ONLY one JSON object with keys:\n"
        '- "company_summary": string (2-4 sentences, factual)\n'
        '- "primary_services": array of objects {{"name": string, "description": string}} '
        "listing EVERY distinct service or service category mentioned; preserve order when a "
        "numbered or nav list exists; do not omit categories (e.g. AI must appear if documented)\n"
        '- "key_topics": array of short strings (policies, contact, industries, etc.)\n'
        f'- "faqs": array of up to {max_faqs} objects {{"question": string, "answer": string}} '
        "covering what customers ask (services, pricing process, contact, capabilities). "
        "Answers must be complete lists when the question asks for all services. "
        "Use only facts from the documentation; never invent.\n\n"
        f"Documentation:\n{documentation}"
    )
    resp = client.chat.completions.create(
        model=_ingest_model(),
        messages=[{"role": "user", "content": prompt}],
        max_tokens=8000,
        temperature=0.2,
    )
    return _parse_profile_json((resp.choices[0].message.content or "").strip())


def _merge_segment_profiles(partials: list[dict[str, Any]]) -> dict[str, Any]:
    if not partials:
        return {}
    if len(partials) == 1:
        return partials[0]

    services: list[dict[str, str]] = []
    seen_names: set[str] = set()
    faqs: list[dict[str, str]] = []
    seen_q: set[str] = set()
    topics: list[str] = []
    summaries: list[str] = []

    for p in partials:
        s = (p.get("company_summary") or p.get("summary") or "").strip()
        if s:
            summaries.append(s)
        for item in p.get("primary_services") or p.get("services") or []:
            if isinstance(item, dict):
                name = (item.get("name") or "").strip()
                if name and name.lower() not in seen_names:
                    seen_names.add(name.lower())
                    services.append(
                        {
                            "name": name,
                            "description": (item.get("description") or "").strip(),
                        }
                    )
        for t in p.get("key_topics") or []:
            ts = str(t).strip()
            if ts and ts.lower() not in {x.lower() for x in topics}:
                topics.append(ts)
        for row in p.get("faqs") or []:
            if not isinstance(row, dict):
                continue
            q = str(row.get("question") or "").strip()
            a = str(row.get("answer") or "").strip()
            if q and a and q.lower() not in seen_q:
                seen_q.add(q.lower())
                faqs.append({"question": q, "answer": a})

    return {
        "company_summary": " ".join(summaries[:2]),
        "primary_services": services,
        "key_topics": topics,
        "faqs": faqs,
    }


def clear_project_profile_faqs(db: Session, chat_project_id: UUID) -> None:
    db.query(FaqEntry).filter(
        FaqEntry.chat_project_id == chat_project_id,
        FaqEntry.source_type == SOURCE_PROJECT_PROFILE,
    ).delete(synchronize_session=False)
    db.commit()


def rebuild_chat_project_kb_profile(db: Session, chat_project_id: UUID) -> bool:
    """
    Rebuild LLM digest + project-level FAQ cache for one chat project.
    Called after document ingest/delete for chat_support KB.
    """
    project = db.query(ChatProject).filter(ChatProject.id == chat_project_id).first()
    if not project:
        return False

    settings = get_settings()
    company = (project.company_name or "the company").strip()
    text = collect_chat_project_kb_text(db, chat_project_id)

    if not text.strip():
        project.kb_profile_markdown = None
        project.kb_profile_json = None
        project.kb_profile_updated_at = datetime.utcnow()
        clear_project_profile_faqs(db, chat_project_id)
        db.commit()
        logger.info("KB profile cleared (no ready documents) project=%s", chat_project_id)
        return True

    segment_chars = int(settings.CHAT_KB_INGEST_SEGMENT_CHARS or 12000)
    segments = _split_segments(text, segment_chars)
    max_faqs = int(settings.CHAT_KB_PROJECT_FAQ_COUNT or 40)
    faqs_per_segment = max(8, max_faqs // max(1, len(segments)))

    partials: list[dict[str, Any]] = []
    for seg in segments:
        profile = _llm_build_profile(seg, company, max_faqs=faqs_per_segment)
        if profile:
            partials.append(profile)

    merged = _merge_segment_profiles(partials)
    if not merged:
        logger.warning("KB profile LLM returned no data project=%s", chat_project_id)
        return False

    markdown = _build_markdown_from_profile(merged, company)
    project.kb_profile_markdown = markdown or None
    project.kb_profile_json = merged
    project.kb_profile_updated_at = datetime.utcnow()
    db.commit()

    clear_project_profile_faqs(db, chat_project_id)
    pairs: list[tuple[str, str]] = []
    for row in merged.get("faqs") or []:
        if isinstance(row, dict):
            q = str(row.get("question") or "").strip()
            a = str(row.get("answer") or "").strip()
            if q and a:
                pairs.append((q, a))

    services = merged.get("primary_services") or []
    if isinstance(services, list) and services:
        names = []
        for item in services:
            if isinstance(item, dict) and (item.get("name") or "").strip():
                names.append(str(item["name"]).strip())
            elif isinstance(item, str) and item.strip():
                names.append(item.strip())
        if names:
            list_answer = "We offer:\n" + "\n".join(f"- {n}" for n in names)
            service_questions = [
                "What services do you offer?",
                "What services you provide",
                "List all your services",
                "What are your service categories?",
            ]
            for sq in service_questions:
                pairs.append((sq, list_answer))

    save_faq_pairs(
        db,
        project.tenant_id,
        pairs[: max_faqs + 10],
        chat_project_id=chat_project_id,
        source_type=SOURCE_PROJECT_PROFILE,
    )
    logger.info(
        "KB profile rebuilt project=%s services=%s faqs=%s",
        chat_project_id,
        len(services) if isinstance(services, list) else 0,
        len(pairs),
    )
    return True


def queue_rebuild_chat_project_kb_profile(chat_project_id: str, tenant_id: str) -> None:
    try:
        from app.workers.faq_worker import rebuild_chat_project_kb_profile_task

        rebuild_chat_project_kb_profile_task.delay(chat_project_id, tenant_id)
    except Exception as e:
        logger.warning("Could not queue KB profile rebuild: %s", e)
        try:
            from app.database import SessionLocal

            db = SessionLocal()
            try:
                rebuild_chat_project_kb_profile(db, UUID(chat_project_id))
            finally:
                db.close()
        except Exception:
            logger.error("Inline KB profile rebuild failed project=%s", chat_project_id, exc_info=True)
