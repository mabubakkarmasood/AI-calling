"""Admin — website contact form inbox."""
from __future__ import annotations

from datetime import datetime
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.admin_user import AdminUser
from app.models.website_contact_submission import WebsiteContactSubmission
from app.utils.admin_auth import require_permission

router = APIRouter()


def _serialize(row: WebsiteContactSubmission) -> dict:
    return {
        "id": str(row.id),
        "name": row.name,
        "email": row.email,
        "company": row.company,
        "topic": row.topic,
        "message": row.message,
        "status": row.status,
        "source_path": row.source_path,
        "ip_address": row.ip_address,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "read_at": row.read_at.isoformat() if row.read_at else None,
    }


class ContactStatusUpdate(BaseModel):
    status: str


@router.get("")
def list_contact_submissions(
    status: Optional[str] = Query(None),
    topic: Optional[str] = Query(None),
    q: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    admin: AdminUser = Depends(require_permission("system")),
    db: Session = Depends(get_db),
):
    query = db.query(WebsiteContactSubmission)
    if status:
        query = query.filter(WebsiteContactSubmission.status == status.strip().lower())
    if topic:
        query = query.filter(WebsiteContactSubmission.topic == topic.strip().lower())
    if q:
        like = f"%{q.strip()}%"
        query = query.filter(
            (WebsiteContactSubmission.name.ilike(like))
            | (WebsiteContactSubmission.email.ilike(like))
            | (WebsiteContactSubmission.message.ilike(like))
            | (WebsiteContactSubmission.company.ilike(like))
        )

    total = query.count()
    unread = (
        db.query(WebsiteContactSubmission)
        .filter(WebsiteContactSubmission.status == "new")
        .count()
    )
    rows = (
        query.order_by(WebsiteContactSubmission.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return {
        "submissions": [_serialize(r) for r in rows],
        "total": total,
        "unread": unread,
        "page": page,
        "page_size": page_size,
    }


@router.get("/{submission_id}")
def get_contact_submission(
    submission_id: UUID,
    admin: AdminUser = Depends(require_permission("system")),
    db: Session = Depends(get_db),
):
    row = db.query(WebsiteContactSubmission).filter(WebsiteContactSubmission.id == submission_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Submission not found")
    if row.status == "new":
        row.status = "read"
        row.read_at = datetime.utcnow()
        db.commit()
        db.refresh(row)
    return _serialize(row)


@router.patch("/{submission_id}")
def update_contact_submission(
    submission_id: UUID,
    body: ContactStatusUpdate,
    admin: AdminUser = Depends(require_permission("system")),
    db: Session = Depends(get_db),
):
    status = (body.status or "").strip().lower()
    if status not in ("new", "read", "archived"):
        raise HTTPException(status_code=400, detail="Invalid status")

    row = db.query(WebsiteContactSubmission).filter(WebsiteContactSubmission.id == submission_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Submission not found")

    row.status = status
    if status == "read" and not row.read_at:
        row.read_at = datetime.utcnow()
    if status == "new":
        row.read_at = None
    db.commit()
    db.refresh(row)
    return _serialize(row)
