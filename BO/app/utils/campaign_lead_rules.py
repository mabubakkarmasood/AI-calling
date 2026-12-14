"""Campaign-type lead eligibility and list-assignment helpers."""
from __future__ import annotations

from typing import Any, Dict, FrozenSet, Optional, Tuple
from uuid import UUID

from sqlalchemy import func
from sqlalchemy.orm import Session

COLD_CALL_ELIGIBLE_STATUSES: FrozenSet[str] = frozenset({"new", "queued", "no_answer"})

FOLLOWUP_ELIGIBLE_STATUSES: FrozenSet[str] = frozenset(
    {
        "contacted",
        "interested",
        "meeting_scheduled",
        "no_answer",
        "queued",
    }
)

_QUEUE_ON_ASSIGN_STATUSES: FrozenSet[str] = frozenset(
    {
        "new",
        "no_answer",
        "contacted",
        "interested",
        "meeting_scheduled",
        "not_interested",
    }
)


def eligible_statuses_for_campaign(campaign_type: Optional[str]) -> FrozenSet[str]:
    ct = (campaign_type or "new_leads").strip().lower()
    if ct == "followup":
        return FOLLOWUP_ELIGIBLE_STATUSES
    return COLD_CALL_ELIGIBLE_STATUSES


def skip_reason_for_status(status: str, campaign_type: Optional[str]) -> Optional[str]:
    """Human-readable reason when a lead is linked but not callable for this campaign."""
    st = (status or "new").strip().lower()
    eligible = eligible_statuses_for_campaign(campaign_type)
    if st in eligible:
        return None
    labels = {
        "contacted": "already contacted (cold-call campaigns skip follow-up-ready leads)",
        "interested": "already interested (not included on new-leads campaigns)",
        "meeting_scheduled": "meeting already scheduled",
        "not_interested": "marked not interested (follow-up does not auto-dial)",
        "calling": "call in progress",
        "failed": "failed status",
    }
    if st in labels:
        return labels[st]
    return f"status '{st}' is not eligible for this campaign type"


def should_queue_on_assign(status: str, campaign_type: Optional[str]) -> bool:
    st = (status or "new").strip().lower()
    if st not in _QUEUE_ON_ASSIGN_STATUSES:
        return False
    return st in eligible_statuses_for_campaign(campaign_type)


def assign_leads_from_list(
    leads,
    campaign,
) -> Tuple[int, int, Dict[str, int]]:
    """
    Deprecated: use campaign_lead_membership.assign_leads_to_campaign_membership with a DB session.
    Kept for callers that only need in-memory rules tests.
    """
    eligible = eligible_statuses_for_campaign(campaign.campaign_type)
    skipped_by_status: Dict[str, int] = {}
    linked = 0
    callable_count = 0

    for lead in leads:
        if lead.tenant_id != campaign.tenant_id:
            continue
        lead.campaign_id = campaign.id
        linked += 1
        st = (lead.status or "new").strip().lower()
        if st in eligible:
            callable_count += 1
        else:
            skipped_by_status[st] = skipped_by_status.get(st, 0) + 1

    return linked, callable_count, skipped_by_status


def compute_campaign_lead_stats(
    db: Session,
    tenant_id: UUID,
    campaign_id: UUID,
    campaign_type: Optional[str],
) -> Dict[str, Any]:
    """Counts for all leads on this campaign (membership table or legacy campaign_id)."""
    from app.models.lead import Lead
    from app.utils.campaign_lead_compat import campaign_leads_table_exists

    eligible = eligible_statuses_for_campaign(campaign_type)
    if campaign_leads_table_exists(db):
        from app.models.campaign_lead import CampaignLead

        rows = (
            db.query(CampaignLead.status, func.count(CampaignLead.id))
            .filter(
                CampaignLead.tenant_id == tenant_id,
                CampaignLead.campaign_id == campaign_id,
            )
            .group_by(CampaignLead.status)
            .all()
        )
    else:
        rows = (
            db.query(Lead.status, func.count(Lead.id))
            .filter(Lead.tenant_id == tenant_id, Lead.campaign_id == campaign_id)
            .group_by(Lead.status)
            .all()
        )
    breakdown: Dict[str, int] = {}
    for status, count in rows:
        key = (status or "new").strip().lower()
        breakdown[key] = breakdown.get(key, 0) + int(count)

    assigned = sum(breakdown.values())
    callable_count = sum(c for st, c in breakdown.items() if st in eligible)
    skipped_dial = max(0, assigned - callable_count)

    return {
        "leads_assigned": assigned,
        "leads_callable": callable_count,
        "leads_skipped_dial": skipped_dial,
        "lead_status_breakdown": breakdown,
    }