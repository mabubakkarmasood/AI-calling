"""
Campaign engine service.
Manages campaign execution, lead selection, and call scheduling.
Enterprise: chunked execution so the agent runs several times per minute
(via re-queued tasks) and no duplicate calls per (campaign, lead).
"""
import logging
import asyncio
from datetime import datetime, timedelta
from typing import List, Optional, Tuple
from uuid import UUID
from sqlalchemy.orm import Session

from app.models.campaign import Campaign
from app.models.lead import Lead
from app.models.call import Call

logger = logging.getLogger(__name__)

# Process this many leads per run; worker re-queues so agent "runs" every ~15-30 sec
CAMPAIGN_CHUNK_SIZE = 10
REQUEUE_COUNTDOWN_SEC = 15


def sync_campaign_leads_from_list(db: Session, campaign: Campaign) -> dict:
    """
    When a campaign is linked to a list, ensure those leads have campaign_id set
  so start/run logic can find them.
    Returns stats for UI: linked, callable, skipped, skipped_by_status.
    """
    from app.services.campaign_lead_membership import assign_leads_to_campaign_membership
    from app.utils.campaign_lead_rules import eligible_statuses_for_campaign

    empty = {
        "linked": 0,
        "callable": 0,
        "skipped": 0,
        "skipped_by_status": {},
        "total_in_list": 0,
    }
    if not campaign.list_id:
        return empty
    from app.models.list import List as ListModel

    lst = (
        db.query(ListModel)
        .filter(ListModel.id == campaign.list_id, ListModel.tenant_id == campaign.tenant_id)
        .first()
    )
    if not lst:
        return empty

    list_leads = [ld for ld in lst.leads if ld.tenant_id == campaign.tenant_id]
    stats = assign_leads_to_campaign_membership(db, campaign, list_leads)
    return {
        "linked": stats.get("linked", 0),
        "new_links": stats.get("new_links", 0),
        "callable": stats.get("callable", 0),
        "skipped": stats.get("skipped", 0),
        "skipped_by_status": stats.get("skipped_by_status", {}),
        "total_in_list": stats.get("total_in_list", len(list_leads)),
    }


class CampaignEngine:
    def __init__(self, db: Session):
        self.db = db

    def get_eligible_leads(
        self, campaign: Campaign, exclude_already_initiated: bool = False
    ) -> List[Lead]:
        """Leads eligible to dial in THIS campaign (membership status + campaign call count)."""
        from sqlalchemy import func as sa_func
        from app.utils.campaign_lead_compat import campaign_leads_table_exists
        from app.utils.campaign_lead_rules import eligible_statuses_for_campaign

        status_filter = list(eligible_statuses_for_campaign(campaign.campaign_type))

        camp_attempts = (
            self.db.query(Call.lead_id, sa_func.count(Call.id).label("cnt"))
            .filter(Call.campaign_id == campaign.id)
            .group_by(Call.lead_id)
            .subquery()
        )

        query = self.db.query(Lead).outerjoin(camp_attempts, Lead.id == camp_attempts.c.lead_id)
        if campaign_leads_table_exists(self.db):
            from app.models.campaign_lead import CampaignLead

            query = query.join(CampaignLead, CampaignLead.lead_id == Lead.id).filter(
                CampaignLead.campaign_id == campaign.id,
                Lead.tenant_id == campaign.tenant_id,
                CampaignLead.status.in_(status_filter),
                sa_func.coalesce(CampaignLead.call_attempts, 0) < campaign.max_retries,
            )
        else:
            query = query.filter(
                Lead.tenant_id == campaign.tenant_id,
                Lead.campaign_id == campaign.id,
                Lead.status.in_(status_filter),
                sa_func.coalesce(camp_attempts.c.cnt, 0) < campaign.max_retries,
            )

        if campaign.lead_filter:
            filters = campaign.lead_filter
            if filters.get("company"):
                query = query.filter(Lead.company.ilike(f"%{filters['company']}%"))

        if exclude_already_initiated:
            active_subq = (
                self.db.query(Call.lead_id)
                .filter(
                    Call.campaign_id == campaign.id,
                    Call.status.in_(["initiated", "ringing", "in_progress"]),
                )
                .subquery()
            )
            query = query.filter(~Lead.id.in_(self.db.query(active_subq.c.lead_id)))

        return query.order_by(sa_func.coalesce(camp_attempts.c.cnt, 0).asc(), Lead.created_at.asc()).all()

    def in_flight_lead_count(self, campaign: Campaign) -> int:
        """Memberships currently mid-dial. Must not mark the campaign complete until these settle."""
        from app.utils.campaign_lead_compat import campaign_leads_table_exists

        if campaign_leads_table_exists(self.db):
            from app.models.campaign_lead import CampaignLead

            return (
                self.db.query(CampaignLead)
                .filter(
                    CampaignLead.campaign_id == campaign.id,
                    CampaignLead.status == "calling",
                )
                .count()
            )
        return (
            self.db.query(Lead)
            .filter(Lead.campaign_id == campaign.id, Lead.status == "calling")
            .count()
        )

    def why_not_call_now(self, campaign: Campaign, lead: Lead) -> Optional[str]:
        """None if this campaign can dial now; otherwise a short skip reason."""
        from app.services.campaign_membership_state import get_membership, live_call_for_lead

        if campaign.schedule_config:
            config = campaign.schedule_config
            allowed_days = config.get("days", [0, 1, 2, 3, 4])
            start_hour = config.get("start_hour", 9)
            end_hour = config.get("end_hour", 17)
            tz_name = config.get("timezone") or "UTC"
            try:
                from zoneinfo import ZoneInfo
                now_local = datetime.now(ZoneInfo(str(tz_name)))
            except Exception:
                now_local = datetime.utcnow()
            if now_local.weekday() not in allowed_days:
                return "outside calling days"
            if now_local.hour < start_hour or now_local.hour >= end_hour:
                return "outside calling hours"

        now_utc = datetime.utcnow()
        ct = (campaign.campaign_type or "new_leads").strip().lower()
        min_interval = timedelta(0) if ct == "followup" else timedelta(hours=24)
        membership = get_membership(self.db, campaign.id, lead.id)
        last = membership.last_called_at if membership is not None else lead.last_called_at
        if last and min_interval.total_seconds() > 0:
            last_naive = last.replace(tzinfo=None) if getattr(last, "tzinfo", None) else last
            if now_utc - last_naive < min_interval:
                return "retry window for this campaign"

        live = live_call_for_lead(self.db, campaign.tenant_id, lead.id)
        if live:
            return "on a live call"

        return None

    def should_call_now(self, campaign: Campaign, lead: Lead) -> bool:
        return self.why_not_call_now(campaign, lead) is None

    def run_campaign_chunk(
        self, campaign_id: str, tenant_id: str
    ) -> Tuple[List[Tuple[str, str, str, float]], bool, bool]:
        """
        Process one chunk of leads: create Call records and return work items for the worker
        to enqueue (call_id, tenant_id, lead_id, countdown_sec). No Twilio calls here.
        Returns (work_items, has_more, completed).
        Enterprise: agent runs several times per minute via worker re-queue; no duplicate calls.
        """
        campaign = self.db.query(Campaign).filter(Campaign.id == campaign_id).first()
        if not campaign or not campaign.is_active:
            logger.info(f"Campaign {campaign_id} not active, stopping")
            return [], False, True

        eligible = self.get_eligible_leads(campaign, exclude_already_initiated=True)
        if not campaign.total_leads:
            campaign.total_leads = len(self.get_eligible_leads(campaign, exclude_already_initiated=False))
        self.db.commit()

        work_items: List[Tuple[str, str, str, float]] = []
        cpm = max(1, min(campaign.calls_per_minute or 2, 60))
        interval_sec = 60.0 / cpm

        from app.services.campaign_membership_state import set_skip_reason, clear_skip_reason

        chunk = []
        hit_daily_cap = False
        for lead in eligible[:CAMPAIGN_CHUNK_SIZE]:
            self.db.refresh(campaign)
            if not campaign.is_active:
                break
            skip = self.why_not_call_now(campaign, lead)
            if skip:
                logger.info(
                    "Campaign %s: skip lead %s (%s) - %s",
                    campaign_id,
                    lead.id,
                    lead.phone,
                    skip,
                )
                set_skip_reason(self.db, campaign.id, lead.id, skip)
                self.db.commit()
                continue
            today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
            today_calls = (
                self.db.query(Call)
                .filter(
                    Call.campaign_id == campaign.id,
                    Call.created_at >= today_start,
                )
                .count()
            )
            if today_calls >= (campaign.max_calls_per_day or 999999):
                hit_daily_cap = True
                set_skip_reason(self.db, campaign.id, lead.id, "daily call cap")
                self.db.commit()
                break
            chunk.append(lead)

        if eligible and not chunk:
            logger.warning(
                "Campaign %s: %s eligible lead(s) but none callable now (%s)",
                campaign_id,
                len(eligible),
                "daily cap" if hit_daily_cap else "schedule, retry window, or live call",
            )

        for i, lead in enumerate(chunk):
            from app.utils.follow_up_call_metering import default_call_type_for_campaign

            clear_skip_reason(self.db, campaign.id, lead.id)
            call = Call(
                tenant_id=campaign.tenant_id,
                campaign_id=campaign.id,
                lead_id=lead.id,
                call_type=default_call_type_for_campaign(campaign),
                status="initiated",
            )
            self.db.add(call)
            self.db.commit()
            self.db.refresh(call)
            delay = i * interval_sec
            work_items.append((str(call.id), str(tenant_id), str(lead.id), delay))

        remaining = self.get_eligible_leads(campaign)
        in_flight = self.in_flight_lead_count(campaign)
        completed = not remaining and in_flight == 0
        has_more = (not completed) and not hit_daily_cap
        if completed:
            campaign.status = "completed"
            campaign.is_active = False
            campaign.completed_at = datetime.utcnow()
            self.db.commit()
            logger.info(f"Campaign {campaign_id} completed")
        elif in_flight:
            logger.info(
                "Campaign %s still has %s in-flight call(s); not completing yet",
                campaign_id,
                in_flight,
            )
        return work_items, has_more, completed

    async def run_campaign(self, campaign_id: str, tenant_id: str):
        """
        Legacy full run (one long loop). Prefer run_campaign_chunk + worker for enterprise.
        """
        from app.services.calling_service import CallingService

        campaign = self.db.query(Campaign).filter(Campaign.id == campaign_id).first()
        if not campaign or not campaign.is_active:
            logger.info(f"Campaign {campaign_id} not active, stopping")
            return

        svc = CallingService()
        eligible_leads = self.get_eligible_leads(campaign, exclude_already_initiated=True)

        campaign.total_leads = len(eligible_leads)
        self.db.commit()

        calls_made = 0
        for lead in eligible_leads:
            self.db.refresh(campaign)
            if not campaign.is_active:
                break
            if self.why_not_call_now(campaign, lead):
                continue
            if calls_made >= (campaign.max_calls_per_day or 999999):
                break

            try:
                from app.utils.follow_up_call_metering import default_call_type_for_campaign

                call = Call(
                    tenant_id=campaign.tenant_id,
                    campaign_id=campaign.id,
                    lead_id=lead.id,
                    call_type=default_call_type_for_campaign(campaign),
                    status="initiated",
                )
                self.db.add(call)
                self.db.commit()
                self.db.refresh(call)

                twilio_call = await svc.create_outbound_call(
                    tenant_id=str(tenant_id),
                    lead_phone=lead.phone,
                    lead_name=lead.name,
                    call_id=str(call.id),
                    db=self.db,
                )

                call.vapi_call_id = twilio_call.get("id")
                call.status = "ringing"
                from app.services.campaign_membership_state import apply_membership_dial_start

                apply_membership_dial_start(self.db, campaign.id, lead)
                self.db.commit()

                campaign.completed_calls += 1
                self.db.commit()

                calls_made += 1
                logger.info(f"Initiated call to {lead.name} ({lead.phone})")
                await asyncio.sleep(60 / max(1, campaign.calls_per_minute or 2))

            except Exception as e:
                logger.error(f"Failed to call lead {lead.id}: {e}")
                if call:
                    call.status = "failed"
                    self.db.commit()
                continue

        remaining = self.get_eligible_leads(campaign)
        in_flight = self.in_flight_lead_count(campaign)
        if not remaining and in_flight == 0:
            campaign.status = "completed"
            campaign.is_active = False
            campaign.completed_at = datetime.utcnow()
            self.db.commit()
            logger.info(f"Campaign {campaign_id} completed")
