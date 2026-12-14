"""Read/write campaign-local lead state. Lead row is identity only."""
from __future__ import annotations

from datetime import datetime
from typing import Optional
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.call import Call
from app.models.campaign import Campaign
from app.models.lead import Lead
from app.utils.campaign_lead_compat import campaign_leads_table_exists
from app.utils.campaign_lead_rules import FOLLOWUP_ELIGIBLE_STATUSES

LIVE_CALL_STATUSES = ("initiated", "ringing", "in_progress")


def get_membership(db: Session, campaign_id: UUID, lead_id: UUID):
    if not campaign_leads_table_exists(db):
        return None
    from app.models.campaign_lead import CampaignLead

    return (
        db.query(CampaignLead)
        .filter(CampaignLead.campaign_id == campaign_id, CampaignLead.lead_id == lead_id)
        .first()
    )


def membership_status(db: Session, campaign_id: UUID, lead: Lead) -> str:
    m = get_membership(db, campaign_id, lead.id)
    if m is not None:
        return (m.status or "queued").strip().lower()
    return (lead.status or "new").strip().lower()


def live_call_for_lead(db: Session, tenant_id: UUID, lead_id: UUID) -> Optional[Call]:
    """Any in-flight call to this person (all campaigns)."""
    return (
        db.query(Call)
        .filter(
            Call.tenant_id == tenant_id,
            Call.lead_id == lead_id,
            Call.status.in_(LIVE_CALL_STATUSES),
        )
        .first()
    )


def set_skip_reason(db: Session, campaign_id: UUID, lead_id: UUID, reason: str) -> None:
    m = get_membership(db, campaign_id, lead_id)
    if m is None:
        return
    m.skip_reason = (reason or "")[:255] or None


def clear_skip_reason(db: Session, campaign_id: UUID, lead_id: UUID) -> None:
    m = get_membership(db, campaign_id, lead_id)
    if m is None:
        return
    m.skip_reason = None


# Explicit Start / Run again: retry these, plus any still queued. Do not reset
# contacted / interested / meeting / not_interested (those already had a conversation).
_REQUEUE_ON_START_STATUSES = frozenset({"failed", "no_answer", "calling", "busy", "voicemail"})


def prepare_memberships_for_start(db: Session, campaign: Campaign) -> int:
    """Reset retryable job rows so Start/Run again can actually dial.

    New list assigns stay queued. Failed / no-answer / stuck calling go back to
    queued with a fresh attempt window. Conversation outcomes are left alone.
    """
    if not campaign_leads_table_exists(db):
        return 0
    from app.models.campaign_lead import CampaignLead

    rows = (
        db.query(CampaignLead)
        .filter(CampaignLead.campaign_id == campaign.id)
        .all()
    )
    changed = 0
    followup = (campaign.campaign_type or "").strip().lower() == "followup"
    for m in rows:
        st = (m.status or "queued").strip().lower()
        if st in _REQUEUE_ON_START_STATUSES:
            m.status = "queued"
            m.call_attempts = 0
            m.last_called_at = None
            m.skip_reason = None
            changed += 1
        elif st in ("queued", "new"):
            m.last_called_at = None
            m.skip_reason = None
            changed += 1
        elif followup and st in FOLLOWUP_ELIGIBLE_STATUSES:
            m.last_called_at = None
            m.skip_reason = None
            changed += 1
    return changed


def outcome_status_from_call(call: Call) -> str:
    if call.status in ("no_answer", "busy", "voicemail"):
        return "no_answer"
    if call.status == "failed":
        return "failed"
    if call.meeting_time:
        return "meeting_scheduled"
    if call.interest_level == "hot":
        return "interested"
    if call.interest_level == "not_interested":
        return "not_interested"
    if call.interest_level in ("warm", "cold"):
        return "contacted"
    if call.status == "completed" or call.started_at:
        return "contacted"
    if call.status in ("initiated", "ringing", "in_progress"):
        return "calling"
    return "no_answer"


def _append_notes(existing: Optional[str], extra: Optional[str]) -> Optional[str]:
    extra = (extra or "").strip()
    if not extra:
        return existing
    prev = (existing or "").strip()
    if not prev:
        return extra
    if extra in prev:
        return prev
    return (prev + "\n" + extra)[:8000]


def initial_membership_state(db: Session, campaign: Campaign, lead: Lead) -> tuple[str, Optional[str]]:
    """State for a NEW membership only. Never used to overwrite an existing row."""
    ct = (campaign.campaign_type or "new_leads").strip().lower()
    if ct != "followup":
        return "queued", None

    from app.models.campaign_lead import CampaignLead

    if campaign_leads_table_exists(db):
        priors = (
            db.query(CampaignLead)
            .filter(
                CampaignLead.lead_id == lead.id,
                CampaignLead.campaign_id != campaign.id,
            )
            .order_by(CampaignLead.last_called_at.desc().nullslast(), CampaignLead.assigned_at.desc())
            .all()
        )
        for prior in priors:
            st = (prior.status or "").strip().lower()
            if st in FOLLOWUP_ELIGIBLE_STATUSES and st not in ("queued", "new"):
                return st, prior.notes

    last_call = (
        db.query(Call)
        .filter(Call.lead_id == lead.id, Call.tenant_id == lead.tenant_id)
        .order_by(Call.created_at.desc())
        .first()
    )
    if last_call:
        st = outcome_status_from_call(last_call)
        if st in FOLLOWUP_ELIGIBLE_STATUSES:
            return st, last_call.summary
        return "queued", last_call.summary

    lead_st = (lead.status or "new").strip().lower()
    if lead_st in FOLLOWUP_ELIGIBLE_STATUSES:
        return lead_st, lead.notes
    return "queued", lead.notes


def apply_membership_dial_start(db: Session, campaign_id: UUID, lead: Lead) -> None:
    now = datetime.utcnow()
    m = get_membership(db, campaign_id, lead.id)
    if m is not None:
        m.status = "calling"
        m.call_attempts = int(m.call_attempts or 0) + 1
        m.last_called_at = now
        m.skip_reason = None
    else:
        lead.status = "calling"
        lead.call_attempts = (lead.call_attempts or 0) + 1
        lead.last_called_at = now
    lead.last_called_at = now


def apply_membership_outcome(
    db: Session,
    call: Call,
    lead: Optional[Lead] = None,
    status_override: Optional[str] = None,
    *,
    skip_reason: Optional[str] = None,
    touch_last_called: bool = True,
) -> Optional[str]:
    """Write call result onto THIS campaign membership. Does not rewrite other campaigns."""
    if not lead and call.lead_id:
        lead = db.query(Lead).filter(Lead.id == call.lead_id).first()
    if not lead:
        return None
    now = datetime.utcnow()
    new_status = (status_override or outcome_status_from_call(call)).strip().lower()
    note_bit = None
    if call.summary:
        note_bit = call.summary
    elif call.client_response:
        note_bit = call.client_response

    if call.campaign_id:
        m = get_membership(db, call.campaign_id, lead.id)
        if m is not None:
            m.status = new_status
            if touch_last_called:
                m.last_called_at = now
                lead.last_called_at = now
            if int(m.call_attempts or 0) < 1:
                m.call_attempts = 1
            m.notes = _append_notes(m.notes, note_bit)
            m.skip_reason = skip_reason
            if call.meeting_time:
                lead.meeting_time = call.meeting_time
            return new_status

    lead.status = new_status
    if touch_last_called:
        lead.last_called_at = now
    if (lead.call_attempts or 0) < 1:
        lead.call_attempts = 1
    if call.meeting_time:
        lead.meeting_time = call.meeting_time
    return new_status


def followup_context(db: Session, campaign_id: Optional[UUID], lead: Lead) -> dict:
    """Status/notes/summary the follow-up agent should use for this campaign."""
    m = get_membership(db, campaign_id, lead.id) if campaign_id else None
    last_call_q = db.query(Call).filter(Call.lead_id == lead.id)
    if campaign_id:
        camp_call = (
            last_call_q.filter(Call.campaign_id == campaign_id)
            .order_by(Call.created_at.desc())
            .first()
        )
        last_call = camp_call or last_call_q.order_by(Call.created_at.desc()).first()
    else:
        last_call = last_call_q.order_by(Call.created_at.desc()).first()

    status = (m.status if m else lead.status) or "contacted"
    notes = (m.notes if m and m.notes else None) or (lead.notes or "")
    summary = None
    if last_call and last_call.summary:
        summary = last_call.summary
    elif notes:
        summary = notes
    return {
        "status": status,
        "notes": notes,
        "last_call": last_call,
        "summary": summary or "No previous call notes available",
        "interest_level": (last_call.interest_level if last_call and last_call.interest_level else "unknown"),
    }
