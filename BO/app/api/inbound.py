"""
Tenant-facing API for inbound calling configuration.
"""
from typing import Optional, List
from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.utils.auth_utils import get_current_user
from app.models.tenant import Tenant

router = APIRouter()


class IVROption(BaseModel):
    digit: str
    label: str
    prompt_type: str = "general"


class InboundConfigUpdate(BaseModel):
    inbound_enabled: Optional[bool] = None
    inbound_mode: Optional[str] = None
    inbound_greeting: Optional[str] = None
    inbound_prompt: Optional[str] = None
    inbound_ivr_options: Optional[List[IVROption]] = None
    inbound_after_hours_message: Optional[str] = None


@router.get("/config")
async def get_inbound_config(user=Depends(get_current_user), db: Session = Depends(get_db)):
    tenant = db.query(Tenant).filter(Tenant.id == user.tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    return {
        "inbound_enabled": getattr(tenant, "inbound_enabled", False),
        "inbound_mode": getattr(tenant, "inbound_mode", "straight_ai"),
        "inbound_greeting": getattr(tenant, "inbound_greeting", None),
        "inbound_prompt": getattr(tenant, "inbound_prompt", None),
        "inbound_ivr_options": getattr(tenant, "inbound_ivr_options", None),
        "inbound_after_hours_message": getattr(tenant, "inbound_after_hours_message", None),
        "phone_number": tenant.outbound_phone_number,
    }


@router.put("/config")
async def update_inbound_config(
    data: InboundConfigUpdate,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tenant = db.query(Tenant).filter(Tenant.id == user.tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    if data.inbound_enabled is not None:
        tenant.inbound_enabled = data.inbound_enabled
    if data.inbound_mode is not None:
        if data.inbound_mode not in ("straight_ai", "ivr"):
            raise HTTPException(status_code=400, detail="inbound_mode must be 'straight_ai' or 'ivr'")
        tenant.inbound_mode = data.inbound_mode
    if data.inbound_greeting is not None:
        tenant.inbound_greeting = data.inbound_greeting
    if data.inbound_prompt is not None:
        tenant.inbound_prompt = data.inbound_prompt
    if data.inbound_ivr_options is not None:
        tenant.inbound_ivr_options = [opt.dict() for opt in data.inbound_ivr_options]
    if data.inbound_after_hours_message is not None:
        tenant.inbound_after_hours_message = data.inbound_after_hours_message

    db.commit()
    db.refresh(tenant)

    return {
        "message": "Inbound config updated",
        "inbound_enabled": tenant.inbound_enabled,
        "inbound_mode": tenant.inbound_mode,
    }
