"""Persist chat threads, detect handoff, staff replies."""
from __future__ import annotations

import csv
import io
import logging
import re
import uuid
from datetime import datetime
from typing import Any, Optional
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.chat_conversation import ChatConversation, ChatHandoffRequest, ChatMessage

logger = logging.getLogger(__name__)

_HANDOFF_PATTERNS = [
    re.compile(r"\blive\s+(agent|human|person|support|representative)\b", re.I),
    re.compile(r"\b(real\s+person|actual\s+person)\b", re.I),
    re.compile(
        r"\b(talk|speak|chat)\s+to\s+(a\s+)?(live\s+)?(human|person|agent|representative|someone)\b",
        re.I,
    ),
    re.compile(
        r"\bconnect\s+me\s+to\s+(a\s+)?(live\s+)?(human|agent|person|representative)\b",
        re.I,
    ),
    re.compile(
        r"\bi\s+(want|need)\s+(to\s+(talk|speak)\s+to\s+)?(a\s+)?(live\s+)?(human|agent|person|representative)\b",
        re.I,
    ),
    re.compile(r"\bhuman\s+(agent|support|representative)\b", re.I),
    re.compile(r"\blet\s+me\s+(talk|speak)\s+to\s+(a\s+)?(human|person|agent)\b", re.I),
]

_HANDOFF_REPLY = (
    "I've notified our team that you'd like to speak with a person. "
    "Someone will join this chat shortly - please stay on this page."
)


def wants_handoff(message: str) -> bool:
    text = (message or "").strip()
    if not text:
        return False
    return any(p.search(text) for p in _HANDOFF_PATTERNS)


def _preview(text: str, limit: int = 120) -> str:
    t = (text or "").strip().replace("\n", " ")
    return t[:limit] + ("..." if len(t) > limit else "")


def get_or_create_conversation(
    db: Session,
    *,
    tenant_id: UUID,
    chat_project_id: UUID,
    channel: str,
    customer_phone: str | None = None,
    session_id: str | None = None,
    customer_label: str | None = None,
) -> ChatConversation:
    q = db.query(ChatConversation).filter(
        ChatConversation.tenant_id == tenant_id,
        ChatConversation.chat_project_id == chat_project_id,
        ChatConversation.channel == channel,
    )
    if channel == "whatsapp" and customer_phone:
        conv = q.filter(ChatConversation.customer_phone == customer_phone).order_by(ChatConversation.updated_at.desc()).first()
    elif session_id:
        conv = q.filter(ChatConversation.session_id == session_id).order_by(ChatConversation.updated_at.desc()).first()
    else:
        conv = None

    if conv and conv.status != "closed":
        return conv

    conv = ChatConversation(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        chat_project_id=chat_project_id,
        channel=channel,
        customer_phone=customer_phone,
        session_id=session_id or str(uuid.uuid4()),
        customer_label=customer_label or (customer_phone or "Website visitor"),
        status="active",
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return conv


def add_message(
    db: Session,
    conversation: ChatConversation,
    *,
    sender_type: str,
    body: str,
    sender_user_id: UUID | None = None,
    products: list[dict[str, Any]] | None = None,
    media_metadata: dict[str, Any] | None = None,
    increment_staff_unread: bool = False,
) -> ChatMessage:
    msg = ChatMessage(
        id=uuid.uuid4(),
        conversation_id=conversation.id,
        tenant_id=conversation.tenant_id,
        chat_project_id=conversation.chat_project_id,
        sender_type=sender_type,
        sender_user_id=sender_user_id,
        body=body,
        products=products or None,
        media_metadata=media_metadata or None,
    )
    db.add(msg)
    conversation.last_message_at = datetime.utcnow()
    conversation.last_message_preview = _preview(body)
    conversation.updated_at = datetime.utcnow()
    if increment_staff_unread and sender_type == "customer":
        conversation.staff_unread_count = (conversation.staff_unread_count or 0) + 1
    db.commit()
    db.refresh(msg)
    return msg


def update_message_media_metadata(
    db: Session,
    message_id: UUID,
    patch: dict[str, Any],
) -> None:
    """Merge keys into chat_messages.media_metadata (vision/search audit trail)."""
    row = db.query(ChatMessage).filter(ChatMessage.id == message_id).first()
    if not row:
        return
    current = dict(row.media_metadata or {})
    current.update({k: v for k, v in patch.items() if v is not None})
    row.media_metadata = current or None
    db.add(row)
    db.commit()


def request_handoff(db: Session, conversation: ChatConversation, trigger_message: str) -> ChatHandoffRequest:
    if conversation.status in ("handoff_pending", "human_active"):
        pending = (
            db.query(ChatHandoffRequest)
            .filter(
                ChatHandoffRequest.conversation_id == conversation.id,
                ChatHandoffRequest.status == "pending",
            )
            .first()
        )
        if pending:
            return pending

    conversation.status = "handoff_pending"
    conversation.handoff_requested_at = datetime.utcnow()
    conversation.staff_unread_count = (conversation.staff_unread_count or 0) + 1
    req = ChatHandoffRequest(
        id=uuid.uuid4(),
        conversation_id=conversation.id,
        tenant_id=conversation.tenant_id,
        chat_project_id=conversation.chat_project_id,
        status="pending",
        trigger_message=trigger_message,
    )
    db.add(req)
    db.commit()
    db.refresh(req)
    return req


def mark_conversation_read(db: Session, conversation: ChatConversation) -> None:
    conversation.staff_unread_count = 0
    db.commit()


def mark_all_conversations_read(db: Session, tenant_id: UUID, project_id: UUID) -> int:
    """Clear staff unread counts for every conversation in a chat project."""
    updated = (
        db.query(ChatConversation)
        .filter(
            ChatConversation.tenant_id == tenant_id,
            ChatConversation.chat_project_id == project_id,
            ChatConversation.staff_unread_count > 0,
        )
        .update({ChatConversation.staff_unread_count: 0}, synchronize_session=False)
    )
    db.commit()
    return int(updated or 0)


def conversation_list_query(
    db: Session,
    tenant_id: UUID,
    project_id: UUID,
    *,
    status: str | None = None,
    handoff_only: bool = False,
    from_date: datetime | None = None,
    to_date: datetime | None = None,
    customer_phone: str | None = None,
    phone_search: str | None = None,
    session_id: str | None = None,
    conversation_id: UUID | None = None,
):
    """Base query for chat record lists (shared filters)."""
    q = db.query(ChatConversation).filter(
        ChatConversation.tenant_id == tenant_id,
        ChatConversation.chat_project_id == project_id,
    )
    if status:
        q = q.filter(ChatConversation.status == status)
    if handoff_only:
        q = q.filter(ChatConversation.status.in_(("handoff_pending", "human_active")))
    if from_date:
        q = q.filter(ChatConversation.last_message_at >= from_date)
    if to_date:
        q = q.filter(ChatConversation.last_message_at <= to_date)
    if customer_phone:
        from app.services.whatsapp_block_service import normalize_whatsapp_phone

        q = q.filter(ChatConversation.customer_phone == normalize_whatsapp_phone(customer_phone))
    if phone_search:
        # Stored numbers are digits-only, so strip whatever formatting the
        # operator typed ("+92 337 534..." and "923375" both have to work).
        digits = re.sub(r"\D", "", phone_search)
        if digits:
            q = q.filter(ChatConversation.customer_phone.like(f"%{digits}%"))
    if session_id:
        q = q.filter(ChatConversation.session_id == session_id.strip())
    if conversation_id:
        q = q.filter(ChatConversation.id == conversation_id)
    return q


def conversation_channel_totals(
    db: Session,
    tenant_id: UUID,
    project_id: UUID,
    *,
    status: str | None = None,
    handoff_only: bool = False,
    from_date: datetime | None = None,
    to_date: datetime | None = None,
    customer_phone: str | None = None,
    phone_search: str | None = None,
    session_id: str | None = None,
    conversation_id: UUID | None = None,
) -> dict[str, int]:
    """Distinct WhatsApp numbers and website conversation counts for the current filters."""
    from sqlalchemy import func

    base = conversation_list_query(
        db,
        tenant_id,
        project_id,
        status=status,
        handoff_only=handoff_only,
        from_date=from_date,
        to_date=to_date,
        customer_phone=customer_phone,
        phone_search=phone_search,
        session_id=session_id,
        conversation_id=conversation_id,
    )
    whatsapp_numbers_total = (
        base.filter(
            ChatConversation.channel == "whatsapp",
            ChatConversation.customer_phone.isnot(None),
            ChatConversation.customer_phone != "",
        )
        .with_entities(func.count(func.distinct(ChatConversation.customer_phone)))
        .scalar()
        or 0
    )
    website_visitors_total = base.filter(ChatConversation.channel != "whatsapp").count()
    return {
        "whatsapp_numbers_total": int(whatsapp_numbers_total),
        "website_visitors_total": int(website_visitors_total),
    }


def resolve_handoff(db: Session, conversation: ChatConversation, user_id: UUID | None = None) -> None:
    conversation.status = "human_active"
    for req in conversation.handoff_requests:
        if req.status == "pending":
            req.status = "assigned"
            req.assigned_user_id = user_id
    db.commit()


def close_handoff(db: Session, conversation: ChatConversation) -> None:
    conversation.status = "active"
    now = datetime.utcnow()
    for req in conversation.handoff_requests:
        if req.status in ("pending", "assigned"):
            req.status = "resolved"
            req.resolved_at = now
    db.commit()


def project_unread_counts(db: Session, tenant_id: UUID, project_ids: list[UUID]) -> dict[UUID, int]:
    if not project_ids:
        return {}
    from sqlalchemy import func

    rows = (
        db.query(
            ChatConversation.chat_project_id,
            func.coalesce(func.sum(ChatConversation.staff_unread_count), 0),
        )
        .filter(
            ChatConversation.tenant_id == tenant_id,
            ChatConversation.chat_project_id.in_(project_ids),
        )
        .group_by(ChatConversation.chat_project_id)
        .all()
    )
    return {row[0]: int(row[1]) for row in rows}


def project_handoff_counts(db: Session, tenant_id: UUID, project_ids: list[UUID]) -> dict[UUID, int]:
    if not project_ids:
        return {}
    from sqlalchemy import func

    rows = (
        db.query(ChatHandoffRequest.chat_project_id, func.count(ChatHandoffRequest.id))
        .filter(
            ChatHandoffRequest.tenant_id == tenant_id,
            ChatHandoffRequest.chat_project_id.in_(project_ids),
            ChatHandoffRequest.status == "pending",
        )
        .group_by(ChatHandoffRequest.chat_project_id)
        .all()
    )
    return {row[0]: int(row[1]) for row in rows}


def export_whatsapp_chats_csv(
    db: Session,
    tenant_id: UUID,
    project_id: UUID,
    *,
    handoff_only: bool = False,
    from_date: datetime | None = None,
    to_date: datetime | None = None,
) -> str:
    """Export distinct WhatsApp phone numbers as CSV (no message bodies)."""
    q = conversation_list_query(
        db,
        tenant_id,
        project_id,
        handoff_only=handoff_only,
        from_date=from_date,
        to_date=to_date,
    ).filter(ChatConversation.channel == "whatsapp", ChatConversation.customer_phone.isnot(None))

    convs = q.order_by(ChatConversation.customer_phone.asc()).all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["phone"])

    seen: set[str] = set()
    for conv in convs:
        phone = (conv.customer_phone or "").strip()
        if not phone or phone in seen:
            continue
        seen.add(phone)
        writer.writerow([phone])

    return buf.getvalue()
