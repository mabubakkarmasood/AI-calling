"""Public website Try Live Demo API - isolated tenant, no auth."""
from __future__ import annotations

import logging
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.embed import EmbedProductItem
from app.database import get_db
from app.models.call import Call
from app.models.lead import Lead
from app.models.tenant import Tenant
from app.services.chat_inbound_handler import process_inbound_chat
from app.services.demo_public_config import (
    AGENT_SLUG_TO_PRESET,
    CHAT_ENABLED_AGENT_SLUGS,
    VOICE_DEMO_AGENT_SLUGS,
    demo_public_enabled,
    demo_tenant_uuid,
    public_config_payload,
    resolve_chat_project,
    resolve_demo_campaign,
)
from app.services.demo_rate_limit import (
    check_demo_call_limits,
    check_demo_chat_ip_limit,
    check_demo_whatsapp_limits,
)
from app.services.demo_whatsapp_public import (
    build_demo_whatsapp_link,
    demo_whatsapp_available,
    start_demo_whatsapp_conversation,
)

logger = logging.getLogger(__name__)

router = APIRouter()


class DemoChatRequest(BaseModel):
    agent_id: str = Field(..., min_length=1, max_length=64)
    message: str = Field(..., min_length=1, max_length=4000)
    session_id: str | None = None


class DemoChatResponse(BaseModel):
    answer: str
    products: list[EmbedProductItem] = []
    session_id: str
    conversation_id: str
    handoff_active: bool = False


def _normalize_demo_email(raw: str | None) -> str | None:
    email = (raw or "").strip().lower()
    if not email:
        return None
    if "@" not in email or len(email) < 5 or len(email) > 255:
        raise HTTPException(status_code=400, detail="Enter a valid email address.")
    return email


class DemoCallRequest(BaseModel):
    agent_id: str = Field(..., min_length=1, max_length=64)
    phone: str = Field(..., min_length=5, max_length=32)
    country_dial_code: str = Field(default="1", max_length=4)
    email: str | None = Field(default=None, max_length=255)


class DemoCallResponse(BaseModel):
    call_id: str
    status: str


class DemoWhatsAppStartRequest(BaseModel):
    agent_id: str = Field(..., min_length=1, max_length=64)
    phone: str = Field(..., min_length=5, max_length=32)
    country_dial_code: str = Field(default="1", max_length=4)


class DemoWhatsAppStartResponse(BaseModel):
    status: str
    agent_id: str
    template_used: bool
    message: str


class DemoCallStatusResponse(BaseModel):
    call_id: str
    status: str


def _client_ip(request: Request) -> str | None:
    return request.headers.get("X-Forwarded-For", "").split(",")[0].strip() or (
        request.client.host if request.client else None
    )


def _require_demo_enabled() -> None:
    if not demo_public_enabled():
        raise HTTPException(
            status_code=503,
            detail="Live demo is not available right now. Please try again later.",
        )


def _load_demo_tenant(db: Session) -> Tenant:
    try:
        tid = demo_tenant_uuid()
    except ValueError:
        raise HTTPException(status_code=503, detail="Live demo is not configured.")
    tenant = db.query(Tenant).filter(Tenant.id == tid).first()
    if not tenant:
        raise HTTPException(status_code=503, detail="Live demo tenant is missing.")
    return tenant


def _normalize_demo_phone(phone: str, country_dial_code: str) -> str:
    from app.utils.phone import normalize_phone_e164

    digits = "".join(c for c in phone if c.isdigit())
    cc = "".join(c for c in country_dial_code if c.isdigit()) or "1"
    if digits.startswith(cc) and len(digits) > len(cc):
        combined = f"+{digits}"
    else:
        combined = f"+{cc}{digits}"
    normalized = normalize_phone_e164(combined, default_country_code=cc)
    if not normalized or len(normalized) < 8:
        raise HTTPException(status_code=400, detail="Enter a valid phone number.")
    return normalized


@router.get("/config")
def demo_config(db: Session = Depends(get_db)):
    """Whether live demo is on and which agents support chat vs voice."""
    payload = public_config_payload()
    payload["whatsapp_enabled"] = demo_whatsapp_available(db)
    return payload


@router.get("/whatsapp-link")
def demo_whatsapp_link(agent_id: str, db: Session = Depends(get_db)):
    """Legacy wa.me deeplink (optional fallback). Prefer POST /whatsapp/start."""
    _require_demo_enabled()
    slug = agent_id.strip()
    if slug not in CHAT_ENABLED_AGENT_SLUGS:
        raise HTTPException(
            status_code=400,
            detail="WhatsApp demo is only available for Customer Support and Ecommerce Order Taker.",
        )
    try:
        data = build_demo_whatsapp_link(db, slug)
    except ValueError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
    return data


@router.post("/whatsapp/start", response_model=DemoWhatsAppStartResponse)
async def demo_whatsapp_start(
    body: DemoWhatsAppStartRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Visitor WhatsApp number -> welcome template on demo tenant (same as embed widget)."""
    _require_demo_enabled()
    agent_slug = body.agent_id.strip()
    if agent_slug not in CHAT_ENABLED_AGENT_SLUGS:
        raise HTTPException(
            status_code=400,
            detail="WhatsApp demo is only available for Customer Support and Ecommerce Order Taker.",
        )
    phone_e164 = _normalize_demo_phone(body.phone, body.country_dial_code)
    allowed, msg = check_demo_whatsapp_limits(_client_ip(request), phone_e164)
    if not allowed:
        raise HTTPException(status_code=429, detail=msg)
    try:
        data = await start_demo_whatsapp_conversation(db, agent_slug, phone_e164)
    except ValueError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
    return DemoWhatsAppStartResponse(**data)


@router.post("/chat", response_model=DemoChatResponse)
def demo_chat(
    body: DemoChatRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    _require_demo_enabled()
    agent_slug = body.agent_id.strip()
    if agent_slug not in CHAT_ENABLED_AGENT_SLUGS:
        raise HTTPException(
            status_code=400,
            detail="Live chat is only available for Customer Support and Ecommerce Order Taker. "
            "Use Call to try other agents.",
        )

    allowed, retry_after = check_demo_chat_ip_limit(_client_ip(request))
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail=f"Too many messages. Please wait {retry_after} seconds and try again.",
        )

    tenant = _load_demo_tenant(db)
    project = resolve_chat_project(db, tenant.id, agent_slug)
    if not project:
        raise HTTPException(
            status_code=503,
            detail="Demo chat is not configured for this agent.",
        )
    if not project.embed_enabled:
        raise HTTPException(status_code=503, detail="Demo chat project is disabled.")

    try:
        reply, conv, handoff = process_inbound_chat(
            db,
            tenant,
            project,
            body.message.strip(),
            channel="embed",
            session_id=body.session_id,
            customer_label="Website demo visitor",
            client_ip=_client_ip(request),
        )
        return DemoChatResponse(
            answer=reply.text,
            products=[EmbedProductItem(**p) for p in (reply.products or [])],
            session_id=conv.session_id or "",
            conversation_id=str(conv.id),
            handoff_active=handoff or conv.status in ("handoff_pending", "human_active"),
        )
    except ValueError as e:
        logger.warning("Demo chat error: %s", e)
        raise HTTPException(status_code=503, detail="Knowledge base is not available. Please try again later.")
    except Exception as e:
        logger.error("Demo chat failed: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail="Could not send your message. Please try again.")


@router.post("/call", response_model=DemoCallResponse)
async def demo_call(
    body: DemoCallRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    _require_demo_enabled()
    agent_slug = body.agent_id.strip()
    if agent_slug not in VOICE_DEMO_AGENT_SLUGS:
        raise HTTPException(status_code=400, detail="Unknown demo agent.")

    phone_e164 = _normalize_demo_phone(body.phone, body.country_dial_code)
    visitor_email = _normalize_demo_email(body.email)
    if not visitor_email:
        raise HTTPException(status_code=400, detail="Enter your email address for the demo call.")
    allowed, msg = check_demo_call_limits(_client_ip(request), phone_e164)
    if not allowed:
        raise HTTPException(status_code=429, detail=msg)

    tenant = _load_demo_tenant(db)
    campaign = resolve_demo_campaign(db, tenant.id, agent_slug)
    if not campaign:
        preset = AGENT_SLUG_TO_PRESET.get(agent_slug, agent_slug)
        raise HTTPException(
            status_code=503,
            detail=f"Demo voice is not configured for this agent ({preset}).",
        )

    lead = (
        db.query(Lead)
        .filter(Lead.tenant_id == tenant.id, Lead.phone == phone_e164)
        .first()
    )
    if not lead:
        lead = Lead(
            tenant_id=tenant.id,
            campaign_id=campaign.id,
            name="Website demo visitor",
            phone=phone_e164,
            email=visitor_email,
            integration_source="website_demo",
            status="new",
            notes="Created by public website Try Live Demo",
        )
        db.add(lead)
        db.flush()
    else:
        lead.campaign_id = campaign.id
        lead.email = visitor_email
        lead.last_called_at = datetime.utcnow()
        if lead.status in ("new", "queued", "no_answer"):
            lead.status = "calling"

    from app.services.campaign_lead_membership import ensure_campaign_lead_link

    ensure_campaign_lead_link(
        db,
        tenant_id=tenant.id,
        campaign_id=campaign.id,
        lead_id=lead.id,
    )

    call = Call(
        tenant_id=tenant.id,
        campaign_id=campaign.id,
        lead_id=lead.id,
        call_type="cold_call",
        status="initiated",
        direction="outbound",
    )
    db.add(call)
    lead.call_attempts = (lead.call_attempts or 0) + 1
    lead.last_called_at = datetime.utcnow()
    if lead.status in ("new", "queued"):
        lead.status = "calling"
    db.commit()
    db.refresh(call)

    from app.services.calling_service import CallingService
    from app.utils.live_call_capacity import LiveCallCapacityExceeded

    try:
        svc = CallingService()
        twilio_call = await svc.create_outbound_call(
            tenant_id=str(tenant.id),
            lead_phone=lead.phone,
            lead_name=lead.name,
            call_id=str(call.id),
            db=db,
        )
        call.vapi_call_id = twilio_call.get("id")
        call.status = "ringing"
        db.commit()
        db.refresh(call)
        try:
            from app.services.usage_service import UsageService

            usage_service = UsageService(db)
            usage_service.increment_calls(tenant.id)
        except Exception as ue:
            logger.warning("demo_call: usage increment skipped: %s", ue)
    except LiveCallCapacityExceeded:
        call.status = "failed"
        db.commit()
        raise HTTPException(
            status_code=503,
            detail="Our demo lines are busy. Please try again in a few minutes.",
        )
    except ValueError as e:
        call.status = "failed"
        db.commit()
        logger.warning("demo_call validation: %s", e)
        raise HTTPException(status_code=503, detail=str(e))
    except Exception as e:
        call.status = "failed"
        db.commit()
        logger.error("demo_call failed: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail="Could not start your demo call. Please try again.")

    return DemoCallResponse(call_id=str(call.id), status=call.status)


@router.get("/call/{call_id}", response_model=DemoCallStatusResponse)
def demo_call_status(
    call_id: str,
    db: Session = Depends(get_db),
):
    _require_demo_enabled()
    try:
        cid = UUID(call_id.strip())
        tid = demo_tenant_uuid()
    except ValueError:
        raise HTTPException(status_code=404, detail="Call not found")

    call = db.query(Call).filter(Call.id == cid, Call.tenant_id == tid).first()
    if not call:
        raise HTTPException(status_code=404, detail="Call not found")
    return DemoCallStatusResponse(call_id=str(call.id), status=call.status or "unknown")
