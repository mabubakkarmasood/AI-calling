"""Identify outbound calls that count against follow_up_calls package limits."""
from __future__ import annotations

from typing import Optional
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.call import Call
from app.models.campaign import Campaign

FOLLOW_UP_CALL_TYPE = "follow_up"
FOLLOWUP_CAMPAIGN_TYPE = "followup"


def is_follow_up_call_request(
    call_type: Optional[str],
    campaign_id: Optional[UUID],
    db: Session,
    tenant_id: UUID,
) -> bool:
    """True when a dial about to be placed should meter follow_up_calls."""
    if (call_type or "").strip() == FOLLOW_UP_CALL_TYPE:
        return True
    if not campaign_id:
        return False
    camp = (
        db.query(Campaign)
        .filter(Campaign.id == campaign_id, Campaign.tenant_id == tenant_id)
        .first()
    )
    return bool(camp and (camp.campaign_type or "") == FOLLOWUP_CAMPAIGN_TYPE)


def call_qualifies_as_follow_up(call: Call, db: Session) -> bool:
    """True when an existing Call row counts as a follow-up outbound dial."""
    if (call.direction or "outbound") != "outbound":
        return False
    if (call.call_type or "").strip() == FOLLOW_UP_CALL_TYPE:
        return True
    if not call.campaign_id:
        return False
    camp = db.query(Campaign).filter(Campaign.id == call.campaign_id).first()
    return bool(camp and (camp.campaign_type or "") == FOLLOWUP_CAMPAIGN_TYPE)


def default_call_type_for_campaign(campaign: Campaign) -> str:
    if (campaign.campaign_type or "") == FOLLOWUP_CAMPAIGN_TYPE:
        return FOLLOW_UP_CALL_TYPE
    return "cold_call"
