"""Admin promo codes CRUD."""
from typing import Optional
from uuid import UUID
from datetime import datetime
from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.admin_user import AdminUser
from app.models.promo_code import PromoCode
from app.utils.admin_auth import require_permission
from app.utils.audit import log_admin_action

router = APIRouter()


class PromoCreate(BaseModel):
    code: str
    discount_type: str
    discount_value: float
    usage_limit: Optional[int] = None
    valid_from: Optional[datetime] = None
    valid_until: Optional[datetime] = None


class PromoUpdate(BaseModel):
    discount_type: Optional[str] = None
    discount_value: Optional[float] = None
    usage_limit: Optional[int] = None
    valid_from: Optional[datetime] = None
    valid_until: Optional[datetime] = None
    is_active: Optional[bool] = None


@router.get("")
def list_promos(
    admin: AdminUser = Depends(require_permission("promos")),
    db: Session = Depends(get_db),
):
    promos = db.query(PromoCode).order_by(PromoCode.created_at.desc()).all()
    return [{"id": str(p.id), "code": p.code, "discount_type": p.discount_type,
             "discount_value": p.discount_value, "usage_limit": p.usage_limit,
             "used_count": p.used_count, "valid_from": p.valid_from.isoformat() if p.valid_from else None,
             "valid_until": p.valid_until.isoformat() if p.valid_until else None,
             "is_active": p.is_active} for p in promos]


@router.post("", status_code=201)
def create_promo(
    data: PromoCreate,
    request: Request,
    admin: AdminUser = Depends(require_permission("promos")),
    db: Session = Depends(get_db),
):
    if db.query(PromoCode).filter(PromoCode.code == data.code.upper()).first():
        raise HTTPException(status_code=400, detail=f"Promo code '{data.code}' already exists")
    promo = PromoCode(
        code=data.code.upper(), discount_type=data.discount_type,
        discount_value=data.discount_value, usage_limit=data.usage_limit,
        valid_from=data.valid_from, valid_until=data.valid_until,
    )
    db.add(promo)
    db.commit()
    log_admin_action(db, admin.id, admin.email, "promo.create", "promo", str(promo.id),
                     {"code": promo.code}, request.client.host if request.client else None)
    return {"id": str(promo.id), "code": promo.code}


@router.put("/{promo_id}")
def update_promo(
    promo_id: UUID,
    data: PromoUpdate,
    request: Request,
    admin: AdminUser = Depends(require_permission("promos")),
    db: Session = Depends(get_db),
):
    promo = db.query(PromoCode).filter(PromoCode.id == promo_id).first()
    if not promo:
        raise HTTPException(status_code=404, detail="Promo not found")
    changes = data.model_dump(exclude_unset=True)
    for k, v in changes.items():
        setattr(promo, k, v)
    db.commit()
    log_admin_action(db, admin.id, admin.email, "promo.update", "promo", str(promo_id),
                     changes, request.client.host if request.client else None)
    return {"status": "ok"}


@router.delete("/{promo_id}")
def delete_promo(
    promo_id: UUID,
    request: Request,
    admin: AdminUser = Depends(require_permission("promos")),
    db: Session = Depends(get_db),
):
    promo = db.query(PromoCode).filter(PromoCode.id == promo_id).first()
    if not promo:
        raise HTTPException(status_code=404, detail="Promo not found")
    db.delete(promo)
    db.commit()
    log_admin_action(db, admin.id, admin.email, "promo.delete", "promo", str(promo_id),
                     {"code": promo.code}, request.client.host if request.client else None)
    return {"status": "ok"}
