"""Admin logs - audit trail and error aggregation."""
import logging
from typing import Optional
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.admin_user import AdminUser
from app.models.audit_log import AuditLog
from app.models.call import Call
from app.models.document import Document
from app.models.integration_activity import IntegrationActivity
from app.models.lead import Lead
from app.models.tenant import Tenant
from app.utils.admin_auth import require_permission

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/audit")
def list_audit_logs(
    admin_id: Optional[str] = Query(None),
    action: Optional[str] = Query(None),
    target_type: Optional[str] = Query(None),
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    admin: AdminUser = Depends(require_permission("system")),
    db: Session = Depends(get_db),
):
    query = db.query(AuditLog)
    if admin_id:
        query = query.filter(AuditLog.admin_id == admin_id)
    if action:
        query = query.filter(AuditLog.action.ilike(f"%{action}%"))
    if target_type:
        query = query.filter(AuditLog.target_type == target_type)
    if date_from:
        try:
            query = query.filter(AuditLog.created_at >= datetime.fromisoformat(date_from))
        except ValueError:
            pass
    if date_to:
        try:
            query = query.filter(AuditLog.created_at <= datetime.fromisoformat(date_to))
        except ValueError:
            pass

    total = query.count()
    logs = query.order_by(AuditLog.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()

    return {
        "logs": [{
            "id": str(log.id),
            "admin_id": str(log.admin_id) if log.admin_id else None,
            "admin_email": log.admin_email,
            "action": log.action,
            "target_type": log.target_type,
            "target_id": log.target_id,
            "details": log.details,
            "ip_address": log.ip_address,
            "created_at": log.created_at.isoformat() if log.created_at else None,
        } for log in logs],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/errors")
def error_summary(
    days: int = Query(7, ge=1, le=90),
    category: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    admin: AdminUser = Depends(require_permission("system")),
    db: Session = Depends(get_db),
):
    since = datetime.utcnow() - timedelta(days=days)

    # Build tenant name cache
    tenant_cache: dict = {}
    def get_tenant_name(tid) -> str:
        if not tid:
            return "Unknown"
        key = str(tid)
        if key not in tenant_cache:
            t = db.query(Tenant).filter(Tenant.id == tid).first()
            tenant_cache[key] = t.name if t else "Unknown"
        return tenant_cache[key]

    errors = []

    if not category or category == "calls":
        failed_calls = db.query(Call).filter(
            Call.status == "failed", Call.created_at >= since
        ).order_by(Call.created_at.desc()).all()
        for c in failed_calls:
            from app.models.lead import Lead
            lead = db.query(Lead).filter(Lead.id == c.lead_id).first() if c.lead_id else None
            errors.append({
                "id": str(c.id),
                "category": "call",
                "severity": "error",
                "tenant_id": str(c.tenant_id),
                "tenant_name": get_tenant_name(c.tenant_id),
                "title": f"Call failed",
                "message": f"Call to {lead.phone if lead else 'unknown'} failed ({getattr(c, 'direction', 'outbound')})",
                "detail": {
                    "status": c.status,
                    "direction": getattr(c, "direction", "outbound"),
                    "lead_phone": lead.phone if lead else None,
                    "duration": c.duration,
                    "summary": c.summary,
                    "transcript": c.transcript,
                },
                "created_at": c.created_at.isoformat() if c.created_at else None,
            })

    if not category or category == "documents":
        failed_docs = db.query(Document).filter(
            Document.status == "failed", Document.created_at >= since
        ).order_by(Document.created_at.desc()).all()
        for d in failed_docs:
            errors.append({
                "id": str(d.id),
                "category": "document",
                "severity": "error",
                "tenant_id": str(d.tenant_id),
                "tenant_name": get_tenant_name(d.tenant_id),
                "title": f"Document processing failed",
                "message": d.error_message or f"Failed to process {d.original_filename}",
                "detail": {
                    "filename": d.original_filename,
                    "file_type": d.file_type,
                    "file_size": d.file_size,
                    "error_message": d.error_message,
                    "knowledge_base_type": d.knowledge_base_type,
                },
                "created_at": d.created_at.isoformat() if d.created_at else None,
            })

    if not category or category == "integrations":
        failed_integrations = db.query(IntegrationActivity).filter(
            IntegrationActivity.status == "failed", IntegrationActivity.created_at >= since
        ).order_by(IntegrationActivity.created_at.desc()).all()
        for i in failed_integrations:
            errors.append({
                "id": str(i.id),
                "category": "integration",
                "severity": "warning",
                "tenant_id": str(i.tenant_id),
                "tenant_name": get_tenant_name(i.tenant_id),
                "title": f"{i.integration.replace('_', ' ').title()} sync failed",
                "message": i.details or f"{i.action} failed on {i.integration}",
                "detail": {
                    "integration": i.integration,
                    "action": i.action,
                    "details": i.details,
                    "record_count": i.record_count,
                },
                "created_at": i.created_at.isoformat() if i.created_at else None,
            })

    # Sort all by date
    errors.sort(key=lambda x: x["created_at"] or "", reverse=True)

    total = len(errors)
    paginated = errors[(page - 1) * page_size: page * page_size]

    counts = {
        "calls": sum(1 for e in errors if e["category"] == "call"),
        "documents": sum(1 for e in errors if e["category"] == "document"),
        "integrations": sum(1 for e in errors if e["category"] == "integration"),
        "total": total,
    }

    return {
        "errors": paginated,
        "total": total,
        "page": page,
        "page_size": page_size,
        "counts": counts,
        "period_days": days,
    }


@router.get("/platform-activity")
def platform_activity(
    days: int = Query(7, ge=1, le=90),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    kind: Optional[str] = Query(None, description="Filter: call, integration, document"),
    admin: AdminUser = Depends(require_permission("system")),
    db: Session = Depends(get_db),
):
    """
    Unified timeline of what clients are doing on the platform: calls, integrations,
    and knowledge-base documents. Complements admin-only audit_logs.
    """
    since = datetime.utcnow() - timedelta(days=days)

    tenant_cache: dict = {}

    def tenant_name(tid) -> str:
        if not tid:
            return "Unknown"
        key = str(tid)
        if key not in tenant_cache:
            t = db.query(Tenant).filter(Tenant.id == tid).first()
            tenant_cache[key] = t.name if t else "Unknown"
        return tenant_cache[key]

    events: list = []

    if not kind or kind == "integration":
        rows = (
            db.query(IntegrationActivity)
            .filter(IntegrationActivity.created_at >= since)
            .order_by(IntegrationActivity.created_at.desc())
            .limit(800)
            .all()
        )
        for i in rows:
            events.append({
                "id": str(i.id),
                "kind": "integration",
                "status": i.status,
                "tenant_id": str(i.tenant_id),
                "tenant_name": tenant_name(i.tenant_id),
                "title": f"{i.integration.replace('_', ' ').title()} — {i.action.replace('_', ' ')}",
                "message": (i.details or "")[:500] if i.details else f"{i.record_count} record(s)",
                "detail": {
                    "integration": i.integration,
                    "action": i.action,
                    "record_count": i.record_count,
                    "details": i.details,
                },
                "created_at": i.created_at.isoformat() if i.created_at else None,
            })

    if not kind or kind == "call":
        calls = (
            db.query(Call)
            .filter(Call.created_at >= since)
            .order_by(Call.created_at.desc())
            .limit(800)
            .all()
        )
        lead_ids = [c.lead_id for c in calls if c.lead_id]
        leads_map = {}
        if lead_ids:
            for lead in db.query(Lead).filter(Lead.id.in_(lead_ids)).all():
                leads_map[str(lead.id)] = lead
        for c in calls:
            lead = leads_map.get(str(c.lead_id)) if c.lead_id else None
            phone = lead.phone if lead else (c.caller_number or "—")
            direction = getattr(c, "direction", "outbound") or "outbound"
            events.append({
                "id": str(c.id),
                "kind": "call",
                "status": c.status,
                "tenant_id": str(c.tenant_id),
                "tenant_name": tenant_name(c.tenant_id),
                "title": f"{direction.title()} call",
                "message": f"{phone} · {c.status}",
                "detail": {
                    "direction": direction,
                    "status": c.status,
                    "duration": c.duration,
                    "lead_phone": phone,
                    "summary": (c.summary or "")[:200] if c.summary else None,
                },
                "created_at": c.created_at.isoformat() if c.created_at else None,
            })

    if not kind or kind == "document":
        docs = (
            db.query(Document)
            .filter(Document.created_at >= since)
            .order_by(Document.created_at.desc())
            .limit(500)
            .all()
        )
        for d in docs:
            events.append({
                "id": str(d.id),
                "kind": "document",
                "status": d.status,
                "tenant_id": str(d.tenant_id),
                "tenant_name": tenant_name(d.tenant_id),
                "title": f"Document {d.status}",
                "message": d.original_filename or d.filename,
                "detail": {
                    "filename": d.original_filename,
                    "file_type": d.file_type,
                    "knowledge_base_type": d.knowledge_base_type,
                    "chunk_count": d.chunk_count,
                    "error_message": d.error_message,
                },
                "created_at": d.created_at.isoformat() if d.created_at else None,
            })

    events.sort(key=lambda x: x["created_at"] or "", reverse=True)
    total = len(events)
    start = (page - 1) * page_size
    paginated = events[start : start + page_size]

    return {
        "events": paginated,
        "total": total,
        "page": page,
        "page_size": page_size,
        "period_days": days,
    }
