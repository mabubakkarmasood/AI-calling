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


def sync_campaign_leads_from_list(db: Session, campaign: Campaign) -> int:
    """
    When a campaign is linked to a list, ensure those leads have campaign_id set
    so start/run logic can find them (list assignment only updated total_leads before).
    """
    if not campaign.list_id:
        return 0
    from app.models.list import List as ListModel

    lst = (
        db.query(ListModel)
        .filter(ListModel.id == campaign.list_id, ListModel.tenant_id == campaign.tenant_id)
        .first()
    )
    if not lst:
        return 0

    attached = 0
    for lead in lst.leads:
        if lead.tenant_id != campaign.tenant_id:
            continue
        lead.campaign_id = campaign.id
        if lead.status in ("new", "no_answer"):
            lead.status = "queued"
        attached += 1

    if attached:
        from sqlalchemy import func as sa_func

        campaign.total_leads = (
            db.query(sa_func.count(Lead.id))
            .filter(
                Lead.campaign_id == campaign.id,
                Lead.status.in_(["new", "queued", "no_answer"]),
            )
            .scalar()
            or 0
        )
    return attached


class CampaignEngine:
    def __init__(self, db: Session):
        self.db = db

    def get_eligible_leads(
        self, campaign: Campaign, exclude_already_initiated: bool = False
    ) -> List[Lead]:
        """Get leads that are eligible for calling in this campaign.
        Uses campaign-specific call count (not lead's lifetime call_attempts).
        """
        from sqlalchemy import func as sa_func

        # Subquery: count calls in THIS campaign per lead
        camp_attempts = (
            self.db.query(Call.lead_id, sa_func.count(Call.id).label("cnt"))
            .filter(Call.campaign_id == campaign.id)
            .group_by(Call.lead_id)
            .subquery()
        )

        query = (
            self.db.query(Lead)
            .outerjoin(camp_attempts, Lead.id == camp_attempts.c.lead_id)
            .filter(
                Lead.tenant_id == campaign.tenant_id,
                Lead.campaign_id == campaign.id,
                Lead.status.in_(["new", "queued", "no_answer"]),
                sa_func.coalesce(camp_attempts.c.cnt, 0) < campaign.max_retries,
            )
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
                    Call.status.in_(["initiated", "ringing"]),
                )
                .subquery()
            )
            query = query.filter(~Lead.id.in_(self.db.query(active_subq.c.lead_id)))

        return query.order_by(sa_func.coalesce(camp_attempts.c.cnt, 0).asc(), Lead.created_at.asc()).all()

    def should_call_now(self, campaign: Campaign, lead: Lead) -> bool:
        """Check if it's appropriate to call right now based on schedule config."""
        if campaign.schedule_config:
            config = campaign.schedule_config
            allowed_days = config.get("days", [0, 1, 2, 3, 4])  # Default: Mon-Fri
            start_hour = config.get("start_hour", 9)
            end_hour = config.get("end_hour", 17)
            tz_name = config.get("timezone") or "UTC"
            try:
                from zoneinfo import ZoneInfo
                now = datetime.now(ZoneInfo(str(tz_name)))
            except Exception:
                now = datetime.utcnow()

            if now.weekday() not in allowed_days:
                return False
            if now.hour < start_hour or now.hour >= end_hour:
                return False
        else:
            now = datetime.utcnow()

        # Don't call too frequently
        if lead.last_called_at:
            min_interval = timedelta(hours=24)
            if now - lead.last_called_at < min_interval:
                return False

        return True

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

        chunk = []
        for lead in eligible[:CAMPAIGN_CHUNK_SIZE]:
            self.db.refresh(campaign)
            if not campaign.is_active:
                break
            if not self.should_call_now(campaign, lead):
                continue
            # Daily cap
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
                break
            chunk.append(lead)

        if eligible and not chunk:
            logger.warning(
                "Campaign %s: %s eligible lead(s) but none callable now "
                "(calling schedule, daily cap, or 24h retry since last call)",
                campaign_id,
                len(eligible),
            )

        for i, lead in enumerate(chunk):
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
            delay = i * interval_sec
            work_items.append((str(call.id), str(tenant_id), str(lead.id), delay))

        has_more = len(self.get_eligible_leads(campaign, exclude_already_initiated=True)) > 0
        remaining = self.get_eligible_leads(campaign)
        completed = not remaining
        if completed:
            campaign.status = "completed"
            campaign.is_active = False
            campaign.completed_at = datetime.utcnow()
            self.db.commit()
            logger.info(f"Campaign {campaign_id} completed")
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
            if not self.should_call_now(campaign, lead):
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
                lead.status = "calling"
                lead.call_attempts += 1
                lead.last_called_at = datetime.utcnow()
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
        if not remaining:
            campaign.status = "completed"
            campaign.is_active = False
            campaign.completed_at = datetime.utcnow()
            self.db.commit()
            logger.info(f"Campaign {campaign_id} completed")
