import asyncio
import logging
from typing import Optional
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, status, BackgroundTasks
from sqlalchemy.orm import Session
from datetime import datetime

from app.database import get_db, SessionLocal
from app.models.campaign import Campaign
from app.models.lead import Lead
from app.models.call import Call
from app.models.user import User
from app.schemas.campaign import CampaignCreate, CampaignUpdate, CampaignResponse, CampaignListResponse
from app.utils.auth_utils import get_current_user
from app.utils.tenant_context import get_current_tenant_id
from app.services.usage_service import UsageService

router = APIRouter()
logger = logging.getLogger(__name__)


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
        campaigns=[CampaignResponse.model_validate(c) for c in campaigns],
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
    return CampaignResponse.model_validate(campaign)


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
    return CampaignResponse.model_validate(campaign)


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
    return CampaignResponse.model_validate(campaign)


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

    if campaign.status not in ("draft", "paused"):
        raise HTTPException(status_code=400, detail=f"Cannot start campaign with status: {campaign.status}")

    if campaign.list_id:
        from app.services.campaign_engine import sync_campaign_leads_from_list

        sync_campaign_leads_from_list(db, campaign)
        db.commit()
        db.refresh(campaign)

    # Count assigned leads
    assigned = db.query(Lead).filter(
        Lead.campaign_id == campaign_id,
        Lead.status.in_(["new", "queued", "no_answer"]),
    ).count()
    if assigned == 0:
        raise HTTPException(status_code=400, detail="No leads assigned to this campaign. Assign leads first.")

    campaign.status = "active"
    campaign.is_active = True
    campaign.total_leads = assigned
    campaign.started_at = campaign.started_at or datetime.utcnow()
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

    return CampaignResponse.model_validate(campaign)


async def _run_campaign_background(campaign_id: str, tenant_id: str):
    """Fallback campaign loop for deployments without a Celery worker."""
    from app.services.calling_service import CallingService

    db = SessionLocal()
    try:
        campaign = db.query(Campaign).filter(Campaign.id == campaign_id).first()
        if not campaign or not campaign.is_active:
            return

        svc = CallingService()
        cpm = max(1, min(campaign.calls_per_minute or 2, 60))
        interval_sec = 60.0 / cpm

        while True:
            db.refresh(campaign)
            if not campaign.is_active:
                logger.info(f"Campaign {campaign_id} paused/stopped")
                break

            from sqlalchemy import func as sa_func

            # Subquery: count calls made to each lead in THIS campaign
            campaign_attempts = (
                db.query(Call.lead_id, sa_func.count(Call.id).label("camp_attempts"))
                .filter(Call.campaign_id == campaign.id)
                .group_by(Call.lead_id)
                .subquery()
            )

            eligible = (
                db.query(Lead)
                .outerjoin(campaign_attempts, Lead.id == campaign_attempts.c.lead_id)
                .filter(
                    Lead.campaign_id == campaign.id,
                    Lead.status.in_(["new", "queued", "no_answer"]),
                    sa_func.coalesce(campaign_attempts.c.camp_attempts, 0) < campaign.max_retries,
                )
                .order_by(sa_func.coalesce(campaign_attempts.c.camp_attempts, 0).asc(), Lead.created_at.asc())
                .first()
            )

            if not eligible:
                logger.info(f"Campaign {campaign_id} completed - no more leads")
                campaign.status = "completed"
                campaign.is_active = False
                campaign.completed_at = datetime.utcnow()
                db.commit()
                break

            lead = eligible

            # Daily cap check
            today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
            today_calls = db.query(Call).filter(
                Call.campaign_id == campaign.id,
                Call.created_at >= today_start,
            ).count()
            if today_calls >= (campaign.max_calls_per_day or 999999):
                logger.info(f"Campaign {campaign_id} hit daily cap ({today_calls})")
                break

            try:
                from app.utils.follow_up_call_metering import (
                    default_call_type_for_campaign,
                    is_follow_up_call_request,
                )
                from app.services.usage_service import UsageService

                usage_service = UsageService(db)
                call_type = default_call_type_for_campaign(campaign)
                if is_follow_up_call_request(call_type, campaign.id, db, campaign.tenant_id):
                    fu_allowed, fu_msg, _, _ = usage_service.check_follow_up_call_limit(campaign.tenant_id)
                    if not fu_allowed:
                        logger.warning("Campaign %s: follow-up call limit reached: %s", campaign_id, fu_msg)
                        break
                ob_allowed, ob_msg, _, _ = usage_service.check_call_limit(campaign.tenant_id)
                if not ob_allowed:
                    logger.warning("Campaign %s: outbound call limit reached: %s", campaign_id, ob_msg)
                    break

                call = Call(
                    tenant_id=campaign.tenant_id,
                    campaign_id=campaign.id,
                    lead_id=lead.id,
                    call_type=call_type,
                    status="initiated",
                )
                db.add(call)
                db.commit()
                db.refresh(call)

                twilio_result = await svc.create_outbound_call(
                    tenant_id=str(tenant_id),
                    lead_phone=lead.phone,
                    lead_name=lead.name,
                    call_id=str(call.id),
                    db=db,
                )

                call.vapi_call_id = twilio_result.get("id")
                call.status = "ringing"
                lead.status = "calling"
                lead.call_attempts = (lead.call_attempts or 0) + 1
                lead.last_called_at = datetime.utcnow()
                campaign.completed_calls = (campaign.completed_calls or 0) + 1
                db.commit()

                try:
                    usage_service.increment_calls(campaign.tenant_id)
                    usage_service.record_follow_up_call_placed(campaign.tenant_id, call)
                except Exception as _ue:
                    logger.warning("Campaign %s: failed to increment call usage: %s", campaign_id, _ue)

                logger.info(f"Campaign {campaign_id}: called {lead.name} ({lead.phone})")

                # Wait between calls based on calls_per_minute
                await asyncio.sleep(interval_sec)

            except Exception as e:
                logger.error(f"Campaign {campaign_id}: failed to call {lead.name}: {e}")
                if call:
                    call.status = "failed"
                    db.commit()
                await asyncio.sleep(5)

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
    return CampaignResponse.model_validate(campaign)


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
