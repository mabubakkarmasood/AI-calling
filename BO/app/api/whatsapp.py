"""WhatsApp Business API endpoints - tenant-level or per chat project."""
import asyncio
import hashlib
import hmac
import json
import logging
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import SessionLocal, get_db
from app.models.chat_project import ChatProject
from app.models.tenant import Tenant
from app.services.whatsapp_inbound_service import process_inbound_message
from app.services.whatsapp_template_utils import (
    normalize_welcome_template_language,
    resolve_welcome_template,
)
from app.services.whatsapp_webhook_parser import extract_inbound_messages
from app.utils.auth_utils import get_current_user

logger = logging.getLogger(__name__)
settings = get_settings()
router = APIRouter()
# Public Meta webhook routes - must NOT require auth (registered separately in api/__init__.py)
webhook_router = APIRouter()


class WhatsAppSendRequest(BaseModel):
    to: str
    message: str
    chat_project_id: Optional[str] = None


class WhatsAppConfigUpdate(BaseModel):
    whatsapp_phone_number_id: Optional[str] = None
    whatsapp_access_token: Optional[str] = None
    whatsapp_business_account_id: Optional[str] = None
    whatsapp_enabled: Optional[bool] = None
    whatsapp_welcome_template_name: Optional[str] = None
    whatsapp_welcome_template_language: Optional[str] = None
    chat_project_id: Optional[str] = None


def _resolve_whatsapp_target(
    db: Session, tenant_id: UUID, chat_project_id: Optional[str]
) -> tuple[ChatProject | Tenant, bool]:
    """Return (model, is_project)."""
    if chat_project_id:
        try:
            cpid = UUID(chat_project_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid chat_project_id")
        project = (
            db.query(ChatProject)
            .filter(ChatProject.id == cpid, ChatProject.tenant_id == tenant_id)
            .first()
        )
        if not project:
            raise HTTPException(status_code=404, detail="Chat project not found")
        return project, True
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    return tenant, False


def _status_payload(model, is_project: bool) -> dict:
    effective_name, effective_lang = resolve_welcome_template(model, settings)
    stored_name = (getattr(model, "whatsapp_welcome_template_name", None) or "").strip()
    stored_lang = (getattr(model, "whatsapp_welcome_template_language", None) or "").strip()
    base = {
        "enabled": bool(model.whatsapp_enabled),
        "configured": bool(model.whatsapp_phone_number_id and model.whatsapp_access_token_encrypted),
        "phone_number_id": model.whatsapp_phone_number_id or "",
        "business_account_id": model.whatsapp_business_account_id or "",
        "welcome_template_name": stored_name,
        "welcome_template_language": stored_lang,
        "effective_welcome_template": effective_name,
        "effective_welcome_template_language": effective_lang,
        "platform_default_welcome_template": (settings.WHATSAPP_EMBED_WELCOME_TEMPLATE or "").strip(),
        "platform_default_welcome_template_language": (
            (settings.WHATSAPP_EMBED_WELCOME_TEMPLATE_LANGUAGE or "en").strip() or "en"
        ),
        # Backward-compatible aliases for setup guide / older clients
        "embed_welcome_template": effective_name,
        "embed_welcome_template_language": effective_lang,
        "webhook_verify_token": (settings.WHATSAPP_WEBHOOK_VERIFY_TOKEN or "").strip(),
    }
    if is_project:
        return {**base, "chat_project_id": str(model.id)}
    return {**base, "chat_project_id": None}


def _verify_webhook_token(request: Request) -> bool:
    expected = (getattr(settings, "WHATSAPP_WEBHOOK_VERIFY_TOKEN", None) or "").strip()
    if not expected:
        return True
    token = request.query_params.get("hub.verify_token") or ""
    return token == expected


def _verify_webhook_signature(request: Request, raw_body: bytes) -> bool:
    """Check Meta's X-Hub-Signature-256 HMAC over the raw request body.

    Without WHATSAPP_APP_SECRET no verification is possible, so the request is
    accepted but loudly logged - anyone could otherwise post fake inbound
    messages and drive AI replies at the tenant's expense.
    """
    secret = (getattr(settings, "WHATSAPP_APP_SECRET", None) or "").strip()
    if not secret:
        logger.warning(
            "WHATSAPP_APP_SECRET is not set - inbound WhatsApp webhooks are unverified"
        )
        return True
    header = (request.headers.get("X-Hub-Signature-256") or "").strip()
    if not header.startswith("sha256="):
        logger.warning("Rejecting WhatsApp webhook: missing X-Hub-Signature-256")
        return False
    expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, header[len("sha256=") :]):
        logger.warning("Rejecting WhatsApp webhook: signature mismatch")
        return False
    return True


async def _run_inbound_batch(messages: list[dict[str, str]]) -> None:
    db = SessionLocal()
    try:
        for item in messages:
            await process_inbound_message(
                db,
                item["phone_number_id"],
                item["from"],
                item.get("body") or "",
                message_id=item.get("message_id") or "",
                media_type=item.get("media_type") or "text",
                media_id=item.get("media_id") or "",
            )
    except Exception as e:
        logger.error("WhatsApp inbound batch failed: %s", e, exc_info=True)
        raise
    finally:
        db.close()


def _schedule_inbound_reply(messages: list[dict[str, str]]) -> None:
    async def _runner() -> None:
        try:
            await _run_inbound_batch(messages)
        except Exception as e:
            logger.error("WhatsApp inbound background task failed: %s", e, exc_info=True)

    try:
        loop = asyncio.get_running_loop()
        loop.create_task(_runner())
    except RuntimeError:
        asyncio.run(_runner())


@router.get("/status")
def whatsapp_status(
    chat_project_id: Optional[str] = Query(None),
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    model, is_project = _resolve_whatsapp_target(db, current_user.tenant_id, chat_project_id)
    return _status_payload(model, is_project)


@router.put("/config")
def update_whatsapp_config(
    body: WhatsAppConfigUpdate,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    model, is_project = _resolve_whatsapp_target(db, current_user.tenant_id, body.chat_project_id)

    if body.whatsapp_phone_number_id is not None:
        model.whatsapp_phone_number_id = body.whatsapp_phone_number_id
    if body.whatsapp_access_token is not None:
        model.whatsapp_access_token_encrypted = body.whatsapp_access_token
    if body.whatsapp_business_account_id is not None:
        model.whatsapp_business_account_id = body.whatsapp_business_account_id
    if body.whatsapp_enabled is not None:
        model.whatsapp_enabled = body.whatsapp_enabled
    if body.whatsapp_welcome_template_name is not None:
        model.whatsapp_welcome_template_name = body.whatsapp_welcome_template_name.strip() or None
    if body.whatsapp_welcome_template_language is not None:
        try:
            model.whatsapp_welcome_template_language = normalize_welcome_template_language(
                body.whatsapp_welcome_template_language
            )
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e)) from e

    db.commit()
    return {"status": "updated", "chat_project_id": str(model.id) if is_project else None}


@router.post("/send")
async def send_whatsapp_message(
    body: WhatsAppSendRequest,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    model, is_project = _resolve_whatsapp_target(db, current_user.tenant_id, body.chat_project_id)
    if not model.whatsapp_enabled:
        raise HTTPException(status_code=400, detail="WhatsApp is not enabled")
    if not model.whatsapp_phone_number_id or not model.whatsapp_access_token_encrypted:
        raise HTTPException(status_code=400, detail="WhatsApp is not configured")

    from app.services.feature_usage_registry import FeatureUsageRegistry

    allowed, err_msg, cur, lim = FeatureUsageRegistry(db).check_allowed(current_user.tenant_id, "whatsapp")
    if not allowed:
        raise HTTPException(
            status_code=402,
            detail={
                "error": err_msg,
                "feature": "whatsapp",
                "current_usage": cur,
                "limit": lim,
                "upgrade_url": "/billing",
            },
        )

    try:
        from app.services.whatsapp_service import WhatsAppService
        from app.services.usage_service import UsageService
        from app.services.store_locale import store_country

        tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
        tenant_country = store_country(tenant)
        from app.services.whatsapp_service import normalize_whatsapp_recipient

        to_digits = normalize_whatsapp_recipient(body.to, tenant_country)
        wa = WhatsAppService(
            phone_number_id=model.whatsapp_phone_number_id,
            access_token=model.whatsapp_access_token_encrypted,
            default_country=tenant_country,
        )
        if not to_digits or len(to_digits) < 10:
            raise HTTPException(status_code=400, detail="Enter a valid WhatsApp number with country code.")
        logger.info("WhatsApp outbound send to=%s (normalized from user input)", to_digits)
        result = await wa.send_text_message(to=to_digits, message=body.message)
        try:
            UsageService(db).increment_feature_usage_json(current_user.tenant_id, "whatsapp", 1)
        except Exception as ue:
            logger.warning("whatsapp send: failed to increment usage: %s", ue)
        return {"status": "sent", "result": result, "chat_project_id": str(model.id) if is_project else None}
    except Exception as e:
        logger.error("WhatsApp send failed: %s", e, exc_info=True)
        raise HTTPException(status_code=502, detail="Failed to send WhatsApp message")


@webhook_router.get("/webhook")
async def whatsapp_webhook_verify(request: Request):
    """Meta webhook verification (GET)."""
    mode = request.query_params.get("hub.mode")
    challenge = request.query_params.get("hub.challenge")
    if mode == "subscribe" and challenge:
        if not _verify_webhook_token(request):
            raise HTTPException(status_code=403, detail="Invalid verify token")
        return int(challenge)
    raise HTTPException(status_code=403, detail="Verification failed")


@webhook_router.post("/webhook")
async def whatsapp_webhook(request: Request):
    """Receive inbound WhatsApp messages; AI reply in background."""
    raw_body = await request.body()
    if not _verify_webhook_signature(request, raw_body):
        raise HTTPException(status_code=403, detail="Invalid webhook signature")
    try:
        payload = json.loads(raw_body)
    except Exception as e:
        logger.error("WhatsApp webhook parse error: %s", e)
        return {"status": "error"}

    obj = payload.get("object")
    entry_count = len(payload.get("entry") or [])
    logger.info("WhatsApp webhook POST object=%s entries=%s", obj, entry_count)

    messages = extract_inbound_messages(payload)
    if messages:
        for m in messages:
            logger.info(
                "WhatsApp inbound from=%s phone_number_id=%s media=%s body=%r",
                m["from"],
                m["phone_number_id"],
                m.get("media_type", "text"),
                (m.get("body") or "")[:120],
            )
        _schedule_inbound_reply(messages)
    else:
        # Log statuses / delivery receipts so we can see Meta is reaching us
        for entry in payload.get("entry") or []:
            for change in entry.get("changes") or []:
                value = change.get("value") or {}
                statuses = value.get("statuses") or []
                for st in statuses:
                    err = (st.get("errors") or [{}])[0] if st.get("errors") else {}
                    logger.info(
                        "WhatsApp delivery status recipient=%s status=%s wamid=%s error_code=%s error=%s",
                        st.get("recipient_id", "?"),
                        st.get("status", "?"),
                        st.get("id", "?"),
                        err.get("code", ""),
                        err.get("title") or err.get("message") or "",
                    )
                if not statuses and value.get("messages"):
                    logger.info("WhatsApp webhook messages present but none parsed: %s", value.get("messages"))

    return {"status": "received"}


@router.post("/test")
async def test_whatsapp_connection(
    chat_project_id: Optional[str] = Query(None),
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    model, is_project = _resolve_whatsapp_target(db, current_user.tenant_id, chat_project_id)
    if not model.whatsapp_phone_number_id or not model.whatsapp_access_token_encrypted:
        raise HTTPException(status_code=400, detail="WhatsApp credentials not configured")

    try:
        import httpx

        url = f"https://graph.facebook.com/v18.0/{model.whatsapp_phone_number_id}"
        headers = {"Authorization": f"Bearer {model.whatsapp_access_token_encrypted}"}
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(url, headers=headers)
            if resp.status_code == 200:
                data = resp.json()
                return {
                    "status": "connected",
                    "phone_number": data.get("display_phone_number", ""),
                    "quality_rating": data.get("quality_rating", ""),
                    "verified_name": data.get("verified_name", ""),
                    "chat_project_id": str(model.id) if is_project else None,
                }
            return {"status": "error", "detail": resp.text}
    except Exception as e:
        logger.error("WhatsApp test failed: %s", e)
        return {"status": "error", "detail": str(e)}
