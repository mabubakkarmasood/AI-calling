"""Celery tasks for campaign call execution.
Enterprise: chunked execution so agent runs several times per minute via re-queue."""
import asyncio
import logging
from datetime import datetime
from app.workers.celery_app import celery_app
from app.database import SessionLocal
from app.utils.live_call_capacity import LiveCallCapacityExceeded

logger = logging.getLogger(__name__)


@celery_app.task(name="run_campaign", bind=True, max_retries=3)
def run_campaign_task(self, campaign_id: str, tenant_id: str):
    """Run one chunk of a campaign: create calls, enqueue per-call tasks, re-queue self if more work."""
    db = SessionLocal()
    try:
        from app.services.campaign_engine import CampaignEngine
        from app.services.campaign_engine import REQUEUE_COUNTDOWN_SEC

        engine = CampaignEngine(db)
        work_items, has_more, completed = engine.run_campaign_chunk(campaign_id, tenant_id)

        for call_id, tid, lead_id, countdown_sec in work_items:
            initiate_single_call_task.apply_async(
                args=[call_id, tid, lead_id],
                countdown=countdown_sec,
            )

        if has_more and not completed:
            run_campaign_task.apply_async(
                args=[campaign_id, tenant_id],
                countdown=REQUEUE_COUNTDOWN_SEC,
            )
            logger.info(f"Campaign {campaign_id} re-queued in {REQUEUE_COUNTDOWN_SEC}s")
        else:
            logger.info(f"Campaign {campaign_id} chunk done (completed={completed})")
    except Exception as e:
        logger.error(f"Campaign {campaign_id} failed: {e}")
        raise self.retry(exc=e, countdown=60)
    finally:
        db.close()


@celery_app.task(name="initiate_single_call", bind=True, max_retries=3)
def initiate_single_call_task(self, call_id: str, tenant_id: str, lead_id: str):
    """Initiate a single call to a lead with rate limiting."""
    db = SessionLocal()
    try:
        import asyncio
        from app.models.call import Call
        from app.models.lead import Lead
        from app.services.calling_service import CallingService

        call = db.query(Call).filter(Call.id == call_id).first()
        lead = db.query(Lead).filter(Lead.id == lead_id).first()

        if not call or not lead:
            logger.error(f"Call or lead not found: call={call_id}, lead={lead_id}")
            return

        from app.utils.follow_up_call_metering import call_qualifies_as_follow_up
        from app.services.usage_service import UsageService

        usage_service = UsageService(db)
        if call_qualifies_as_follow_up(call, db):
            fu_allowed, fu_msg, _fu_cur, _fu_lim = usage_service.check_follow_up_call_limit(tenant_id)
            if not fu_allowed:
                logger.warning("Follow-up call limit reached for tenant %s: %s", tenant_id, fu_msg)
                call.status = "failed"
                db.commit()
                return

        allowed, ob_msg, _ob_cur, _ob_lim = usage_service.check_call_limit(tenant_id)
        if not allowed:
            logger.warning("Outbound call limit reached for tenant %s: %s", tenant_id, ob_msg)
            call.status = "failed"
            db.commit()
            return

        svc = CallingService()
        
        # Run async function in sync context
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            result = loop.run_until_complete(
                svc.create_outbound_call(
                    tenant_id=tenant_id,
                    lead_phone=lead.phone,
                    lead_name=lead.name,
                    call_id=call_id,
                    db=db,
                )
            )
            call.vapi_call_id = result.get("id")  # Twilio SID
            call.status = "ringing"
            from app.services.campaign_membership_state import apply_membership_dial_start

            if call.campaign_id:
                apply_membership_dial_start(db, call.campaign_id, lead)
            else:
                lead.status = "calling"
                lead.call_attempts = (lead.call_attempts or 0) + 1
                lead.last_called_at = datetime.utcnow()
            from app.models.campaign import Campaign
            camp = db.query(Campaign).filter(Campaign.id == call.campaign_id).first()
            if camp:
                camp.completed_calls = (camp.completed_calls or 0) + 1
            
            usage_service.increment_calls(tenant_id)
            usage_service.record_follow_up_call_placed(tenant_id, call)
            
            db.commit()
        finally:
            loop.close()

    except LiveCallCapacityExceeded as e:
        logger.warning(
            "Live call capacity reached for campaign call %s; will retry: %s",
            call_id,
            e,
        )
        raise self.retry(exc=e, countdown=30 * (2 ** self.request.retries))

    except ValueError as e:
        # Rate limit or validation error - retry with exponential backoff
        logger.warning(f"Rate limited or validation error for call {call_id}: {e}")
        if "rate limit" in str(e).lower():
            raise self.retry(exc=e, countdown=60 * (2 ** self.request.retries))
        if call:
            call.status = "failed"
            db.commit()
    except Exception as e:
        logger.error(f"Failed to initiate call {call_id}: {e}")
        if call:
            call.status = "failed"
            db.commit()
        # Retry on transient errors
        if self.request.retries < self.max_retries:
            raise self.retry(exc=e, countdown=30 * (2 ** self.request.retries))
    finally:
        db.close()


@celery_app.task(name="process_phone_number_releases")
def process_phone_number_releases_task():
    """Process scheduled phone number releases (run via cron/celery beat)."""
    db = SessionLocal()
    try:
        from app.services.phone_number_inventory import PhoneNumberInventoryService
        inventory = PhoneNumberInventoryService(db)
        count = inventory.process_scheduled_releases()
        if count > 0:
            logger.info(f"Processed {count} scheduled phone number releases")
        return {"processed": count}
    except Exception as e:
        logger.error(f"Error processing phone number releases: {e}")
        raise
    finally:
        db.close()
