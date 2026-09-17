"""CRUD for configurable billing period lengths (Modules -> renewals; drives packages, promos, checkout)."""
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, Field
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.admin_user import AdminUser
from app.models.billing_period import BillingPeriod
from app.utils.admin_auth import require_permission
from app.utils.audit import log_admin_action

router = APIRouter()


class BillingPeriodOut(BaseModel):
    id: str
    months: int
    label: Optional[str] = None
    sort_order: int = 0
    is_active: bool = True

    class Config:
        from_attributes = True


class BillingPeriodCreate(BaseModel):
    months: int = Field(
        ...,
        ge=1,
        le=60,
        description="Stripe interval_count (months). Include 1 for an explicit monthly renewal row, or 2-60 for multi-month terms.",
    )
    label: Optional[str] = Field(None, max_length=120)
    sort_order: int = 0
    is_active: bool = True


class BillingPeriodUpdate(BaseModel):
    months: Optional[int] = Field(None, ge=1, le=60)
    label: Optional[str] = Field(None, max_length=120)
    sort_order: Optional[int] = None
    is_active: Optional[bool] = None


@router.get("")
def list_billing_periods(
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    rows: List[BillingPeriod] = (
        db.query(BillingPeriod).order_by(BillingPeriod.sort_order, BillingPeriod.months).all()
    )
    return {
        "count": len(rows),
        "periods": [
            BillingPeriodOut(
                id=str(r.id),
                months=r.months,
                label=r.label,
                sort_order=r.sort_order or 0,
                is_active=bool(r.is_active),
            )
            for r in rows
        ],
    }


@router.post("", status_code=201)
def create_billing_period(
    data: BillingPeriodCreate,
    request: Request,
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    if db.query(BillingPeriod).filter(BillingPeriod.months == data.months).first():
        raise HTTPException(status_code=400, detail=f"A billing period of {data.months} months already exists")
    row = BillingPeriod(
        months=data.months,
        label=(data.label or "").strip() or None,
        sort_order=data.sort_order,
        is_active=data.is_active,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    log_admin_action(
        db,
        admin.id,
        admin.email,
        "billing_period.create",
        "billing_period",
        str(row.id),
        {"months": data.months},
        request.client.host if request.client else None,
    )
    return BillingPeriodOut(
        id=str(row.id),
        months=row.months,
        label=row.label,
        sort_order=row.sort_order or 0,
        is_active=bool(row.is_active),
    )


@router.patch("/{period_id}")
def update_billing_period(
    period_id: UUID,
    data: BillingPeriodUpdate,
    request: Request,
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    row = db.query(BillingPeriod).filter(BillingPeriod.id == period_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Billing period not found")
    changes = data.model_dump(exclude_unset=True)
    if "months" in changes and changes["months"] != row.months:
        other = db.query(BillingPeriod).filter(BillingPeriod.months == changes["months"]).first()
        if other:
            raise HTTPException(status_code=400, detail="That month value is already in use")
    for k, v in changes.items():
        setattr(row, k, v)
    db.commit()
    db.refresh(row)
    log_admin_action(
        db,
        admin.id,
        admin.email,
        "billing_period.update",
        "billing_period",
        str(period_id),
        changes,
        request.client.host if request.client else None,
    )
    return BillingPeriodOut(
        id=str(row.id),
        months=row.months,
        label=row.label,
        sort_order=row.sort_order or 0,
        is_active=bool(row.is_active),
    )


@router.delete("/{period_id}", status_code=204)
def delete_billing_period(
    period_id: UUID,
    request: Request,
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    row = db.query(BillingPeriod).filter(BillingPeriod.id == period_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Billing period not found")
    db.delete(row)
    db.commit()
    log_admin_action(
        db,
        admin.id,
        admin.email,
        "billing_period.delete",
        "billing_period",
        str(period_id),
        {},
        request.client.host if request.client else None,
    )
    return None
