"""Admin: cancellation appeals (list, chat, reject, multi-step settlement + Stripe refund)."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.admin_user import AdminUser
from app.models.cancellation_appeal import CancellationAppeal, CancellationAppealMessage
from app.models.tenant import Tenant
from app.models.user import User
from app.utils.admin_auth import require_permission
from app.utils.audit import log_admin_action
from app.services.cancellation_accept import (
    accept_appeal_continue_to_settlement,
    complete_appeal_funds_no_refund,
    ensure_appeal_cancelled_plan_snapshot,
    refresh_settlement_remaining_in_db,
    release_appeal_funds,
    revoke_appeal_access,
)

router = APIRouter()


def _appeal_plan_for_display(db: Session, a: CancellationAppeal, tenant: Tenant | None) -> tuple[str, str | None]:
    """Return (slug, display_name) frozen on appeal - not live tenant plan after revoke."""
    slug = (a.cancelled_subscription_plan or "").strip()
    name = (a.cancelled_plan_name or "").strip() or None
    if not slug and tenant:
        snap = tenant.subscription_plan_snapshot
        if isinstance(snap, dict) and snap.get("plan_slug"):
            slug = str(snap["plan_slug"]).strip()
        else:
            slug = (tenant.subscription_plan or "free").strip() or "free"
    if not slug:
        slug = "free"
    if not name and slug.lower() != "free":
        from app.models.plan import Plan

        row = db.query(Plan).filter(Plan.slug == slug).first()
        if row and row.name:
            name = str(row.name).strip() or None
    return slug, name


def _serialize_appeal_row(db: Session, a: CancellationAppeal) -> dict[str, Any]:
    tenant = db.query(Tenant).filter(Tenant.id == a.tenant_id).first()
    u = db.query(User).filter(User.id == a.user_id).first() if a.user_id else None
    plan_slug, plan_name = _appeal_plan_for_display(db, a, tenant)
    return {
        "id": str(a.id),
        "tenant_id": str(a.tenant_id),
        "tenant_name": tenant.name if tenant else None,
        "user_email": u.email if u else None,
        "reason": a.reason,
        "status": a.status,
        "admin_note": a.admin_note,
        "decided_at": a.decided_at.isoformat() + "Z" if a.decided_at else None,
        "stripe_refund_id": a.stripe_refund_id,
        "stripe_charge_id": a.stripe_charge_id,
        "refund_amount_cents": a.refund_amount_cents,
        "settlement_accepted_at": a.settlement_accepted_at.isoformat() + "Z" if a.settlement_accepted_at else None,
        "funds_released_at": a.funds_released_at.isoformat() + "Z" if a.funds_released_at else None,
        "access_revoked_at": a.access_revoked_at.isoformat() + "Z" if a.access_revoked_at else None,
        "created_at": a.created_at.isoformat() + "Z" if a.created_at else None,
        "subscription_plan": plan_slug,
        "plan_name": plan_name,
        "cancelled_subscription_plan": a.cancelled_subscription_plan,
        "cancelled_plan_name": a.cancelled_plan_name,
    }


def _serialize_msg(m: CancellationAppealMessage) -> dict[str, Any]:
    return {
        "id": str(m.id),
        "appeal_id": str(m.appeal_id),
        "from_admin": m.from_admin,
        "body": m.body,
        "created_at": m.created_at.isoformat() + "Z" if m.created_at else None,
    }


@router.get("/cancellation-appeals")
def list_cancellation_appeals(
    status: Optional[str] = None,
    admin: AdminUser = Depends(require_permission("billing")),
    db: Session = Depends(get_db),
):
    q = db.query(CancellationAppeal)
    if status in ("pending", "settlement", "accepted", "rejected"):
        q = q.filter(CancellationAppeal.status == status)
    rows = q.order_by(desc(CancellationAppeal.created_at)).limit(200).all()
    return {"appeals": [_serialize_appeal_row(db, a) for a in rows]}


@router.get("/cancellation-appeals/{appeal_id}")
def get_cancellation_appeal_detail(
    appeal_id: UUID,
    admin: AdminUser = Depends(require_permission("billing")),
    db: Session = Depends(get_db),
):
    a = db.query(CancellationAppeal).filter(CancellationAppeal.id == appeal_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Appeal not found")
    msgs = (
        db.query(CancellationAppealMessage)
        .filter(CancellationAppealMessage.appeal_id == a.id)
        .order_by(CancellationAppealMessage.created_at.asc())
        .all()
    )
    return {"appeal": _serialize_appeal_row(db, a), "messages": [_serialize_msg(m) for m in msgs]}


@router.get("/cancellation-appeals/{appeal_id}/settlement")
def get_cancellation_appeal_settlement(
    appeal_id: UUID,
    admin: AdminUser = Depends(require_permission("billing")),
    db: Session = Depends(get_db),
):
    a = db.query(CancellationAppeal).filter(CancellationAppeal.id == appeal_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Appeal not found")
    if a.status not in ("settlement", "accepted"):
        raise HTTPException(
            status_code=400,
            detail="Settlement is only available after accepting the appeal to continue (pending -> settlement).",
        )
    try:
        payload = refresh_settlement_remaining_in_db(db, a)
        db.commit()
        db.refresh(a)
    except ValueError as ve:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(ve)) from ve
    return {"appeal": _serialize_appeal_row(db, a), "settlement": payload}


class AdminPostMessageBody(BaseModel):
    body: str = Field(..., min_length=1, max_length=8000)


@router.post("/cancellation-appeals/{appeal_id}/messages")
def admin_post_message(
    appeal_id: UUID,
    body: AdminPostMessageBody,
    admin: AdminUser = Depends(require_permission("billing")),
    db: Session = Depends(get_db),
):
    a = db.query(CancellationAppeal).filter(CancellationAppeal.id == appeal_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Appeal not found")
    m = CancellationAppealMessage(
        appeal_id=a.id,
        from_admin=True,
        admin_user_id=admin.id,
        body=body.body.strip(),
        created_at=datetime.utcnow(),
    )
    db.add(m)
    db.commit()
    db.refresh(m)
    return {"message": _serialize_msg(m)}


class RejectBody(BaseModel):
    admin_note: Optional[str] = Field(None, max_length=4000)


@router.post("/cancellation-appeals/{appeal_id}/reject")
def reject_appeal(
    appeal_id: UUID,
    body: RejectBody,
    request: Request,
    admin: AdminUser = Depends(require_permission("billing")),
    db: Session = Depends(get_db),
):
    a = db.query(CancellationAppeal).filter(CancellationAppeal.id == appeal_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Appeal not found")
    if a.status == "settlement":
        if a.stripe_refund_id:
            raise HTTPException(
                status_code=400,
                detail="A refund was already issued for this appeal; cannot reject. Complete or escalate manually in Stripe.",
            )
        a.settlement_accepted_at = None
        a.settlement_remaining_snapshot = None
        a.funds_released_at = None
        a.stripe_refund_id = None
        a.stripe_charge_id = None
        a.refund_amount_cents = None
    elif a.status != "pending":
        raise HTTPException(status_code=400, detail="Appeal is no longer pending or in settlement")
    a.status = "rejected"
    a.admin_id = admin.id
    a.admin_note = (body.admin_note or "").strip() or None
    a.decided_at = datetime.utcnow()
    db.commit()
    log_admin_action(
        db,
        admin.id,
        admin.email,
        "cancellation_appeal.reject",
        "cancellation_appeal",
        str(a.id),
        {"tenant_id": str(a.tenant_id)},
        request.client.host if request.client else None,
    )
    return {"ok": True, "appeal": _serialize_appeal_row(db, a)}


@router.post("/cancellation-appeals/{appeal_id}/accept")
def accept_appeal_deprecated(
    appeal_id: UUID,
    admin: AdminUser = Depends(require_permission("billing")),
):
    _ = (appeal_id, admin)
    raise HTTPException(
        status_code=410,
        detail=(
            "This endpoint is retired. Use POST .../accept-continue to start settlement, "
            "then complete refund and access on the settlement page."
        ),
    )


@router.post("/cancellation-appeals/{appeal_id}/accept-continue")
def accept_appeal_continue(
    appeal_id: UUID,
    request: Request,
    admin: AdminUser = Depends(require_permission("billing")),
    db: Session = Depends(get_db),
):
    a = db.query(CancellationAppeal).filter(CancellationAppeal.id == appeal_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Appeal not found")
    if a.status != "pending":
        raise HTTPException(status_code=400, detail="Appeal is no longer pending")
    try:
        result = accept_appeal_continue_to_settlement(db, a, admin)
        db.commit()
        db.refresh(a)
    except ValueError as ve:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(ve)) from ve
    log_admin_action(
        db,
        admin.id,
        admin.email,
        "cancellation_appeal.accept_continue",
        "cancellation_appeal",
        str(a.id),
        {"tenant_id": str(a.tenant_id)},
        request.client.host if request.client else None,
    )
    return {"ok": True, "appeal": _serialize_appeal_row(db, a), **result}


class ReleaseFundsBody(BaseModel):
    refund_amount_cents: Optional[int] = Field(None, ge=1)


@router.post("/cancellation-appeals/{appeal_id}/release-funds")
def release_funds(
    appeal_id: UUID,
    body: ReleaseFundsBody,
    request: Request,
    admin: AdminUser = Depends(require_permission("billing")),
    db: Session = Depends(get_db),
):
    a = db.query(CancellationAppeal).filter(CancellationAppeal.id == appeal_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Appeal not found")
    try:
        result = release_appeal_funds(db, a, refund_amount_cents=body.refund_amount_cents)
        db.commit()
        db.refresh(a)
    except ValueError as ve:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(ve)) from ve
    log_admin_action(
        db,
        admin.id,
        admin.email,
        "cancellation_appeal.release_funds",
        "cancellation_appeal",
        str(a.id),
        result,
        request.client.host if request.client else None,
    )
    return {"ok": True, "appeal": _serialize_appeal_row(db, a), "stripe": result}


@router.post("/cancellation-appeals/{appeal_id}/complete-funds-no-refund")
def complete_funds_no_refund(
    appeal_id: UUID,
    request: Request,
    admin: AdminUser = Depends(require_permission("billing")),
    db: Session = Depends(get_db),
):
    """Step 2 without Stripe refund - mark section complete only."""
    a = db.query(CancellationAppeal).filter(CancellationAppeal.id == appeal_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Appeal not found")
    try:
        result = complete_appeal_funds_no_refund(db, a)
        db.commit()
        db.refresh(a)
    except ValueError as ve:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(ve)) from ve
    log_admin_action(
        db,
        admin.id,
        admin.email,
        "cancellation_appeal.complete_funds_no_refund",
        "cancellation_appeal",
        str(a.id),
        result,
        request.client.host if request.client else None,
    )
    return {"ok": True, "appeal": _serialize_appeal_row(db, a), "stripe": result}


class RevokeAccessBody(BaseModel):
    confirm: bool = Field(..., description="Must be true to revoke tenant access")


@router.post("/cancellation-appeals/{appeal_id}/revoke-access")
def revoke_access(
    appeal_id: UUID,
    body: RevokeAccessBody,
    request: Request,
    admin: AdminUser = Depends(require_permission("billing")),
    db: Session = Depends(get_db),
):
    if not body.confirm:
        raise HTTPException(status_code=400, detail="confirm must be true")
    a = db.query(CancellationAppeal).filter(CancellationAppeal.id == appeal_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Appeal not found")
    if a.status == "accepted":
        return {"ok": True, "appeal": _serialize_appeal_row(db, a), "result": {"already_done": True}}
    try:
        result = revoke_appeal_access(db, a)
        db.commit()
        db.refresh(a)
    except ValueError as ve:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(ve)) from ve
    log_admin_action(
        db,
        admin.id,
        admin.email,
        "cancellation_appeal.revoke_access",
        "cancellation_appeal",
        str(a.id),
        result,
        request.client.host if request.client else None,
    )
    return {"ok": True, "appeal": _serialize_appeal_row(db, a), "result": result}
