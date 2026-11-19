"""Ensure inbound calls have a Lead row for scheduling and email."""
from __future__ import annotations

import logging
from sqlalchemy.orm import Session

from app.models.call import Call
from app.models.lead import Lead
from app.models.tenant import Tenant
from app.utils.phone import normalize_phone_e164

logger = logging.getLogger(__name__)


def ensure_inbound_call_lead(
    db: Session,
    call: Call | None,
    tenant: Tenant | None,
    *,
    name: str | None = None,
) -> Lead | None:
    """Create or return a lead for an inbound call (unknown callers included)."""
    if not call or not tenant:
        return None
    if call.lead_id:
        lead = db.query(Lead).filter(Lead.id == call.lead_id).first()
        if lead:
            if name and name.strip() and (lead.name or "").strip() in ("", "Unknown Caller"):
                lead.name = name.strip()[:255]
                db.commit()
            return lead
    phone_raw = (call.caller_number or "").strip()
    if not phone_raw:
        return None
    phone = normalize_phone_e164(phone_raw) or phone_raw
    existing = (
        db.query(Lead)
        .filter(Lead.tenant_id == tenant.id, Lead.phone == phone)
        .first()
    )
    if existing:
        call.lead_id = existing.id
        db.commit()
        return existing
    display_name = (name or "").strip() or "Unknown Caller"
    lead = Lead(
        tenant_id=tenant.id,
        name=display_name[:255],
        phone=phone,
        status="contacted",
        integration_source="inbound_voice",
        notes="Created from inbound call",
    )
    db.add(lead)
    db.flush()
    call.lead_id = lead.id
    db.commit()
    logger.info("Created inbound lead %s for call %s", lead.id, call.id)
    return lead