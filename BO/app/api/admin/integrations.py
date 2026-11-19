"""Admin integration analytics & control."""
import logging
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import func, cast, case, Date, Integer

from app.database import get_db
from app.models.admin_user import AdminUser
from app.models.tenant import Tenant
from app.models.integration_activity import IntegrationActivity
from app.utils.admin_auth import require_permission

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/analytics/summary")
def integration_analytics_summary(
    days: int = Query(30, ge=1, le=365),
    admin: AdminUser = Depends(require_permission("integrations")),
    db: Session = Depends(get_db),
):
    since = datetime.utcnow() - timedelta(days=days)
    rows = db.query(
        IntegrationActivity.integration,
        func.count(IntegrationActivity.id).label("total_events"),
        func.sum(IntegrationActivity.record_count).label("total_records"),
        func.sum(case((IntegrationActivity.status == "success", 1), else_=0)).label("success_count"),
    ).filter(IntegrationActivity.created_at >= since).group_by(IntegrationActivity.integration).all()

    result = {}
    for row in rows:
        total = row.total_events or 0
        success = int(row.success_count or 0)
        result[row.integration] = {
            "total_events": total,
            "total_records": int(row.total_records or 0),
            "success_count": success,
            "failed_count": total - success,
        }
    return result


@router.get("/analytics/daily")
def integration_analytics_daily(
    days: int = Query(14, ge=1, le=90),
    admin: AdminUser = Depends(require_permission("integrations")),
    db: Session = Depends(get_db),
):
    since = datetime.utcnow() - timedelta(days=days)
    rows = db.query(
        cast(IntegrationActivity.created_at, Date).label("day"),
        IntegrationActivity.integration,
        func.count(IntegrationActivity.id).label("count"),
    ).filter(IntegrationActivity.created_at >= since).group_by("day", IntegrationActivity.integration).order_by("day").all()

    daily = {}
    for r in rows:
        day_str = r.day.isoformat() if r.day else ""
        if day_str not in daily:
            daily[day_str] = {}
        daily[day_str][r.integration] = r.count
    return daily


@router.get("/analytics/failures")
def integration_failures(
    days: int = Query(7, ge=1, le=90),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    admin: AdminUser = Depends(require_permission("integrations")),
    db: Session = Depends(get_db),
):
    since = datetime.utcnow() - timedelta(days=days)
    query = db.query(IntegrationActivity).filter(
        IntegrationActivity.status == "failed",
        IntegrationActivity.created_at >= since,
    )
    total = query.count()
    failures = query.order_by(IntegrationActivity.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()

    result = []
    for f in failures:
        tenant = db.query(Tenant).filter(Tenant.id == f.tenant_id).first()
        result.append({
            "id": str(f.id),
            "tenant_id": str(f.tenant_id),
            "tenant_name": tenant.name if tenant else "Unknown",
            "integration": f.integration,
            "action": f.action,
            "details": f.details,
            "created_at": f.created_at.isoformat() if f.created_at else None,
        })
    return {"failures": result, "total": total, "page": page, "page_size": page_size}


@router.get("/status")
def integration_status(
    admin: AdminUser = Depends(require_permission("integrations")),
    db: Session = Depends(get_db),
):
    """Which integrations each tenant has connected."""
    tenants = db.query(Tenant).filter(Tenant.is_active == True).order_by(Tenant.name).all()
    result = []
    for t in tenants:
        connections = {}
        for name, field in [
            ("google_sheets", "google_credentials_encrypted"),
            ("zoho", "zoho_credentials_encrypted"),
            ("salesforce", "salesforce_credentials_encrypted"),
            ("hubspot", "hubspot_credentials_encrypted"),
            ("brevo", "brevo_api_key_encrypted"),
            ("apollo", "apollo_api_key_encrypted"),
        ]:
            connections[name] = bool(getattr(t, field, None))
        result.append({
            "tenant_id": str(t.id),
            "tenant_name": t.name,
            "connections": connections,
        })
    return result


@router.get("/tenant/{tenant_id}")
def tenant_integration_detail(
    tenant_id: str,
    days: int = Query(30, ge=1, le=365),
    admin: AdminUser = Depends(require_permission("integrations")),
    db: Session = Depends(get_db),
):
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        from fastapi import HTTPException
        raise HTTPException(404, "Tenant not found")

    since = datetime.utcnow() - timedelta(days=days)

    connections = {}
    for name, field in [
        ("google_sheets", "google_credentials_encrypted"),
        ("zoho", "zoho_credentials_encrypted"),
        ("salesforce", "salesforce_credentials_encrypted"),
        ("hubspot", "hubspot_credentials_encrypted"),
        ("brevo", "brevo_api_key_encrypted"),
        ("apollo", "apollo_api_key_encrypted"),
    ]:
        connections[name] = bool(getattr(tenant, field, None))

    per_integration = db.query(
        IntegrationActivity.integration,
        func.count(IntegrationActivity.id).label("total"),
        func.sum(case((IntegrationActivity.status == "success", 1), else_=0)).label("success"),
        func.sum(case((IntegrationActivity.status == "failed", 1), else_=0)).label("failed"),
        func.sum(IntegrationActivity.record_count).label("records"),
        func.max(IntegrationActivity.created_at).label("last_activity"),
    ).filter(
        IntegrationActivity.tenant_id == tenant_id,
        IntegrationActivity.created_at >= since,
    ).group_by(IntegrationActivity.integration).all()

    integrations = []
    for row in per_integration:
        last_fail = db.query(IntegrationActivity).filter(
            IntegrationActivity.tenant_id == tenant_id,
            IntegrationActivity.integration == row.integration,
            IntegrationActivity.status == "failed",
        ).order_by(IntegrationActivity.created_at.desc()).first()

        total = row.total or 0
        success = int(row.success or 0)
        integrations.append({
            "name": row.integration,
            "connected": connections.get(row.integration, False),
            "total_events": total,
            "success_count": success,
            "failed_count": int(row.failed or 0),
            "success_rate": round(success / max(total, 1) * 100, 1),
            "total_records": int(row.records or 0),
            "last_activity": row.last_activity.isoformat() if row.last_activity else None,
            "last_error": last_fail.details if last_fail else None,
            "last_error_at": last_fail.created_at.isoformat() if last_fail and last_fail.created_at else None,
        })

    connected_but_no_activity = [
        name for name, connected in connections.items()
        if connected and name not in [i["name"] for i in integrations]
    ]
    for name in connected_but_no_activity:
        integrations.append({
            "name": name, "connected": True, "total_events": 0,
            "success_count": 0, "failed_count": 0, "success_rate": 100.0,
            "total_records": 0, "last_activity": None,
            "last_error": None, "last_error_at": None,
        })

    recent_activity = db.query(IntegrationActivity).filter(
        IntegrationActivity.tenant_id == tenant_id,
    ).order_by(IntegrationActivity.created_at.desc()).limit(20).all()

    daily = db.query(
        cast(IntegrationActivity.created_at, Date).label("day"),
        func.count(IntegrationActivity.id).label("total"),
        func.sum(case((IntegrationActivity.status == "success", 1), else_=0)).label("success"),
        func.sum(case((IntegrationActivity.status == "failed", 1), else_=0)).label("failed"),
    ).filter(
        IntegrationActivity.tenant_id == tenant_id,
        IntegrationActivity.created_at >= since,
    ).group_by("day").order_by("day").all()

    return {
        "tenant": {
            "id": str(tenant.id),
            "name": tenant.name,
            "is_active": tenant.is_active,
            "whatsapp_enabled": tenant.whatsapp_enabled,
            "inbound_enabled": tenant.inbound_enabled,
            "email_provider": tenant.email_provider,
        },
        "connections": connections,
        "integrations": integrations,
        "recent_activity": [{
            "id": str(a.id),
            "integration": a.integration,
            "action": a.action,
            "status": a.status,
            "record_count": a.record_count,
            "details": a.details,
            "created_at": a.created_at.isoformat() if a.created_at else None,
        } for a in recent_activity],
        "daily_trend": [{
            "date": r.day.isoformat() if r.day else "",
            "total": r.total,
            "success": int(r.success or 0),
            "failed": int(r.failed or 0),
        } for r in daily],
    }


@router.get("/health")
def integration_health(
    admin: AdminUser = Depends(require_permission("integrations")),
    db: Session = Depends(get_db),
):
    """Lightweight API health check indicators."""
    from app.config import get_settings
    settings = get_settings()
    checks = {
        "twilio": {"configured": bool(settings.TWILIO_ACCOUNT_SID and settings.TWILIO_AUTH_TOKEN), "status": "unknown"},
        "openai": {"configured": bool(settings.OPENAI_API_KEY), "status": "unknown"},
        "elevenlabs": {
            "configured": bool((settings.ELEVENLABS_API_KEY or "").strip()),
            "status": "unknown",
        },
        "stripe": {"configured": bool(settings.STRIPE_SECRET_KEY), "status": "unknown"},
    }
    for key in checks:
        checks[key]["status"] = "ready" if checks[key]["configured"] else "not_configured"
    return checks
