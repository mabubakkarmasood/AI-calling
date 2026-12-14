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
    action: str = "ai_route"  # ai_route | live_agent


class InboundConfigUpdate(BaseModel):
    inbound_enabled: Optional[bool] = None
    inbound_mode: Optional[str] = None
    inbound_greeting: Optional[str] = None
    inbound_prompt: Optional[str] = None
    inbound_ivr_options: Optional[List[IVROption]] = None
    inbound_after_hours_message: Optional[str] = None
    inbound_live_transfer_enabled: Optional[bool] = None
    inbound_live_transfer_number: Optional[str] = None
    inbound_live_transfer_label: Optional[str] = None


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
        "inbound_live_transfer_enabled": getattr(tenant, "inbound_live_transfer_enabled", False),
        "inbound_live_transfer_number": getattr(tenant, "inbound_live_transfer_number", None),
        "inbound_live_transfer_label": getattr(tenant, "inbound_live_transfer_label", None),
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
        normalized = []
        for opt in data.inbound_ivr_options:
            row = opt.dict()
            action = (row.get("action") or "ai_route").strip().lower()
            if action not in ("ai_route", "live_agent"):
                raise HTTPException(status_code=400, detail="IVR action must be ai_route or live_agent")
            row["action"] = action
            if action == "live_agent":
                row["prompt_type"] = row.get("prompt_type") or "general"
            normalized.append(row)
        tenant.inbound_ivr_options = normalized
    if data.inbound_after_hours_message is not None:
        tenant.inbound_after_hours_message = data.inbound_after_hours_message
    explicit_inbound_toggle = data.inbound_enabled is not None
    if data.inbound_live_transfer_enabled is not None:
        tenant.inbound_live_transfer_enabled = data.inbound_live_transfer_enabled
    if data.inbound_live_transfer_number is not None:
        raw = (data.inbound_live_transfer_number or "").strip()
        if raw:
            from app.utils.phone import normalize_phone_e164

            norm = normalize_phone_e164(raw)
            if not norm:
                raise HTTPException(status_code=400, detail="Invalid live transfer phone number")
            tenant.inbound_live_transfer_number = norm
        else:
            tenant.inbound_live_transfer_number = None
    if data.inbound_live_transfer_label is not None:
        label = (data.inbound_live_transfer_label or "").strip()
        tenant.inbound_live_transfer_label = label or None

    if tenant.inbound_live_transfer_enabled and not (tenant.inbound_live_transfer_number or "").strip():
        raise HTTPException(
            status_code=400,
            detail="Live transfer number is required when hot transfer is enabled",
        )

    # Turn on inbound when the tenant configures routing (unless they explicitly disabled).
    if not explicit_inbound_toggle and not tenant.inbound_enabled:
        configured = (
            tenant.inbound_mode == "ivr"
            and bool(tenant.inbound_ivr_options)
        ) or bool((tenant.inbound_greeting or "").strip()) or bool((tenant.inbound_prompt or "").strip())
        if configured or tenant.inbound_live_transfer_enabled:
            tenant.inbound_enabled = True

    db.commit()
    db.refresh(tenant)

    return {
        "message": "Inbound config updated",
        "inbound_enabled": tenant.inbound_enabled,
        "inbound_mode": tenant.inbound_mode,
    }
