"""Admin knowledge base monitoring."""
import logging
from typing import Optional
from uuid import UUID
from datetime import datetime
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import func, or_, case

from app.database import get_db
from app.models.admin_user import AdminUser
from app.models.document import Document
from app.models.tenant import Tenant
from app.utils.admin_auth import require_permission

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/by-tenant")
def kb_by_tenant(
    admin: AdminUser = Depends(require_permission("system")),
    db: Session = Depends(get_db),
):
    """Tenant list with document counts for drill-down UI."""
    rows = db.query(
        Document.tenant_id,
        func.count(Document.id).label("total"),
        func.sum(case((Document.status == "ready", 1), else_=0)).label("ready"),
        func.sum(case((Document.status == "processing", 1), else_=0)).label("processing"),
        func.sum(case((Document.status == "failed", 1), else_=0)).label("failed"),
        func.sum(Document.chunk_count).label("total_chunks"),
    ).group_by(Document.tenant_id).all()

    result = []
    for row in rows:
        tenant = db.query(Tenant).filter(Tenant.id == row.tenant_id).first()
        result.append({
            "tenant_id": str(row.tenant_id),
            "tenant_name": tenant.name if tenant else "Unknown",
            "total_documents": row.total or 0,
            "ready": int(row.ready or 0),
            "processing": int(row.processing or 0),
            "failed": int(row.failed or 0),
            "total_chunks": int(row.total_chunks or 0),
        })
    result.sort(key=lambda x: x["total_documents"], reverse=True)
    return result


@router.get("/document/{doc_id}")
def get_document_detail(
    doc_id: str,
    admin: AdminUser = Depends(require_permission("system")),
    db: Session = Depends(get_db),
):
    from fastapi import HTTPException
    try:
        d = db.query(Document).filter(Document.id == UUID(doc_id)).first()
    except ValueError:
        raise HTTPException(404, "Invalid ID")
    if not d:
        raise HTTPException(404, "Document not found")
    tenant = db.query(Tenant).filter(Tenant.id == d.tenant_id).first()
    return {
        "id": str(d.id),
        "tenant_id": str(d.tenant_id),
        "tenant_name": tenant.name if tenant else "Unknown",
        "filename": d.original_filename,
        "file_type": d.file_type,
        "file_size": d.file_size,
        "status": d.status,
        "knowledge_base_type": d.knowledge_base_type,
        "chunk_count": d.chunk_count,
        "error_message": d.error_message,
        "created_at": d.created_at.isoformat() if d.created_at else None,
        "updated_at": d.updated_at.isoformat() if hasattr(d, 'updated_at') and d.updated_at else None,
    }


@router.get("/documents")
def list_documents(
    q: Optional[str] = Query(None),
    tenant_id: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    admin: AdminUser = Depends(require_permission("system")),
    db: Session = Depends(get_db),
):
    query = db.query(Document)
    if q and q.strip():
        qc = f"%{q.strip()}%"
        matching_tenants = db.query(Tenant.id).filter(Tenant.name.ilike(qc)).subquery()
        query = query.filter(or_(
            Document.original_filename.ilike(qc),
            Document.tenant_id.in_(matching_tenants),
        ))
    if tenant_id:
        try:
            query = query.filter(Document.tenant_id == UUID(tenant_id))
        except ValueError:
            pass
    if status:
        query = query.filter(Document.status == status)

    total = query.count()
    docs = query.order_by(Document.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()

    result = []
    for d in docs:
        tenant = db.query(Tenant).filter(Tenant.id == d.tenant_id).first()
        result.append({
            "id": str(d.id),
            "tenant_id": str(d.tenant_id),
            "tenant_name": tenant.name if tenant else "Unknown",
            "filename": d.original_filename,
            "file_type": d.file_type,
            "file_size": d.file_size,
            "status": d.status,
            "knowledge_base_type": d.knowledge_base_type,
            "chunk_count": d.chunk_count,
            "error_message": d.error_message,
            "created_at": d.created_at.isoformat() if d.created_at else None,
        })
    return {"documents": result, "total": total, "page": page, "page_size": page_size}


@router.get("/stats")
def kb_stats(
    admin: AdminUser = Depends(require_permission("system")),
    db: Session = Depends(get_db),
):
    total = db.query(func.count(Document.id)).scalar() or 0
    by_status = db.query(
        Document.status, func.count(Document.id)
    ).group_by(Document.status).all()

    top_tenants = db.query(
        Document.tenant_id, func.count(Document.id).label("doc_count")
    ).group_by(Document.tenant_id).order_by(func.count(Document.id).desc()).limit(10).all()

    top_tenant_results = []
    for tenant_id, doc_count in top_tenants:
        tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
        top_tenant_results.append({
            "tenant_id": str(tenant_id),
            "tenant_name": tenant.name if tenant else "Unknown",
            "document_count": doc_count,
        })

    return {
        "total_documents": total,
        "by_status": {s: c for s, c in by_status},
        "top_tenants": top_tenant_results,
    }
