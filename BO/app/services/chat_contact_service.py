"""Persist and list WhatsApp contacts for chat projects."""
from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.chat_project import ChatProject
from app.models.chat_project_contact import ChatProjectContact
from app.services.whatsapp_block_service import normalize_whatsapp_phone


def find_project_for_whatsapp_line(db: Session, phone_number_id: str) -> ChatProject | None:
    pid = (phone_number_id or "").strip()
    if not pid:
        return None
    return (
        db.query(ChatProject)
        .filter(ChatProject.whatsapp_phone_number_id == pid)
        .order_by(ChatProject.whatsapp_enabled.desc())
        .first()
    )


def upsert_whatsapp_contact(
    db: Session,
    tenant_id: UUID,
    chat_project_id: UUID,
    phone: str,
    *,
    preview: str | None = None,
    increment_messages: bool = True,
) -> ChatProjectContact:
    normalized = normalize_whatsapp_phone(phone)
    now = datetime.utcnow()
    row = (
        db.query(ChatProjectContact)
        .filter(
            ChatProjectContact.chat_project_id == chat_project_id,
            ChatProjectContact.phone_e164 == normalized,
        )
        .first()
    )
    if row:
        row.last_seen_at = now
        if preview:
            row.last_message_preview = preview[:500]
        if increment_messages:
            row.message_count = (row.message_count or 0) + 1
        db.add(row)
        return row

    row = ChatProjectContact(
        tenant_id=tenant_id,
        chat_project_id=chat_project_id,
        phone_e164=normalized,
        label=f"WhatsApp {normalized}",
        first_seen_at=now,
        last_seen_at=now,
        message_count=1 if increment_messages else 0,
        last_message_preview=preview[:500] if preview else None,
    )
    db.add(row)
    return row


def list_whatsapp_contacts(
    db: Session,
    tenant_id: UUID,
    chat_project_id: UUID,
    *,
    from_date: datetime | None = None,
    to_date: datetime | None = None,
    limit: int = 100,
    offset: int = 0,
) -> dict[str, Any]:
    q = db.query(ChatProjectContact).filter(
        ChatProjectContact.tenant_id == tenant_id,
        ChatProjectContact.chat_project_id == chat_project_id,
    )
    if from_date:
        q = q.filter(ChatProjectContact.last_seen_at >= from_date)
    if to_date:
        q = q.filter(ChatProjectContact.last_seen_at <= to_date)
    total = q.count()
    rows = (
        q.order_by(ChatProjectContact.last_seen_at.desc())
        .offset(max(0, offset))
        .limit(min(max(1, limit), 500))
        .all()
    )
    return {
        "contacts": [
            {
                "id": str(r.id),
                "phone_e164": r.phone_e164,
                "label": r.label,
                "first_seen_at": r.first_seen_at.isoformat() if r.first_seen_at else None,
                "last_seen_at": r.last_seen_at.isoformat() if r.last_seen_at else None,
                "message_count": r.message_count or 0,
                "last_message_preview": r.last_message_preview,
            }
            for r in rows
        ],
        "total": total,
    }


def list_website_visitors(
    db: Session,
    tenant_id: UUID,
    chat_project_id: UUID,
    *,
    from_date: datetime | None = None,
    to_date: datetime | None = None,
    limit: int = 100,
    offset: int = 0,
) -> dict[str, Any]:
    from app.models.chat_conversation import ChatConversation

    q = db.query(ChatConversation).filter(
        ChatConversation.tenant_id == tenant_id,
        ChatConversation.chat_project_id == chat_project_id,
        ChatConversation.channel != "whatsapp",
    )
    if from_date:
        q = q.filter(ChatConversation.last_message_at >= from_date)
    if to_date:
        q = q.filter(ChatConversation.last_message_at <= to_date)

    convs = (
        q.order_by(
            ChatConversation.last_message_at.desc().nullslast(),
            ChatConversation.created_at.desc(),
        )
        .limit(2000)
        .all()
    )

    seen: set[str] = set()
    visitors: list[dict[str, Any]] = []
    for conv in convs:
        session = (conv.session_id or "").strip()
        key = session or str(conv.id)
        if key in seen:
            continue
        seen.add(key)
        label = (conv.customer_label or "").strip() or "Website visitor"
        if session and label.lower() == "website visitor":
            label = f"Visitor {session[:8]}"
        last_seen = conv.last_message_at or conv.created_at
        visitors.append(
            {
                "id": str(conv.id),
                "session_id": session or None,
                "conversation_id": str(conv.id),
                "label": label,
                "last_seen_at": last_seen.isoformat() if last_seen else None,
                "last_message_preview": conv.last_message_preview,
            }
        )

    total = len(visitors)
    start = max(0, offset)
    end = start + min(max(1, limit), 500)
    return {"visitors": visitors[start:end], "total": total}
