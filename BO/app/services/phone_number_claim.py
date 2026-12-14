"""Shared checks for assigning phone numbers to tenants."""
from __future__ import annotations

from uuid import UUID

from sqlalchemy.orm import Session

from app.models.phone_number import PhoneNumber, PhoneNumberStatus
from app.models.tenant import Tenant
from app.utils.phone import normalize_phone_e164


class PhoneNumberTakenError(Exception):
    """Number is already assigned to another tenant."""


def assert_phone_available_for_tenant(db: Session, phone_number: str, tenant_id: UUID) -> str:
    """Return E.164 phone or raise PhoneNumberTakenError."""
    norm = normalize_phone_e164(phone_number) or (phone_number or "").strip()
    if not norm:
        raise ValueError("Invalid phone number")

    inv = db.query(PhoneNumber).filter(PhoneNumber.phone_number == norm).first()
    if (
        inv
        and inv.status == PhoneNumberStatus.ASSIGNED
        and inv.tenant_id
        and inv.tenant_id != tenant_id
    ):
        raise PhoneNumberTakenError()

    other = (
        db.query(Tenant)
        .filter(Tenant.id != tenant_id, Tenant.outbound_phone_number == norm)
        .first()
    )
    if other:
        raise PhoneNumberTakenError()

    return norm