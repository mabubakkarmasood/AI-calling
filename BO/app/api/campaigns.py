import asyncio
import logging
from typing import Optional
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, status, BackgroundTasks
from sqlalchemy import func
from sqlalchemy.orm import Session
from datetime import datetime

from app.database import get_db, SessionLocal
from app.models.campaign import Campaign
from app.models.lead import Lead
from app.models.call import Call
from app.models.user import User
from app.schemas.campaign import (
    CampaignCreate,
    CampaignUpdate,
    CampaignResponse,
    CampaignListResponse,
    CampaignActivityResponse,
    CampaignActiveCallRow,
    CampaignLeadActivityRow,
)
from app.utils.auth_utils import get_current_user
from app.utils.tenant_context import get_current_tenant_id
from app.services.usage_service import UsageService

router = APIRouter()
logger = logging.getLogger(__name__)


def _campaign_response(campaign: Campaign, db: Session) -> CampaignResponse:
    from app.utils.campaign_lead_rules import compute_campaign_lead_stats

    stats = compute_campaign_lead_stats(db, campaign.tenant_id, campaign.id, campaign.campaign_type)
    callable_count = int(stats["leads_callable"])
    assigned = int(stats["leads_assigned"])
    if assigned <= 0:
        from app.utils.campaign_lead_compat import campaign_leads_table_exists

        if campaign_leads_table_exists(db):
            from app.models.campaign_lead import CampaignLead

            assigned = (
                db.query(func.count(CampaignLead.id))
                .filter(
                    CampaignLead.campaign_id == campaign.id,
                    CampaignLead.tenant_id == campaign.tenant_id,
                )
                .scalar()
                or 0
            )
        else:
            assigned = (
                db.query(func.count(Lead.id))
                .filter(Lead.tenant_id == campaign.tenant_id, Lead.campaign_id == campaign.id)
                .scalar()
                or 0
            )
    skipped_dial = max(0, int(assigned) - callable_count)
    payload = CampaignResponse.model_validate(campaign).model_dump()
    payload.update(
        {
            "leads_assigned": int(assigned),
            "leads_callable": callable_count,
            "leads_skipped_dial": skipped_dial if assigned else int(stats["leads_skipped_dial"]),
            "lead_status_breakdown": stats["lead_status_breakdown"] or None,
            "total_leads": callable_count if assigned else int(campaign.total_leads or 0),
        }
    )
    return CampaignResponse(**payload)


def _validate_campaign_catalog(
    db: Session,
    tenant_id: UUID,
    product_project_id: UUID | None,
    catalog_document_id: UUID | None,
) -> None:
    if catalog_document_id and not product_project_id:
        raise HTTPException(
            status_code=400,
            detail="Select a product catalog before choosing a catalog document",
        )
    if product_project_id:
        from app.models.product_project import ProductProject

        catalog = (
            db.query(ProductProject)
            .filter(ProductProject.id == product_project_id, ProductProject.tenant_id == tenant_id)
            .first()
        )
        if not catalog:
            raise HTTPException(status_code=400, detail="Invalid product catalog for this tenant")
    if catalog_document_id:
        from app.models.document import Document

        doc = (
            db.query(Document)
            .filter(
                Document.id == catalog_document_id,
                Document.tenant_id == tenant_id,
                Document.knowledge_base_type == "ecommerce",
            )
            .first()
        )
        if not doc:
            raise HTTPException(status_code=400, detail="Invalid catalog knowledge document")
        if product_project_id and doc.product_project_id and doc.product_project_id != product_project_id:
            raise HTTPException(
                status_code=400,
                detail="Catalog document must belong to the selected product catalog",
            )


def _validate_campaign_document(db: Session, tenant_id: UUID, document_id: UUID | None) -> None:
    if not document_id:
        return
    from app.models.document import Document
    from sqlalchemy import or_

    doc = (
        db.query(Document)
        .filter(
            Document.id == document_id,
            Document.tenant_id == tenant_id,
            or_(Document.knowledge_base_type == "calling", Document.knowledge_base_type.is_(None)),
        )
        .first()
    )
    if not doc:
        raise HTTPException(
            status_code=400,
            detail="Invalid knowledge document for calling campaigns",
        )


@router.get("", response_model=CampaignListResponse)
def list_campaigns(
    status_filter: Optional[str] = Query(None, alias="status"),
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """List all campaigns for the current tenant."""
    query = db.query(Campaign).filter(Campaign.tenant_id == tenant_id)
    if status_filter:
        query = query.filter(Campaign.status == status_filter)

    campaigns = query.order_by(Campaign.created_at.desc()).all()
    return CampaignListResponse(
        campaigns=[_campaign_response(c, db) for c in campaigns],
        total=len(campaigns),
    )


@router.post("", response_model=CampaignResponse, status_code=status.HTTP_201_CREATED)
def create_campaign(
    campaign_data: CampaignCreate,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Create a new campaign."""
    from app.services.feature_usage_registry import FeatureUsageRegistry

    reg = FeatureUsageRegistry(db)
    allowed, err_msg, cur, lim = reg.check_allowed(tenant_id, "campaigns")
    if not allowed:
        raise HTTPException(
            status_code=402,
            detail={
                "error": err_msg,
                "feature": "campaigns",
                "current_usage": cur,
                "limit": lim,
                "upgrade_url": "/billing",
            },
        )

    payload = campaign_data.model_dump()
    _validate_campaign_document(db, tenant_id, payload.get("knowledge_document_id"))
    _validate_campaign_catalog(
        db,
        tenant_id,
        payload.get("product_project_id"),
        payload.get("catalog_knowledge_document_id"),
    )
    campaign = Campaign(tenant_id=tenant_id, **payload)
    preset = (campaign.agent_voice_preset or "").strip()
    if preset:
        from app.services.chat_orchestrator.channel_constants import (
            VOICE_ONLY_PRESETS,
            preset_allowed_on_channel,
        )

        if preset not in VOICE_ONLY_PRESETS:
            raise HTTPException(
                status_code=400,
                detail=f"agent_voice_preset must be a voice agent: {sorted(VOICE_ONLY_PRESETS)}",
            )
        if not preset_allowed_on_channel(preset, "outbound_voice"):
            raise HTTPException(status_code=400, detail="Invalid agent_voice_preset for voice campaigns")
    db.add(campaign)
    db.commit()
    db.refresh(campaign)
    return _campaign_response(campaign, db)


@router.get("/{campaign_id}", response_model=CampaignResponse)
def get_campaign(
    campaign_id: UUID,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Get a single campaign by ID."""
    campaign = db.query(Campaign).filter(
        Campaign.id == campaign_id, Campaign.tenant_id == tenant_id
    ).first()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")
    return _campaign_response(campaign, db)


ACTIVE_CALL_STATUSES = ("initiated", "ringing", "in_progress")


@router.get("/{campaign_id}/activity", response_model=CampaignActivityResponse)
def get_campaign_activity(
    campaign_id: UUID,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Leads in the campaign, latest call per lead, and ongoing calls."""
    campaign = db.query(Campaign).filter(
        Campaign.id == campaign_id, Campaign.tenant_id == tenant_id
    ).first()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")

    active_rows = (
        db.query(Call, Lead)
        .outerjoin(Lead, Call.lead_id == Lead.id)
        .filter(
            Call.tenant_id == tenant_id,
            Call.campaign_id == campaign_id,
            Call.status.in_(ACTIVE_CALL_STATUSES),
        )
        .order_by(Call.created_at.desc())
        .limit(50)
        .all()
    )
    active_calls = [
        CampaignActiveCallRow(
            call_id=c.id,
            status=c.status,
            lead_id=c.lead_id,
            lead_name=lead.name if lead else None,
            lead_phone=lead.phone if lead else None,
            started_at=c.started_at,
            created_at=c.created_at,
        )
        for c, lead in active_rows
    ]
    live_lead_ids = {c.lead_id for c, _ in active_rows if c.lead_id}

    from app.services.campaign_lead_membership import campaign_leads_query

    from app.utils.campaign_lead_compat import campaign_leads_table_exists

    membership_by_lead = {}
    if campaign_leads_table_exists(db):
        from app.models.campaign_lead import CampaignLead

        for m in (
            db.query(CampaignLead)
            .filter(CampaignLead.campaign_id == campaign_id, CampaignLead.tenant_id == tenant_id)
            .all()
        ):
            membership_by_lead[m.lead_id] = m

    leads = (
        campaign_leads_query(db, campaign_id, tenant_id)
        .limit(200)
        .all()
    )
    if not leads:
        leads = (
            db.query(Lead)
            .filter(Lead.tenant_id == tenant_id, Lead.campaign_id == campaign_id)
            .limit(200)
            .all()
        )
    campaign_calls = (
        db.query(Call)
        .filter(Call.tenant_id == tenant_id, Call.campaign_id == campaign_id)
        .order_by(Call.created_at.desc())
        .all()
    )
    latest_by_lead: dict = {}
    for call in campaign_calls:
        if call.lead_id and call.lead_id not in latest_by_lead:
            latest_by_lead[call.lead_id] = call

    def _member_sort_key(lead):
        m = membership_by_lead.get(lead.id)
        last = (m.last_called_at if m else None) or lead.last_called_at
        return (last is None, -(last.timestamp() if last else 0), lead.created_at or datetime.utcnow())

    leads = sorted(leads, key=_member_sort_key)

    lead_rows = []
    for lead in leads:
        latest = latest_by_lead.get(lead.id)
        m = membership_by_lead.get(lead.id)
        lead_rows.append(
            CampaignLeadActivityRow(
                lead_id=lead.id,
                name=lead.name,
                phone=lead.phone,
                lead_status=(m.status if m else lead.status) or "new",
                call_attempts=int((m.call_attempts if m else lead.call_attempts) or 0),
                last_called_at=(m.last_called_at if m else lead.last_called_at),
                latest_call_id=latest.id if latest else None,
                latest_call_status=latest.status if latest else None,
                latest_call_at=latest.created_at if latest else None,
                is_live=lead.id in live_lead_ids,
                skip_reason=m.skip_reason if m else None,
                notes=m.notes if m else None,
            )
        )

    from app.utils.campaign_lead_rules import compute_campaign_lead_stats

    stats = compute_campaign_lead_stats(db, tenant_id, campaign_id, campaign.campaign_type)
    callable_count = int(stats["leads_callable"])
    assigned = int(stats["leads_assigned"])
    if assigned <= 0 and lead_rows:
        assigned = len(lead_rows)
    skipped_dial = max(int(stats["leads_skipped_dial"]), max(0, assigned - callable_count))

    return CampaignActivityResponse(
        campaign_id=campaign.id,
        campaign_status=campaign.status,
        total_leads=callable_count,
        leads_assigned=assigned,
        leads_callable=callable_count,
        leads_skipped_dial=skipped_dial,
        lead_status_breakdown=stats["lead_status_breakdown"] or None,
        completed_calls=int(campaign.completed_calls or 0),
        active_calls=active_calls,
        leads=lead_rows,
    )


@router.put("/{campaign_id}", response_model=CampaignResponse)
def update_campaign(
    campaign_id: UUID,
    update_data: CampaignUpdate,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Update a campaign."""
    campaign = db.query(Campaign).filter(
        Campaign.id == campaign_id, Campaign.tenant_id == tenant_id
    ).first()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")

    update_dict = update_data.model_dump(exclude_unset=True)
    if "knowledge_document_id" in update_dict:
        _validate_campaign_document(db, tenant_id, update_dict.get("knowledge_document_id"))
    if "product_project_id" in update_dict or "catalog_knowledge_document_id" in update_dict:
        proj = update_dict.get("product_project_id", campaign.product_project_id)
        cat_doc = update_dict.get("catalog_knowledge_document_id", campaign.catalog_knowledge_document_id)
        _validate_campaign_catalog(db, tenant_id, proj, cat_doc)
    preset = (update_dict.get("agent_voice_preset") or "").strip()
    if preset:
        from app.services.chat_orchestrator.channel_constants import (
            VOICE_ONLY_PRESETS,
            preset_allowed_on_channel,
        )

        if preset not in VOICE_ONLY_PRESETS:
            raise HTTPException(
                status_code=400,
                detail=f"agent_voice_preset must be a voice agent: {sorted(VOICE_ONLY_PRESETS)}",
            )
        if not preset_allowed_on_channel(preset, "outbound_voice"):
            raise HTTPException(status_code=400, detail="Invalid agent_voice_preset for voice campaigns")

    for key, value in update_dict.items():
        setattr(campaign, key, value)

    db.commit()
    db.refresh(campaign)
    return _campaign_response(campaign, db)


@router.post("/{campaign_id}/start", response_model=CampaignResponse)
async def start_campaign(
    campaign_id: UUID,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Start a campaign - begins making calls."""
    from app.services.usage_service import UsageService
    usage_service = UsageService(db)
    allowed, error_msg, current, limit = usage_service.check_call_limit(tenant_id)

    if not allowed:
        from app.models.tenant import Tenant
        from app.utils.feature_limit_http import feature_limit_http_402

        tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
        raise feature_limit_http_402(
            "outbound_calling",
            error_msg or "Plan limit reached",
            current,
            limit,
            tenant=tenant,
        )

    campaign = db.query(Campaign).filter(
        Campaign.id == campaign_id, Campaign.tenant_id == tenant_id
    ).first()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")

    if campaign.status not in ("draft", "paused", "completed"):
        raise HTTPException(status_code=400, detail=f"Cannot start campaign with status: {campaign.status}")

    if campaign.list_id:
        from app.services.campaign_engine import sync_campaign_leads_from_list

        sync_campaign_leads_from_list(db, campaign)
        db.commit()
        db.refresh(campaign)

    from app.services.campaign_membership_state import prepare_memberships_for_start

    prepare_memberships_for_start(db, campaign)
    db.commit()
    db.refresh(campaign)

    from app.utils.campaign_lead_rules import compute_campaign_lead_stats

    stats = compute_campaign_lead_stats(db, tenant_id, campaign_id, campaign.campaign_type)
    assigned_total = int(stats["leads_assigned"])
    assigned = int(stats["leads_callable"])
    if assigned == 0:
        if assigned_total > 0:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"{assigned_total} leads are on this campaign, but none are eligible to dial "
                    f"(already contacted, interested, or opted out). Assign more leads from Lists, "
                    f"or start a follow-up campaign for people you already spoke with."
                ),
            )
        raise HTTPException(
            status_code=400,
            detail="No leads assigned. Open Lists, assign a list to this campaign, then Start / Run again.",
        )

    campaign.status = "active"
    campaign.is_active = True
    campaign.total_leads = assigned
    campaign.started_at = campaign.started_at or datetime.utcnow()
    campaign.completed_at = None
    db.commit()
    db.refresh(campaign)

    # Prefer Celery when workers are running; otherwise dial from this API process.
    from app.utils.celery_runtime import campaign_should_use_celery

    campaign_id_str = str(campaign.id)
    tenant_id_str = str(tenant_id)
    if campaign_should_use_celery():
        try:
            from app.workers.call_worker import run_campaign_task

            run_campaign_task.delay(campaign_id_str, tenant_id_str)
            logger.info("Campaign %s queued to Celery (run_campaign)", campaign.id)
        except Exception as e:
            logger.warning(
                "Could not queue campaign %s (%s); running in-process", campaign.id, e
            )
            asyncio.create_task(_run_campaign_background(campaign_id_str, tenant_id_str))
    else:
        logger.warning(
            "No Celery workers detected for campaign %s; running dialer in-process. "
            "For production, start: docker compose up -d celery_worker",
            campaign.id,
        )
        asyncio.create_task(_run_campaign_background(campaign_id_str, tenant_id_str))

    return _campaign_response(campaign, db)


async def _run_campaign_background(campaign_id: str, tenant_id: str):
    """Fallback campaign loop for deployments without a Celery worker."""
    from app.services.calling_service import CallingService
    from app.services.campaign_engine import CampaignEngine, REQUEUE_COUNTDOWN_SEC
    from app.services.campaign_membership_state import apply_membership_dial_start
    from app.services.usage_service import UsageService
    from app.utils.follow_up_call_metering import call_qualifies_as_follow_up

    db = SessionLocal()
    try:
        engine = CampaignEngine(db)
        svc = CallingService()
        usage_service = UsageService(db)

        while True:
            campaign = db.query(Campaign).filter(Campaign.id == campaign_id).first()
            if not campaign or not campaign.is_active:
                logger.info(f"Campaign {campaign_id} paused/stopped")
                break

            work_items, has_more, completed = engine.run_campaign_chunk(campaign_id, tenant_id)
            if completed and not work_items:
                break

            if not work_items:
                if not has_more:
                    break
                await asyncio.sleep(REQUEUE_COUNTDOWN_SEC)
                continue

            for i, (call_id, tid, lead_id, _delay) in enumerate(work_items):
                db.refresh(campaign)
                if not campaign.is_active:
                    break
                if i:
                    cpm = max(1, min(campaign.calls_per_minute or 2, 60))
                    await asyncio.sleep(60.0 / cpm)
                call = db.query(Call).filter(Call.id == call_id).first()
                lead = db.query(Lead).filter(Lead.id == lead_id).first()
                if not call or not lead:
                    continue
                try:
                    if call_qualifies_as_follow_up(call, db):
                        fu_allowed, fu_msg, _, _ = usage_service.check_follow_up_call_limit(tenant_id)
                        if not fu_allowed:
                            logger.warning("Campaign %s: follow-up call limit: %s", campaign_id, fu_msg)
                            call.status = "failed"
                            db.commit()
                            return
                    ob_allowed, ob_msg, _, _ = usage_service.check_call_limit(tenant_id)
                    if not ob_allowed:
                        logger.warning("Campaign %s: outbound call limit: %s", campaign_id, ob_msg)
                        call.status = "failed"
                        db.commit()
                        return

                    twilio_result = await svc.create_outbound_call(
                        tenant_id=str(tenant_id),
                        lead_phone=lead.phone,
                        lead_name=lead.name,
                        call_id=str(call.id),
                        db=db,
                    )
                    call.vapi_call_id = twilio_result.get("id")
                    call.status = "ringing"
                    apply_membership_dial_start(db, campaign.id, lead)
                    campaign.completed_calls = (campaign.completed_calls or 0) + 1
                    db.commit()
                    try:
                        usage_service.increment_calls(campaign.tenant_id)
                        usage_service.record_follow_up_call_placed(campaign.tenant_id, call)
                    except Exception as _ue:
                        logger.warning("Campaign %s: failed to increment call usage: %s", campaign_id, _ue)
                    logger.info("Campaign %s: called %s (%s)", campaign_id, lead.name, lead.phone)
                except Exception as e:
                    logger.error("Campaign %s: failed to call %s: %s", campaign_id, lead.name, e)
                    call.status = "failed"
                    db.commit()
                    await asyncio.sleep(5)

            if not has_more:
                break

    except Exception as e:
        logger.error(f"Campaign {campaign_id} background task error: {e}", exc_info=True)
    finally:
        db.close()


@router.post("/{campaign_id}/pause", response_model=CampaignResponse)
def pause_campaign(
    campaign_id: UUID,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Pause a running campaign."""
    campaign = db.query(Campaign).filter(
        Campaign.id == campaign_id, Campaign.tenant_id == tenant_id
    ).first()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")

    if campaign.status != "active":
        raise HTTPException(status_code=400, detail="Campaign is not active")

    campaign.status = "paused"
    campaign.is_active = False
    db.commit()
    db.refresh(campaign)
    return _campaign_response(campaign, db)


@router.delete("/{campaign_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_campaign(
    campaign_id: UUID,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Delete a campaign."""
    campaign = db.query(Campaign).filter(
        Campaign.id == campaign_id, Campaign.tenant_id == tenant_id
    ).first()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")
    if campaign.status == "active":
        raise HTTPException(status_code=400, detail="Cannot delete an active campaign. Pause it first.")
    db.delete(campaign)
    db.commit()
