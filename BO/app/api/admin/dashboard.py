"""Admin dashboard - command center with stats and chart data."""
import logging
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func, cast, Date

from app.database import get_db
from app.models.admin_user import AdminUser
from app.models.tenant import Tenant
from app.models.user import User
from app.models.call import Call
from app.models.campaign import Campaign
from app.models.document import Document
from app.models.plan import Plan
from app.models.tenant_usage import TenantUsage
from app.models.integration_activity import IntegrationActivity
from app.utils.admin_auth import get_current_admin

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/stats")
def dashboard_stats(
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    now = datetime.utcnow()
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    day_ago = now - timedelta(hours=24)

    total_tenants = db.query(func.count(Tenant.id)).scalar() or 0
    active_tenants = db.query(func.count(Tenant.id)).filter(Tenant.is_active == True).scalar() or 0
    total_users = db.query(func.count(User.id)).scalar() or 0
    active_users = db.query(func.count(User.id)).filter(User.is_active == True).scalar() or 0
    active_calls = db.query(func.count(Call.id)).filter(
        Call.status.in_(("initiated", "ringing", "in_progress"))
    ).scalar() or 0
    calls_today = db.query(func.count(Call.id)).filter(Call.created_at >= today_start).scalar() or 0
    calls_this_month = db.query(func.count(Call.id)).filter(Call.created_at >= month_start).scalar() or 0
    inbound_today = db.query(func.count(Call.id)).filter(
        Call.created_at >= today_start, Call.direction == "inbound"
    ).scalar() or 0
    inbound_this_month = db.query(func.count(Call.id)).filter(
        Call.created_at >= month_start, Call.direction == "inbound"
    ).scalar() or 0
    tenants_with_inbound = db.query(func.count(Tenant.id)).filter(
        Tenant.inbound_enabled == True
    ).scalar() or 0
    active_campaigns = db.query(func.count(Campaign.id)).filter(
        Campaign.status.in_(("active", "running"))
    ).scalar() or 0
    total_documents = db.query(func.count(Document.id)).scalar() or 0

    # MRR estimate: sum plan prices for active tenants
    mrr = 0.0
    try:
        tenant_plans = db.query(Tenant.subscription_plan, func.count(Tenant.id)).filter(
            Tenant.is_active == True
        ).group_by(Tenant.subscription_plan).all()
        plan_prices = {p.slug: p.price_monthly for p in db.query(Plan).all()}
        for plan_slug, count in tenant_plans:
            price = plan_prices.get(plan_slug, 0) or 0
            mrr += price * count
    except Exception:
        pass

    # System errors (last 24h): failed calls + failed docs + failed integrations
    failed_calls_24h = db.query(func.count(Call.id)).filter(
        Call.status == "failed", Call.created_at >= day_ago
    ).scalar() or 0
    failed_docs_24h = db.query(func.count(Document.id)).filter(
        Document.status == "failed", Document.created_at >= day_ago
    ).scalar() or 0
    failed_integrations_24h = db.query(func.count(IntegrationActivity.id)).filter(
        IntegrationActivity.status == "failed", IntegrationActivity.created_at >= day_ago
    ).scalar() or 0
    system_errors_24h = failed_calls_24h + failed_docs_24h + failed_integrations_24h

    # Token usage this month
    month_year = now.strftime("%Y-%m")
    total_tokens = db.query(func.sum(TenantUsage.tokens_used)).filter(
        TenantUsage.month_year == month_year
    ).scalar() or 0

    return {
        "total_tenants": total_tenants,
        "active_tenants": active_tenants,
        "total_users": total_users,
        "active_users": active_users,
        "active_calls_now": active_calls,
        "calls_today": calls_today,
        "calls_this_month": calls_this_month,
        "inbound_today": inbound_today,
        "inbound_this_month": inbound_this_month,
        "tenants_with_inbound": tenants_with_inbound,
        "active_campaigns": active_campaigns,
        "total_documents": total_documents,
        "mrr": round(mrr, 2),
        "system_errors_24h": system_errors_24h,
        "total_tokens_this_month": total_tokens,
    }


@router.get("/calls-over-time")
def calls_over_time(
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Daily call counts for the last 30 days."""
    since = datetime.utcnow() - timedelta(days=30)
    rows = db.query(
        cast(Call.created_at, Date).label("day"),
        func.count(Call.id).label("count"),
    ).filter(Call.created_at >= since).group_by("day").order_by("day").all()
    return [{"date": r.day.isoformat(), "calls": r.count} for r in rows]


@router.get("/revenue-over-time")
def revenue_over_time(
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Monthly revenue estimate for the last 12 months."""
    plan_prices = {p.slug: p.price_monthly or 0 for p in db.query(Plan).all()}
    now = datetime.utcnow()
    result = []
    for i in range(11, -1, -1):
        month_dt = now - timedelta(days=30 * i)
        month_str = month_dt.strftime("%Y-%m")
        month_label = month_dt.strftime("%b %Y")
        # Count active tenants per plan for that month (approximation)
        tenants_in_month = db.query(
            Tenant.subscription_plan, func.count(Tenant.id)
        ).filter(
            Tenant.is_active == True,
            Tenant.created_at <= month_dt.replace(day=28),
        ).group_by(Tenant.subscription_plan).all()
        revenue = sum(plan_prices.get(slug, 0) * cnt for slug, cnt in tenants_in_month)
        result.append({"month": month_label, "revenue": round(revenue, 2)})
    return result


@router.get("/integration-activity")
def integration_activity(
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Daily integration activity for the last 14 days."""
    since = datetime.utcnow() - timedelta(days=14)
    rows = db.query(
        cast(IntegrationActivity.created_at, Date).label("day"),
        IntegrationActivity.integration,
        func.count(IntegrationActivity.id).label("count"),
    ).filter(
        IntegrationActivity.created_at >= since
    ).group_by("day", IntegrationActivity.integration).order_by("day").all()

    daily = {}
    for r in rows:
        day_str = r.day.isoformat()
        if day_str not in daily:
            daily[day_str] = {}
        daily[day_str][r.integration] = r.count
    return daily


@router.get("/failure-alerts")
def failure_alerts(
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Recent system failures in the last 24 hours."""
    since = datetime.utcnow() - timedelta(hours=24)
    alerts = []

    failed_calls = db.query(Call).filter(
        Call.status == "failed", Call.created_at >= since
    ).order_by(Call.created_at.desc()).limit(10).all()
    for c in failed_calls:
        alerts.append({
            "type": "call_failed",
            "message": f"Call failed for tenant",
            "tenant_id": str(c.tenant_id),
            "target_id": str(c.id),
            "created_at": c.created_at.isoformat() if c.created_at else None,
        })

    failed_docs = db.query(Document).filter(
        Document.status == "failed", Document.created_at >= since
    ).order_by(Document.created_at.desc()).limit(10).all()
    for d in failed_docs:
        alerts.append({
            "type": "document_failed",
            "message": f"Document processing failed: {d.error_message or 'unknown'}",
            "tenant_id": str(d.tenant_id),
            "target_id": str(d.id),
            "created_at": d.created_at.isoformat() if d.created_at else None,
        })

    failed_integrations = db.query(IntegrationActivity).filter(
        IntegrationActivity.status == "failed", IntegrationActivity.created_at >= since
    ).order_by(IntegrationActivity.created_at.desc()).limit(10).all()
    for ia in failed_integrations:
        alerts.append({
            "type": "integration_failed",
            "message": f"{ia.integration} - {ia.action}: {ia.details or 'failed'}",
            "tenant_id": str(ia.tenant_id),
            "target_id": str(ia.id),
            "created_at": ia.created_at.isoformat() if ia.created_at else None,
        })

    alerts.sort(key=lambda x: x.get("created_at") or "", reverse=True)
    return alerts[:20]
