"""WhatsApp Business API endpoints for tenants."""
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.tenant import Tenant
from app.utils.auth_utils import get_current_user

logger = logging.getLogger(__name__)

router = APIRouter()


class WhatsAppSendRequest(BaseModel):
    to: str
    message: str


class WhatsAppConfigUpdate(BaseModel):
    whatsapp_phone_number_id: Optional[str] = None
    whatsapp_access_token: Optional[str] = None
    whatsapp_business_account_id: Optional[str] = None
    whatsapp_enabled: Optional[bool] = None


@router.get("/status")
def whatsapp_status(
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    return {
        "enabled": bool(tenant.whatsapp_enabled),
        "configured": bool(tenant.whatsapp_phone_number_id and tenant.whatsapp_access_token_encrypted),
        "phone_number_id": tenant.whatsapp_phone_number_id or "",
        "business_account_id": tenant.whatsapp_business_account_id or "",
    }


@router.put("/config")
def update_whatsapp_config(
    body: WhatsAppConfigUpdate,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    if body.whatsapp_phone_number_id is not None:
        tenant.whatsapp_phone_number_id = body.whatsapp_phone_number_id
    if body.whatsapp_access_token is not None:
        tenant.whatsapp_access_token_encrypted = body.whatsapp_access_token
    if body.whatsapp_business_account_id is not None:
        tenant.whatsapp_business_account_id = body.whatsapp_business_account_id
    if body.whatsapp_enabled is not None:
        tenant.whatsapp_enabled = body.whatsapp_enabled

    db.commit()
    return {"status": "updated"}


@router.post("/send")
async def send_whatsapp_message(
    body: WhatsAppSendRequest,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    if not tenant.whatsapp_enabled:
        raise HTTPException(status_code=400, detail="WhatsApp is not enabled")
    if not tenant.whatsapp_phone_number_id or not tenant.whatsapp_access_token_encrypted:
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
        wa = WhatsAppService(
            phone_number_id=tenant.whatsapp_phone_number_id,
            access_token=tenant.whatsapp_access_token_encrypted,
        )
        result = await wa.send_text_message(to=body.to, message=body.message)
        try:
            from app.services.usage_service import UsageService
            UsageService(db).increment_feature_usage_json(current_user.tenant_id, "whatsapp", 1)
        except Exception as _ue:
            logger.warning("whatsapp send: failed to increment usage: %s", _ue)
        return {"status": "sent", "result": result}
    except Exception as e:
        logger.error(f"WhatsApp send failed: {e}", exc_info=True)
        raise HTTPException(status_code=502, detail="Failed to send WhatsApp message")


@router.post("/webhook")
async def whatsapp_webhook(request: Request):
    """Receive inbound WhatsApp messages (Meta webhook verification + message handling)."""
    if request.method == "GET" or request.query_params.get("hub.mode"):
        mode = request.query_params.get("hub.mode")
        token = request.query_params.get("hub.verify_token")
        challenge = request.query_params.get("hub.challenge")
        if mode == "subscribe" and challenge:
            return int(challenge)
        raise HTTPException(status_code=403, detail="Verification failed")

    try:
        payload = await request.json()
        logger.info(f"WhatsApp webhook received: {payload}")
        return {"status": "received"}
    except Exception as e:
        logger.error(f"WhatsApp webhook error: {e}", exc_info=True)
        return {"status": "error"}


@router.get("/webhook")
async def whatsapp_webhook_verify(request: Request):
    """Meta webhook verification endpoint."""
    mode = request.query_params.get("hub.mode")
    challenge = request.query_params.get("hub.challenge")
    if mode == "subscribe" and challenge:
        return int(challenge)
    raise HTTPException(status_code=403, detail="Verification failed")


@router.post("/test")
async def test_whatsapp_connection(
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Test WhatsApp API connection."""
    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    if not tenant.whatsapp_phone_number_id or not tenant.whatsapp_access_token_encrypted:
        raise HTTPException(status_code=400, detail="WhatsApp credentials not configured")

    try:
        import httpx
        url = f"https://graph.facebook.com/v18.0/{tenant.whatsapp_phone_number_id}"
        headers = {"Authorization": f"Bearer {tenant.whatsapp_access_token_encrypted}"}
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(url, headers=headers)
            if resp.status_code == 200:
                data = resp.json()
                return {
                    "status": "connected",
                    "phone_number": data.get("display_phone_number", ""),
                    "quality_rating": data.get("quality_rating", ""),
                    "verified_name": data.get("verified_name", ""),
                }
            else:
                return {"status": "error", "detail": resp.text}
    except Exception as e:
        logger.error(f"WhatsApp test failed: {e}")
        return {"status": "error", "detail": str(e)}
