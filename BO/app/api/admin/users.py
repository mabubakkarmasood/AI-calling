"""Admin user management - list, lookup, disable, reset password."""
import logging
import secrets
from typing import Optional
from uuid import UUID
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session
from sqlalchemy import func, or_

from app.database import get_db
from app.models.admin_user import AdminUser
from app.models.user import User
from app.models.tenant import Tenant
from app.models.call import Call
from app.models.plan import Plan
from app.models.document import Document
from app.models.lead import Lead
from app.models.campaign import Campaign
from app.models.tenant_usage import TenantUsage
from app.utils.admin_auth import require_permission
from app.utils.audit import log_admin_action

logger = logging.getLogger(__name__)
router = APIRouter()


def _get_tenant_usage_and_limits(db: Session, tenant_id: UUID, plan_slug: str) -> dict:
    month_year = datetime.utcnow().strftime("%Y-%m")
    usage = db.query(TenantUsage).filter(
        TenantUsage.tenant_id == tenant_id,
        TenantUsage.month_year == month_year,
    ).first()
    calls_this_month = usage.calls_count if usage else 0
    docs_this_month = usage.documents_count if usage else 0
    tokens_this_month = usage.tokens_used if usage else 0

    plan = db.query(Plan).filter(Plan.slug == plan_slug, Plan.is_active == True).first()
    if plan:
        max_calls = plan.max_calls_per_month
        max_docs = plan.max_documents
    else:
        fallback = {"free": (0, 0), "starter": (500, 10), "pro": (2000, 50), "enterprise": (10000, 500)}
        max_calls, max_docs = fallback.get(plan_slug, (0, 0))

    total_calls = db.query(func.count(Call.id)).filter(Call.tenant_id == tenant_id).scalar() or 0
    total_docs = db.query(func.count(Document.id)).filter(Document.tenant_id == tenant_id).scalar() or 0
    total_leads = db.query(func.count(Lead.id)).filter(Lead.tenant_id == tenant_id).scalar() or 0
    total_campaigns = db.query(func.count(Campaign.id)).filter(Campaign.tenant_id == tenant_id).scalar() or 0
    last_call = db.query(func.max(Call.created_at)).filter(Call.tenant_id == tenant_id).scalar()

    return {
        "usage_this_month": {"calls": calls_this_month, "documents": docs_this_month, "tokens": tokens_this_month},
        "plan_limits": {"max_calls_per_month": max_calls, "max_documents": max_docs},
        "totals": {"calls_all_time": total_calls, "documents_all_time": total_docs, "leads": total_leads, "campaigns": total_campaigns},
        "last_call_at": last_call.isoformat() if last_call else None,
        "calls_remaining": max(0, max_calls - calls_this_month) if max_calls > 0 else None,
        "documents_remaining": max(0, max_docs - docs_this_month) if max_docs > 0 else None,
    }


@router.get("")
def list_users(
    q: Optional[str] = Query(None),
    tenant_id: Optional[str] = Query(None),
    role: Optional[str] = Query(None),
    is_active: Optional[bool] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    admin: AdminUser = Depends(require_permission("users")),
    db: Session = Depends(get_db),
):
    query = db.query(User)
    if q and q.strip():
        qc = f"%{q.strip()}%"
        query = query.filter(or_(User.email.ilike(qc), User.full_name.ilike(qc)))
    if tenant_id:
        try:
            query = query.filter(User.tenant_id == UUID(tenant_id))
        except ValueError:
            pass
    if role:
        query = query.filter(User.role == role)
    if is_active is not None:
        query = query.filter(User.is_active == is_active)
    total = query.count()
    users = query.order_by(User.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()

    result = []
    for u in users:
        tenant = db.query(Tenant).filter(Tenant.id == u.tenant_id).first()
        usage_data = None
        if tenant:
            usage_data = _get_tenant_usage_and_limits(db, tenant.id, tenant.subscription_plan or "free")
        result.append({
            "user": {
                "id": str(u.id), "email": u.email, "full_name": u.full_name,
                "role": u.role, "is_active": u.is_active, "email_verified": u.email_verified,
                "created_at": u.created_at.isoformat() if u.created_at else None,
            },
            "tenant": {
                "id": str(tenant.id) if tenant else None,
                "name": tenant.name if tenant else None,
                "subscription_plan": tenant.subscription_plan if tenant else None,
            } if tenant else None,
            "usage": usage_data,
        })
    return {"users": result, "total": total, "page": page, "page_size": page_size}


@router.get("/lookup")
def lookup_user(
    q: str = Query(..., min_length=1),
    admin: AdminUser = Depends(require_permission("users")),
    db: Session = Depends(get_db),
):
    q_clean = q.strip()
    try:
        uid = UUID(q_clean)
        user = db.query(User).filter(User.id == uid).first()
    except ValueError:
        user = None
    if not user:
        user = db.query(User).filter(
            or_(User.email.ilike(f"%{q_clean}%"), User.full_name.ilike(f"%{q_clean}%"))
        ).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    tenant = db.query(Tenant).filter(Tenant.id == user.tenant_id).first()
    usage_data = None
    if tenant:
        usage_data = _get_tenant_usage_and_limits(db, tenant.id, tenant.subscription_plan or "free")
    return {
        "user": {
            "id": str(user.id), "email": user.email, "full_name": user.full_name,
            "role": user.role, "is_active": user.is_active, "email_verified": user.email_verified,
            "created_at": user.created_at.isoformat() if user.created_at else None,
        },
        "tenant": {
            "id": str(tenant.id) if tenant else None,
            "name": tenant.name if tenant else None,
            "subscription_plan": tenant.subscription_plan if tenant else None,
            "stripe_customer_id": tenant.stripe_customer_id if tenant else None,
        } if tenant else None,
        "usage": usage_data,
    }


@router.put("/{user_id}/disable")
def toggle_user_active(
    user_id: UUID,
    request: Request,
    admin: AdminUser = Depends(require_permission("users")),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    user.is_active = not user.is_active
    db.commit()
    log_admin_action(db, admin.id, admin.email, "user.toggle_active", "user", str(user_id),
                     {"is_active": user.is_active}, request.client.host if request.client else None)
    return {"status": "ok", "is_active": user.is_active}


@router.post("/{user_id}/reset-password")
def reset_user_password(
    user_id: UUID,
    request: Request,
    admin: AdminUser = Depends(require_permission("users")),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    temp_password = secrets.token_urlsafe(12)
    from app.utils.auth_utils import hash_password
    user.password_hash = hash_password(temp_password)
    db.commit()
    log_admin_action(db, admin.id, admin.email, "user.reset_password", "user", str(user_id),
                     None, request.client.host if request.client else None)
    return {"status": "ok", "temporary_password": temp_password}


@router.get("/chatbots")
def list_chatbots(
    admin: AdminUser = Depends(require_permission("users")),
    db: Session = Depends(get_db),
):
    tenants = db.query(Tenant).filter(Tenant.is_active == True).order_by(Tenant.name).all()
    return [
        {
            "id": str(t.id), "name": t.name,
            "embed_enabled": t.embed_enabled or False,
            "embed_template": t.embed_template or "template_1",
            "embed_agent_name": t.embed_agent_name or "Support",
            "embed_color": t.embed_color or "#6366f1",
            "embed_url": f"/embed/chat/{t.id}",
            "whatsapp_enabled": getattr(t, "whatsapp_enabled", False) or False,
            "inbound_enabled": getattr(t, "inbound_enabled", False) or False,
            "inbound_mode": getattr(t, "inbound_mode", None),
            "whatsapp_phone_number_id": getattr(t, "whatsapp_phone_number_id", None),
        }
        for t in tenants
    ]
