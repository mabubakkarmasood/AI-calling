"""Block / unblock WhatsApp customer numbers per chat project."""
from __future__ import annotations

import re
from typing import Optional
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.whatsapp_blocked_number import WhatsappBlockedNumber


def normalize_whatsapp_phone(phone: str) -> str:
    """Normalize WhatsApp sender/recipient to digits-only for consistent lookup."""
    if not phone:
        return ""
    digits = re.sub(r"\D", "", str(phone).strip())
    return digits


def is_blocked(
    db: Session,
    tenant_id: UUID,
    chat_project_id: UUID,
    phone: str,
) -> bool:
    normalized = normalize_whatsapp_phone(phone)
    if not normalized:
        return False
    return (
        db.query(WhatsappBlockedNumber.id)
        .filter(
            WhatsappBlockedNumber.tenant_id == tenant_id,
            WhatsappBlockedNumber.chat_project_id == chat_project_id,
            WhatsappBlockedNumber.phone_e164 == normalized,
        )
        .first()
        is not None
    )


def blocked_phones_for_project(
    db: Session,
    tenant_id: UUID,
    chat_project_id: UUID,
    phones: list[str],
) -> set[str]:
    normalized = {normalize_whatsapp_phone(p) for p in phones if normalize_whatsapp_phone(p)}
    if not normalized:
        return set()
    rows = (
        db.query(WhatsappBlockedNumber.phone_e164)
        .filter(
            WhatsappBlockedNumber.tenant_id == tenant_id,
            WhatsappBlockedNumber.chat_project_id == chat_project_id,
            WhatsappBlockedNumber.phone_e164.in_(normalized),
        )
        .all()
    )
    return {row[0] for row in rows}


def list_blocked(
    db: Session,
    tenant_id: UUID,
    chat_project_id: UUID,
) -> list[WhatsappBlockedNumber]:
    return (
        db.query(WhatsappBlockedNumber)
        .filter(
            WhatsappBlockedNumber.tenant_id == tenant_id,
            WhatsappBlockedNumber.chat_project_id == chat_project_id,
        )
        .order_by(WhatsappBlockedNumber.created_at.desc())
        .all()
    )


def block_number(
    db: Session,
    tenant_id: UUID,
    chat_project_id: UUID,
    phone: str,
    *,
    blocked_by: Optional[UUID] = None,
    reason: Optional[str] = None,
) -> WhatsappBlockedNumber:
    normalized = normalize_whatsapp_phone(phone)
    if not normalized:
        raise ValueError("Invalid phone number")

    existing = (
        db.query(WhatsappBlockedNumber)
        .filter(
            WhatsappBlockedNumber.tenant_id == tenant_id,
            WhatsappBlockedNumber.chat_project_id == chat_project_id,
            WhatsappBlockedNumber.phone_e164 == normalized,
        )
        .first()
    )
    if existing:
        return existing

    row = WhatsappBlockedNumber(
        tenant_id=tenant_id,
        chat_project_id=chat_project_id,
        phone_e164=normalized,
        blocked_by=blocked_by,
        reason=(reason or "").strip() or None,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def unblock_number(
    db: Session,
    tenant_id: UUID,
    chat_project_id: UUID,
    phone: str,
) -> bool:
    normalized = normalize_whatsapp_phone(phone)
    if not normalized:
        return False
    deleted = (
        db.query(WhatsappBlockedNumber)
        .filter(
            WhatsappBlockedNumber.tenant_id == tenant_id,
            WhatsappBlockedNumber.chat_project_id == chat_project_id,
            WhatsappBlockedNumber.phone_e164 == normalized,
        )
        .delete(synchronize_session=False)
    )
    if deleted:
        db.commit()
        return True
    return False
