"""Tenant: cancellation appeal (submit reason, view status, chat with admins)."""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.cancellation_appeal import CancellationAppeal, CancellationAppealMessage
from app.models.tenant import Tenant
from app.models.user import User
from app.services.cancellation_accept import capture_cancelled_plan_fields
from app.utils.auth_utils import get_current_user

logger = logging.getLogger(__name__)
router = APIRouter()


def _tenant(db: Session, user: User) -> Tenant:
    t = db.query(Tenant).filter(Tenant.id == user.tenant_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Tenant not found")
    return t


def _serialize_appeal(a: CancellationAppeal) -> dict[str, Any]:
    return {
        "id": str(a.id),
        "tenant_id": str(a.tenant_id),
        "user_id": str(a.user_id) if a.user_id else None,
        "reason": a.reason,
        "status": a.status,
        "admin_note": a.admin_note,
        "decided_at": a.decided_at.isoformat() + "Z" if a.decided_at else None,
        "stripe_refund_id": a.stripe_refund_id,
        "refund_amount_cents": a.refund_amount_cents,
        "created_at": a.created_at.isoformat() + "Z" if a.created_at else None,
    }


def _serialize_msg(m: CancellationAppealMessage) -> dict[str, Any]:
    return {
        "id": str(m.id),
        "appeal_id": str(m.appeal_id),
        "from_admin": m.from_admin,
        "body": m.body,
        "created_at": m.created_at.isoformat() + "Z" if m.created_at else None,
    }


@router.get("/cancel-appeal")
def get_latest_cancel_appeal(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Latest appeal for this tenant (any status) for Billing UI status + chat."""
    tenant = _tenant(db, current_user)
    a = (
        db.query(CancellationAppeal)
        .filter(CancellationAppeal.tenant_id == tenant.id)
        .order_by(desc(CancellationAppeal.created_at))
        .first()
    )
    return {"appeal": _serialize_appeal(a) if a else None}


class SubmitCancelAppealBody(BaseModel):
    reason: str = Field(..., min_length=3, max_length=8000)


@router.post("/cancel-appeal")
def submit_cancel_appeal(
    body: SubmitCancelAppealBody,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tenant = _tenant(db, current_user)
    plan = (tenant.subscription_plan or "free").strip().lower()
    if plan == "free":
        raise HTTPException(status_code=400, detail="No paid subscription to cancel")

    pending = (
        db.query(CancellationAppeal)
        .filter(CancellationAppeal.tenant_id == tenant.id, CancellationAppeal.status == "pending")
        .first()
    )
    if pending:
        raise HTTPException(status_code=400, detail="You already have a pending cancellation appeal")

    plan_fields = capture_cancelled_plan_fields(tenant, db)
    a = CancellationAppeal(
        tenant_id=tenant.id,
        user_id=current_user.id,
        reason=body.reason.strip(),
        status="pending",
        cancelled_subscription_plan=plan_fields.get("cancelled_subscription_plan"),
        cancelled_plan_name=plan_fields.get("cancelled_plan_name"),
        created_at=datetime.utcnow(),
    )
    db.add(a)
    db.commit()
    db.refresh(a)
    return {"appeal": _serialize_appeal(a)}


def _appeal_for_tenant(db: Session, tenant_id: UUID, appeal_id: UUID) -> CancellationAppeal:
    a = (
        db.query(CancellationAppeal)
        .filter(CancellationAppeal.id == appeal_id, CancellationAppeal.tenant_id == tenant_id)
        .first()
    )
    if not a:
        raise HTTPException(status_code=404, detail="Appeal not found")
    return a


@router.get("/cancel-appeal/{appeal_id}/messages")
def list_cancel_appeal_messages(
    appeal_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tenant = _tenant(db, current_user)
    a = _appeal_for_tenant(db, tenant.id, appeal_id)
    msgs: List[CancellationAppealMessage] = (
        db.query(CancellationAppealMessage)
        .filter(CancellationAppealMessage.appeal_id == a.id)
        .order_by(CancellationAppealMessage.created_at.asc())
        .all()
    )
    return {"messages": [_serialize_msg(m) for m in msgs]}


class PostMessageBody(BaseModel):
    body: str = Field(..., min_length=1, max_length=8000)


@router.post("/cancel-appeal/{appeal_id}/messages")
def post_cancel_appeal_message(
    appeal_id: UUID,
    body: PostMessageBody,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tenant = _tenant(db, current_user)
    a = _appeal_for_tenant(db, tenant.id, appeal_id)
    m = CancellationAppealMessage(
        appeal_id=a.id,
        from_admin=False,
        tenant_user_id=current_user.id,
        body=body.body.strip(),
        created_at=datetime.utcnow(),
    )
    db.add(m)
    db.commit()
    db.refresh(m)
    return {"message": _serialize_msg(m)}
