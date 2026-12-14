"""Link leads to campaigns without removing them from other campaigns."""
from __future__ import annotations

from typing import Dict, List, Set
from uuid import UUID

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.campaign import Campaign
from app.models.campaign_lead import CampaignLead
from app.models.lead import Lead
from app.utils.campaign_lead_compat import campaign_leads_table_exists
from app.utils.campaign_lead_rules import (
    assign_leads_from_list,
    eligible_statuses_for_campaign,
    skip_reason_for_status,
)


def ensure_campaign_lead_link(
    db: Session,
    *,
    tenant_id: UUID,
    campaign_id: UUID,
    lead_id: UUID,
) -> bool:
    """Create membership if missing. Returns True if a new row was added. Never overwrites existing state."""
    if not campaign_leads_table_exists(db):
        lead = db.query(Lead).filter(Lead.id == lead_id, Lead.tenant_id == tenant_id).first()
        if lead and lead.campaign_id != campaign_id:
            lead.campaign_id = campaign_id
            return True
        return False
    existing = (
        db.query(CampaignLead.id)
        .filter(CampaignLead.campaign_id == campaign_id, CampaignLead.lead_id == lead_id)
        .first()
    )
    if existing:
        return False
    campaign = db.query(Campaign).filter(Campaign.id == campaign_id).first()
    lead = db.query(Lead).filter(Lead.id == lead_id).first()
    status = "queued"
    notes = None
    if campaign and lead:
        from app.services.campaign_membership_state import initial_membership_state

        status, notes = initial_membership_state(db, campaign, lead)
    db.add(
        CampaignLead(
            tenant_id=tenant_id,
            campaign_id=campaign_id,
            lead_id=lead_id,
            status=status,
            notes=notes,
        )
    )
    return True


def campaign_leads_query(db: Session, campaign_id: UUID, tenant_id: UUID):
    """Leads that are members of this campaign."""
    if campaign_leads_table_exists(db):
        return (
            db.query(Lead)
            .join(CampaignLead, CampaignLead.lead_id == Lead.id)
            .filter(
                CampaignLead.campaign_id == campaign_id,
                Lead.tenant_id == tenant_id,
            )
        )
    return db.query(Lead).filter(Lead.tenant_id == tenant_id, Lead.campaign_id == campaign_id)


def count_campaign_members(db: Session, campaign_id: UUID, tenant_id: UUID) -> int:
    if campaign_leads_table_exists(db):
        return (
            db.query(func.count(CampaignLead.id))
            .filter(CampaignLead.campaign_id == campaign_id, CampaignLead.tenant_id == tenant_id)
            .scalar()
            or 0
        )
    return (
        db.query(func.count(Lead.id))
        .filter(Lead.campaign_id == campaign_id, Lead.tenant_id == tenant_id)
        .scalar()
        or 0
    )


def refresh_campaign_callable_total(db: Session, campaign: Campaign) -> int:
    """Update campaign.total_leads to callable count for this campaign's membership."""
    eligible = list(eligible_statuses_for_campaign(campaign.campaign_type))
    if campaign_leads_table_exists(db):
        total = (
            db.query(func.count(CampaignLead.id))
            .filter(
                CampaignLead.campaign_id == campaign.id,
                CampaignLead.tenant_id == campaign.tenant_id,
                CampaignLead.status.in_(eligible),
            )
            .scalar()
            or 0
        )
    else:
        total = (
            db.query(func.count(Lead.id))
            .filter(
                Lead.campaign_id == campaign.id,
                Lead.tenant_id == campaign.tenant_id,
                Lead.status.in_(eligible),
            )
            .scalar()
            or 0
        )
    campaign.total_leads = int(total)
    return int(total)


def assign_leads_to_campaign_membership(
    db: Session,
    campaign: Campaign,
    leads: List[Lead],
) -> Dict[str, object]:
    """
    Add leads to campaign roster. Does not remove other campaigns' memberships.
    Does not overwrite existing membership status/notes.
    """
    if not campaign_leads_table_exists(db):
        linked, callable_count, skipped_by_status = assign_leads_from_list(leads, campaign)
        for lead in leads:
            if lead.tenant_id == campaign.tenant_id:
                lead.campaign_id = campaign.id
        skipped = linked - callable_count
        refresh_campaign_callable_total(db, campaign)
        return {
            "linked": linked,
            "new_links": linked,
            "callable": callable_count,
            "skipped": skipped,
            "skipped_by_status": skipped_by_status,
            "total_in_list": len(leads),
        }

    from app.services.campaign_membership_state import initial_membership_state

    eligible = eligible_statuses_for_campaign(campaign.campaign_type)
    skipped_by_status: Dict[str, int] = {}
    linked = 0
    new_links = 0
    callable_count = 0

    existing: Dict[UUID, CampaignLead] = {
        row.lead_id: row
        for row in db.query(CampaignLead).filter(CampaignLead.campaign_id == campaign.id).all()
    }
    existing_ids: Set[UUID] = set(existing.keys())

    for lead in leads:
        if lead.tenant_id != campaign.tenant_id:
            continue
        if lead.id in existing_ids:
            membership = existing[lead.id]
            st = (membership.status or "queued").strip().lower()
            linked += 1
        else:
            status, notes = initial_membership_state(db, campaign, lead)
            membership = CampaignLead(
                tenant_id=campaign.tenant_id,
                campaign_id=campaign.id,
                lead_id=lead.id,
                status=status,
                notes=notes,
            )
            db.add(membership)
            existing[lead.id] = membership
            existing_ids.add(lead.id)
            new_links += 1
            linked += 1
            st = (status or "queued").strip().lower()
            # Keep lead.campaign_id as a hint of last-assigned campaign; do not steal roster.
            if not lead.campaign_id:
                lead.campaign_id = campaign.id

        if st in eligible:
            callable_count += 1
        else:
            skipped_by_status[st] = skipped_by_status.get(st, 0) + 1
            if not membership.skip_reason:
                membership.skip_reason = skip_reason_for_status(st, campaign.campaign_type)

    skipped = linked - callable_count
    refresh_campaign_callable_total(db, campaign)

    return {
        "linked": linked,
        "new_links": new_links,
        "callable": callable_count,
        "skipped": skipped,
        "skipped_by_status": skipped_by_status,
        "total_in_list": len(leads),
    }
