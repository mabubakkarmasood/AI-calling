"""Admin calls monitoring - global call logs with per-tenant grouping."""
import logging
from typing import Optional
from uuid import UUID
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import func, or_

from app.database import get_db
from app.models.admin_user import AdminUser
from app.models.call import Call
from app.models.tenant import Tenant
from app.models.lead import Lead
from app.utils.admin_auth import require_permission

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/by-tenant")
def calls_by_tenant(
    admin: AdminUser = Depends(require_permission("calls")),
    db: Session = Depends(get_db),
):
    """Tenant list with inbound/outbound call counts for drill-down UI."""
    tenants = db.query(Tenant).filter(Tenant.is_active == True).order_by(Tenant.name).all()
    result = []
    for t in tenants:
        outbound = db.query(func.count(Call.id)).filter(Call.tenant_id == t.id, Call.direction == "outbound").scalar() or 0
        inbound = db.query(func.count(Call.id)).filter(Call.tenant_id == t.id, Call.direction == "inbound").scalar() or 0
        completed = db.query(func.count(Call.id)).filter(Call.tenant_id == t.id, Call.status == "completed").scalar() or 0
        failed = db.query(func.count(Call.id)).filter(Call.tenant_id == t.id, Call.status == "failed").scalar() or 0
        total_duration = db.query(func.sum(Call.duration)).filter(Call.tenant_id == t.id).scalar() or 0
        if outbound + inbound == 0:
            continue
        result.append({
            "tenant_id": str(t.id),
            "tenant_name": t.name,
            "outbound_count": outbound,
            "inbound_count": inbound,
            "completed_count": completed,
            "failed_count": failed,
            "total_calls": outbound + inbound,
            "total_duration_sec": int(total_duration),
        })
    return result


@router.get("")
def list_calls(
    q: Optional[str] = Query(None),
    tenant_id: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    direction: Optional[str] = Query(None),
    campaign_id: Optional[str] = Query(None),
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    admin: AdminUser = Depends(require_permission("calls")),
    db: Session = Depends(get_db),
):
    query = db.query(Call)
    if q and q.strip():
        qc = f"%{q.strip()}%"
        matching_tenants = db.query(Tenant.id).filter(Tenant.name.ilike(qc)).subquery()
        matching_leads = db.query(Lead.id).filter(
            or_(Lead.phone.ilike(qc), Lead.first_name.ilike(qc), Lead.last_name.ilike(qc))
        ).subquery()
        query = query.filter(or_(
            Call.tenant_id.in_(matching_tenants),
            Call.lead_id.in_(matching_leads),
        ))
    if tenant_id:
        try:
            query = query.filter(Call.tenant_id == UUID(tenant_id))
        except ValueError:
            pass
    if status:
        query = query.filter(Call.status == status)
    if direction:
        query = query.filter(Call.direction == direction)
    if campaign_id:
        try:
            query = query.filter(Call.campaign_id == UUID(campaign_id))
        except ValueError:
            pass
    if date_from:
        try:
            query = query.filter(Call.created_at >= datetime.fromisoformat(date_from))
        except ValueError:
            pass
    if date_to:
        try:
            query = query.filter(Call.created_at <= datetime.fromisoformat(date_to))
        except ValueError:
            pass

    total = query.count()
    calls = query.order_by(Call.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()

    result = []
    for c in calls:
        tenant = db.query(Tenant).filter(Tenant.id == c.tenant_id).first()
        lead = db.query(Lead).filter(Lead.id == c.lead_id).first() if c.lead_id else None
        result.append({
            "id": str(c.id),
            "tenant_id": str(c.tenant_id),
            "tenant_name": tenant.name if tenant else "Unknown",
            "lead_name": lead.first_name + " " + (lead.last_name or "") if lead and hasattr(lead, 'first_name') and lead.first_name else (lead.phone if lead else "N/A"),
            "lead_phone": lead.phone if lead else None,
            "direction": getattr(c, "direction", "outbound") or "outbound",
            "caller_number": getattr(c, "caller_number", None),
            "status": c.status,
            "call_type": c.call_type,
            "duration": c.duration,
            "cost": c.cost,
            "interest_level": c.interest_level,
            "created_at": c.created_at.isoformat() if c.created_at else None,
        })
    return {"calls": result, "total": total, "page": page, "page_size": page_size}


@router.get("/{call_id}")
def get_call_detail(
    call_id: UUID,
    admin: AdminUser = Depends(require_permission("calls")),
    db: Session = Depends(get_db),
):
    call = db.query(Call).filter(Call.id == call_id).first()
    if not call:
        raise HTTPException(status_code=404, detail="Call not found")
    tenant = db.query(Tenant).filter(Tenant.id == call.tenant_id).first()
    lead = db.query(Lead).filter(Lead.id == call.lead_id).first() if call.lead_id else None

    return {
        "id": str(call.id),
        "tenant_id": str(call.tenant_id),
        "tenant_name": tenant.name if tenant else "Unknown",
        "campaign_id": str(call.campaign_id) if call.campaign_id else None,
        "lead": {
            "id": str(lead.id) if lead else None,
            "phone": lead.phone if lead else None,
            "name": getattr(lead, 'first_name', '') or '' if lead else None,
        },
        "vapi_call_id": call.vapi_call_id,
        "direction": getattr(call, "direction", "outbound") or "outbound",
        "caller_number": getattr(call, "caller_number", None),
        "call_type": call.call_type,
        "status": call.status,
        "duration": call.duration,
        "cost": call.cost,
        "transcript": call.transcript,
        "summary": call.summary,
        "client_response": call.client_response,
        "interest_level": call.interest_level,
        "meeting_time": call.meeting_time.isoformat() if call.meeting_time else None,
        "meeting_notes": call.meeting_notes,
        "recording_url": call.recording_url,
        "ai_notes": call.ai_notes,
        "started_at": call.started_at.isoformat() if call.started_at else None,
        "ended_at": call.ended_at.isoformat() if call.ended_at else None,
        "created_at": call.created_at.isoformat() if call.created_at else None,
    }
