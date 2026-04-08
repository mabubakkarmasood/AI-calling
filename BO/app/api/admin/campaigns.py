"""Admin campaign monitoring - global campaign overview."""
import logging
from typing import Optional
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import func, or_

from app.database import get_db
from app.models.admin_user import AdminUser
from app.models.campaign import Campaign
from app.models.tenant import Tenant
from app.models.call import Call
from app.utils.admin_auth import require_permission

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/by-tenant")
def campaigns_by_tenant(
    admin: AdminUser = Depends(require_permission("calls")),
    db: Session = Depends(get_db),
):
    """Tenant list with campaign counts for drill-down UI."""
    from app.models.call import Call
    tenants = db.query(Tenant).filter(Tenant.is_active == True).order_by(Tenant.name).all()
    result = []
    for t in tenants:
        total = db.query(func.count(Campaign.id)).filter(Campaign.tenant_id == t.id).scalar() or 0
        active = db.query(func.count(Campaign.id)).filter(Campaign.tenant_id == t.id, Campaign.status == "active").scalar() or 0
        completed = db.query(func.count(Campaign.id)).filter(Campaign.tenant_id == t.id, Campaign.status == "completed").scalar() or 0
        total_meetings = db.query(func.sum(Campaign.meetings_booked)).filter(Campaign.tenant_id == t.id).scalar() or 0
        total_calls = db.query(func.sum(Campaign.completed_calls)).filter(Campaign.tenant_id == t.id).scalar() or 0
        if total == 0:
            continue
        result.append({
            "tenant_id": str(t.id),
            "tenant_name": t.name,
            "total_campaigns": total,
            "active_campaigns": active,
            "completed_campaigns": completed,
            "total_calls": int(total_calls),
            "total_meetings": int(total_meetings),
        })
    return result


@router.get("")
def list_campaigns(
    q: Optional[str] = Query(None),
    tenant_id: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    campaign_type: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    admin: AdminUser = Depends(require_permission("calls")),
    db: Session = Depends(get_db),
):
    query = db.query(Campaign)
    if q and q.strip():
        qc = f"%{q.strip()}%"
        matching_tenants = db.query(Tenant.id).filter(Tenant.name.ilike(qc)).subquery()
        query = query.filter(or_(
            Campaign.name.ilike(qc),
            Campaign.tenant_id.in_(matching_tenants),
        ))
    if campaign_type:
        query = query.filter(Campaign.campaign_type == campaign_type)
    if tenant_id:
        try:
            query = query.filter(Campaign.tenant_id == UUID(tenant_id))
        except ValueError:
            pass
    if status:
        query = query.filter(Campaign.status == status)

    total = query.count()
    campaigns = query.order_by(Campaign.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()

    result = []
    for c in campaigns:
        tenant = db.query(Tenant).filter(Tenant.id == c.tenant_id).first()
        success_rate = round(c.successful_calls / max(c.completed_calls, 1) * 100, 1) if c.completed_calls else 0
        result.append({
            "id": str(c.id),
            "name": c.name,
            "tenant_id": str(c.tenant_id),
            "tenant_name": tenant.name if tenant else "Unknown",
            "campaign_type": c.campaign_type,
            "status": c.status,
            "total_leads": c.total_leads,
            "completed_calls": c.completed_calls,
            "successful_calls": c.successful_calls,
            "meetings_booked": c.meetings_booked,
            "success_rate": success_rate,
            "is_active": c.is_active,
            "created_at": c.created_at.isoformat() if c.created_at else None,
            "started_at": c.started_at.isoformat() if c.started_at else None,
            "completed_at": c.completed_at.isoformat() if c.completed_at else None,
        })
    return {"campaigns": result, "total": total, "page": page, "page_size": page_size}


@router.get("/{campaign_id}")
def get_campaign_detail(
    campaign_id: UUID,
    admin: AdminUser = Depends(require_permission("calls")),
    db: Session = Depends(get_db),
):
    campaign = db.query(Campaign).filter(Campaign.id == campaign_id).first()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")
    tenant = db.query(Tenant).filter(Tenant.id == campaign.tenant_id).first()

    recent_calls = db.query(Call).filter(
        Call.campaign_id == campaign_id
    ).order_by(Call.created_at.desc()).limit(20).all()

    return {
        "id": str(campaign.id),
        "name": campaign.name,
        "description": campaign.description,
        "tenant_id": str(campaign.tenant_id),
        "tenant_name": tenant.name if tenant else "Unknown",
        "campaign_type": campaign.campaign_type,
        "status": campaign.status,
        "total_leads": campaign.total_leads,
        "completed_calls": campaign.completed_calls,
        "successful_calls": campaign.successful_calls,
        "meetings_booked": campaign.meetings_booked,
        "max_calls_per_day": campaign.max_calls_per_day,
        "calls_per_minute": campaign.calls_per_minute,
        "is_active": campaign.is_active,
        "created_at": campaign.created_at.isoformat() if campaign.created_at else None,
        "started_at": campaign.started_at.isoformat() if campaign.started_at else None,
        "completed_at": campaign.completed_at.isoformat() if campaign.completed_at else None,
        "recent_calls": [{
            "id": str(c.id), "status": c.status, "duration": c.duration,
            "interest_level": c.interest_level,
            "created_at": c.created_at.isoformat() if c.created_at else None,
        } for c in recent_calls],
    }
