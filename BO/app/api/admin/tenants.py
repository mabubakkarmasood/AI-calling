"""Admin tenant management - list, detail, impersonate, activate/deactivate."""
import logging
from typing import Optional
from uuid import UUID
from datetime import datetime
from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session
from sqlalchemy import func, or_, case

from app.database import get_db
from app.models.admin_user import AdminUser
from app.models.tenant import Tenant
from app.models.plan import Plan
from app.models.user import User
from app.utils.name_split import split_full_name
from app.models.call import Call
from app.models.campaign import Campaign
from app.models.document import Document
from app.models.lead import Lead
from app.models.tenant_usage import TenantUsage
from app.models.integration_activity import IntegrationActivity
from app.utils.admin_auth import get_current_admin, require_permission
from app.utils.audit import log_admin_action
from app.api.admin.billing import plan_purchased_usage_for_tenant

logger = logging.getLogger(__name__)
router = APIRouter()


class TenantUpdate(BaseModel):
    name: Optional[str] = None
    subscription_plan: Optional[str] = None
    is_active: Optional[bool] = None
    agent_name: Optional[str] = None
    agent_system_prompt: Optional[str] = None


@router.get("")
def list_tenants(
    q: Optional[str] = Query(None),
    plan: Optional[str] = Query(None),
    is_active: Optional[bool] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    sort_by: Optional[str] = Query(
        None,
        description="last_name, plan_name, created_at (default: created_at)",
    ),
    sort_dir: str = Query("desc", pattern="^(asc|desc)$"),
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    # First admin user per tenant (by created_at) - same as billing contact name
    rn = func.row_number().over(
        partition_by=User.tenant_id,
        order_by=User.created_at.asc(),
    ).label("rn")
    inner = (
        db.query(User.tenant_id, User.full_name, rn)
        .filter(User.role == "admin")
        .subquery()
    )
    primary_sq = (
        db.query(inner.c.tenant_id, inner.c.full_name)
        .filter(inner.c.rn == 1)
        .subquery()
    )

    def _apply_filters(base_query):
        # Note: parameter must not be named `q` - that shadows the endpoint search string `q`.
        if q and str(q).strip():
            qc = f"%{str(q).strip()}%"
            base_query = base_query.filter(or_(
                Tenant.name.ilike(qc),
                Tenant.domain.ilike(qc),
                primary_sq.c.full_name.ilike(qc),
            ))
        if plan:
            base_query = base_query.filter(Tenant.subscription_plan == plan)
        if is_active is not None:
            base_query = base_query.filter(Tenant.is_active == is_active)
        return base_query

    def _base_data_query():
        return (
            db.query(Tenant, primary_sq.c.full_name.label("primary_full_name"))
            .outerjoin(primary_sq, Tenant.id == primary_sq.c.tenant_id)
            .outerjoin(Plan, Tenant.subscription_plan == Plan.slug)
        )

    query = _apply_filters(_base_data_query())

    total = (
        _apply_filters(
            db.query(func.count(Tenant.id))
            .select_from(Tenant)
            .outerjoin(primary_sq, Tenant.id == primary_sq.c.tenant_id)
            .outerjoin(Plan, Tenant.subscription_plan == Plan.slug)
        )
        .scalar()
    )

    display_fn = func.coalesce(primary_sq.c.full_name, Tenant.name)
    clean = func.trim(display_fn)
    ppos = func.strpos(clean, " ")
    last_name_sort = case((ppos == 0, func.lower(clean)), else_=func.lower(func.substr(clean, ppos + 1)))
    first_name_sort = func.lower(func.trim(func.split_part(clean, " ", 1)))
    plan_title_sort = func.lower(func.coalesce(Plan.name, Tenant.subscription_plan, ""))

    effective = (sort_by or "created_at").strip().lower()
    desc = sort_dir.lower() == "desc"
    order_parts = []
    if effective == "first_name":
        order_parts.append(first_name_sort.desc().nullslast() if desc else first_name_sort.asc().nullsfirst())
    elif effective == "last_name":
        order_parts.append(last_name_sort.desc().nullslast() if desc else last_name_sort.asc().nullsfirst())
    elif effective in ("plan_name", "package_name", "subscription_plan"):
        order_parts.append(plan_title_sort.desc().nullslast() if desc else plan_title_sort.asc().nullsfirst())
    elif effective == "created_at":
        order_parts.append(Tenant.created_at.desc().nullslast() if desc else Tenant.created_at.asc().nullsfirst())
    else:
        order_parts.append(Tenant.created_at.desc().nullslast() if desc else Tenant.created_at.asc().nullsfirst())
    order_parts.append(Tenant.id.asc())

    rows = query.order_by(*order_parts).offset((page - 1) * page_size).limit(page_size).all()

    result = []
    for t, primary_fn in rows:
        user_count = db.query(func.count(User.id)).filter(User.tenant_id == t.id).scalar() or 0
        month_year = datetime.utcnow().strftime("%Y-%m")
        usage = db.query(TenantUsage).filter(
            TenantUsage.tenant_id == t.id, TenantUsage.month_year == month_year
        ).first()
        raw = primary_fn or t.name
        first_name, last_name = split_full_name(raw)
        result.append({
            "id": str(t.id),
            "name": t.name,
            "first_name": first_name,
            "last_name": last_name,
            "domain": t.domain,
            "subscription_plan": t.subscription_plan,
            "is_active": t.is_active,
            "user_count": user_count,
            "calls_this_month": usage.calls_count if usage else 0,
            "created_at": t.created_at.isoformat() if t.created_at else None,
        })
    return {"tenants": result, "total": total, "page": page, "page_size": page_size}


@router.get("/{tenant_id}")
def get_tenant_detail(
    tenant_id: UUID,
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    users = db.query(User).filter(User.tenant_id == tenant_id).all()
    month_year = datetime.utcnow().strftime("%Y-%m")
    usage = db.query(TenantUsage).filter(
        TenantUsage.tenant_id == tenant_id, TenantUsage.month_year == month_year
    ).first()
    pu = plan_purchased_usage_for_tenant(db, tenant)
    total_calls = db.query(func.count(Call.id)).filter(Call.tenant_id == tenant_id).scalar() or 0
    total_docs = db.query(func.count(Document.id)).filter(Document.tenant_id == tenant_id).scalar() or 0
    total_leads = db.query(func.count(Lead.id)).filter(Lead.tenant_id == tenant_id).scalar() or 0
    total_campaigns = db.query(func.count(Campaign.id)).filter(Campaign.tenant_id == tenant_id).scalar() or 0

    integrations = []
    for name, field in [
        ("Google Sheets", "google_credentials_encrypted"),
        ("Zoho", "zoho_credentials_encrypted"),
        ("Salesforce", "salesforce_credentials_encrypted"),
        ("HubSpot", "hubspot_credentials_encrypted"),
        ("Brevo", "brevo_api_key_encrypted"),
        ("Apollo", "apollo_api_key_encrypted"),
    ]:
        integrations.append({
            "name": name,
            "connected": bool(getattr(tenant, field, None)),
        })

    return {
        "id": str(tenant.id),
        "name": tenant.name,
        "domain": tenant.domain,
        "subscription_plan": tenant.subscription_plan,
        "is_active": tenant.is_active,
        "stripe_customer_id": tenant.stripe_customer_id,
        "stripe_subscription_id": tenant.stripe_subscription_id,
        "outbound_phone_number": tenant.outbound_phone_number,
        "phone_number_status": tenant.phone_number_status,
        "agent_name": tenant.agent_name,
        "agent_system_prompt": tenant.agent_system_prompt,
        "agent_voice_preset": tenant.agent_voice_preset,
        "company_description": tenant.company_description,
        "email_provider": tenant.email_provider,
        "sending_email": tenant.sending_email,
        "embed_enabled": tenant.embed_enabled,
        "embed_template": tenant.embed_template,
        "embed_agent_name": tenant.embed_agent_name,
        "inbound_enabled": getattr(tenant, "inbound_enabled", False),
        "inbound_mode": getattr(tenant, "inbound_mode", "straight_ai"),
        "inbound_greeting": getattr(tenant, "inbound_greeting", None),
        "whatsapp_enabled": getattr(tenant, "whatsapp_enabled", False),
        "created_at": tenant.created_at.isoformat() if tenant.created_at else None,
        "updated_at": tenant.updated_at.isoformat() if tenant.updated_at else None,
        "users": [{
            "id": str(u.id), "email": u.email, "full_name": u.full_name,
            "role": u.role, "is_active": u.is_active,
        } for u in users],
        "integrations": integrations,
        "usage": {
            "calls_this_month": usage.calls_count if usage else 0,
            "documents_this_month": usage.documents_count if usage else 0,
            "tokens_this_month": usage.tokens_used if usage else 0,
        },
        "plan": pu["plan"],
        "purchased": pu["purchased"],
        "current_usage": pu["current_usage"],
        "totals": {
            "calls_all_time": total_calls,
            "documents_all_time": total_docs,
            "leads": total_leads,
            "campaigns": total_campaigns,
        },
    }


@router.put("/{tenant_id}")
def update_tenant(
    tenant_id: UUID,
    data: TenantUpdate,
    request: Request,
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    changes = data.model_dump(exclude_unset=True)
    for k, v in changes.items():
        setattr(tenant, k, v)
    db.commit()
    log_admin_action(db, admin.id, admin.email, "tenant.update", "tenant", str(tenant_id), changes, request.client.host if request.client else None)
    return {"status": "ok"}


@router.delete("/{tenant_id}")
def deactivate_tenant(
    tenant_id: UUID,
    request: Request,
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    tenant.is_active = False
    db.commit()
    log_admin_action(db, admin.id, admin.email, "tenant.deactivate", "tenant", str(tenant_id), None, request.client.host if request.client else None)
    return {"status": "ok"}


@router.post("/{tenant_id}/impersonate")
def impersonate_tenant(
    tenant_id: UUID,
    request: Request,
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    """Generate a short-lived JWT for the first admin user of a tenant."""
    if admin.role != "super_admin":
        raise HTTPException(status_code=403, detail="Only super admins can impersonate")
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    user = db.query(User).filter(User.tenant_id == tenant_id, User.role == "admin").first()
    if not user:
        user = db.query(User).filter(User.tenant_id == tenant_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="No users found for this tenant")

    from app.utils.auth_utils import create_access_token
    token = create_access_token({"sub": str(user.id)})
    log_admin_action(db, admin.id, admin.email, "tenant.impersonate", "tenant", str(tenant_id), {"user_id": str(user.id)}, request.client.host if request.client else None)
    return {
        "token": token,
        "tenant_name": tenant.name,
        "user_email": user.email,
        "redirect_url": "/",
    }


@router.get("/{tenant_id}/chat-tokens")
def admin_chat_token_summary(
    tenant_id: UUID,
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    from app.services.chat_token_service import ChatTokenService

    svc = ChatTokenService(db)
    summary = svc.get_summary(tenant_id)
    return {
        "subscription_limit": summary.subscription_limit,
        "subscription_used": summary.subscription_used,
        "subscription_remaining": summary.subscription_remaining,
        "subscription_resets_at": summary.subscription_resets_at,
        "addon_balance": summary.addon_balance,
        "total_available": summary.total_available,
        "total_allocated": summary.total_allocated,
        "total_used": summary.total_used,
        "unallocated": summary.unallocated,
        "projects": [
            {
                "project_id": p.project_id,
                "company_name": p.company_name,
                "tokens_allocated": p.tokens_allocated,
                "tokens_used": p.tokens_used,
                "tokens_remaining": p.tokens_remaining,
                "is_stopped": p.is_stopped,
            }
            for p in summary.projects
        ],
        "reallocations": svc.list_reallocations(tenant_id, limit=30),
    }


@router.post("/{tenant_id}/chat-tokens/credit-addon")
def admin_credit_chat_addon(
    tenant_id: UUID,
    amount: int = Query(..., gt=0),
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    from app.services.chat_token_service import ChatTokenService

    summary = ChatTokenService(db).credit_addon(tenant_id, amount)
    log_admin_action(
        db,
        admin.id,
        admin.email,
        "chat_tokens.credit_addon",
        "tenant",
        str(tenant_id),
        {"amount": amount},
        None,
    )
    return {"addon_balance": summary.addon_balance, "total_available": summary.total_available}
