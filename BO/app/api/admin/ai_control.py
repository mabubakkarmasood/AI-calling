"""Admin AI control panel."""
import logging
from typing import Optional
from uuid import UUID
from datetime import datetime
from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.database import get_db
from app.models.admin_user import AdminUser
from app.models.tenant import Tenant
from app.models.tenant_usage import TenantUsage
from app.models.call import Call
from app.utils.admin_auth import require_permission
from app.utils.audit import log_admin_action

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/usage")
def ai_usage(
    admin: AdminUser = Depends(require_permission("system")),
    db: Session = Depends(get_db),
):
    month_year = datetime.utcnow().strftime("%Y-%m")
    total_tokens = db.query(func.sum(TenantUsage.tokens_used)).filter(
        TenantUsage.month_year == month_year
    ).scalar() or 0

    top_consumers = db.query(
        TenantUsage.tenant_id, TenantUsage.tokens_used
    ).filter(TenantUsage.month_year == month_year).order_by(TenantUsage.tokens_used.desc()).limit(10).all()

    result = []
    for tenant_id, tokens in top_consumers:
        tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
        result.append({
            "tenant_id": str(tenant_id),
            "tenant_name": tenant.name if tenant else "Unknown",
            "tokens_used": tokens or 0,
        })

    return {
        "total_tokens_this_month": total_tokens,
        "month": month_year,
        "top_consumers": result,
    }


@router.get("/prompts")
def list_prompts(
    admin: AdminUser = Depends(require_permission("system")),
    db: Session = Depends(get_db),
):
    tenants = db.query(Tenant).filter(Tenant.is_active == True).order_by(Tenant.name).all()
    return [{
        "tenant_id": str(t.id),
        "tenant_name": t.name,
        "agent_name": t.agent_name,
        "agent_system_prompt": t.agent_system_prompt,
        "agent_voice_preset": t.agent_voice_preset,
    } for t in tenants]


class PromptUpdate(BaseModel):
    agent_system_prompt: Optional[str] = None
    agent_name: Optional[str] = None
    agent_voice_preset: Optional[str] = None


@router.put("/prompts/{tenant_id}")
def update_prompt(
    tenant_id: UUID,
    data: PromptUpdate,
    request: Request,
    admin: AdminUser = Depends(require_permission("system")),
    db: Session = Depends(get_db),
):
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    changes = data.model_dump(exclude_unset=True)
    for k, v in changes.items():
        setattr(tenant, k, v)
    db.commit()
    log_admin_action(db, admin.id, admin.email, "ai.update_prompt", "tenant", str(tenant_id),
                     changes, request.client.host if request.client else None)
    return {"status": "ok"}


@router.get("/call-summaries")
def recent_call_summaries(
    admin: AdminUser = Depends(require_permission("system")),
    db: Session = Depends(get_db),
):
    calls = db.query(Call).filter(
        Call.summary.isnot(None), Call.summary != ""
    ).order_by(Call.created_at.desc()).limit(50).all()

    result = []
    for c in calls:
        tenant = db.query(Tenant).filter(Tenant.id == c.tenant_id).first()
        result.append({
            "id": str(c.id),
            "tenant_name": tenant.name if tenant else "Unknown",
            "summary": c.summary,
            "interest_level": c.interest_level,
            "duration": c.duration,
            "created_at": c.created_at.isoformat() if c.created_at else None,
        })
    return result
