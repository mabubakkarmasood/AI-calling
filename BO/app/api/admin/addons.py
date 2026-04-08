"""Admin add-ons CRUD — individual purchasable feature top-ups."""
from typing import Optional
from uuid import UUID
import uuid as uuid_lib
from datetime import datetime
from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.admin_user import AdminUser
from app.models.plan import Addon
from app.utils.admin_auth import require_permission
from app.utils.audit import log_admin_action

router = APIRouter()


class AddonCreate(BaseModel):
    slug: str
    feature_key: str
    name: str
    description: Optional[str] = None
    unit: str                        # calls / messages / leads / tokens / documents / emails
    quantity: int = 100
    price: float = 0
    individual_price: Optional[float] = None
    is_active: bool = True
    sort_order: int = 0


class AddonUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    unit: Optional[str] = None
    quantity: Optional[int] = None
    price: Optional[float] = None
    individual_price: Optional[float] = None
    is_active: Optional[bool] = None
    sort_order: Optional[int] = None


def _addon_dict(a: Addon) -> dict:
    return {
        "id": str(a.id),
        "slug": a.slug,
        "feature_key": a.feature_key,
        "name": a.name,
        "description": a.description,
        "unit": a.unit,
        "quantity": a.quantity,
        "price": a.price,
        "individual_price": a.individual_price,
        "is_active": a.is_active,
        "sort_order": a.sort_order,
        "created_at": a.created_at.isoformat() if a.created_at else None,
    }


@router.get("")
def list_addons(
    admin: AdminUser = Depends(require_permission("plans")),
    db: Session = Depends(get_db),
):
    addons = db.query(Addon).order_by(Addon.sort_order, Addon.feature_key).all()
    return [_addon_dict(a) for a in addons]


@router.post("", status_code=201)
def create_addon(
    data: AddonCreate,
    request: Request,
    admin: AdminUser = Depends(require_permission("plans")),
    db: Session = Depends(get_db),
):
    if db.query(Addon).filter(Addon.slug == data.slug).first():
        raise HTTPException(status_code=400, detail=f"Addon slug '{data.slug}' already exists")
    addon = Addon(
        id=uuid_lib.uuid4(),
        slug=data.slug,
        feature_key=data.feature_key,
        name=data.name,
        description=data.description,
        unit=data.unit,
        quantity=data.quantity,
        price=data.price,
        individual_price=data.individual_price,
        is_active=data.is_active,
        sort_order=data.sort_order,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    db.add(addon)
    db.commit()
    db.refresh(addon)
    log_admin_action(db, admin.id, admin.email, "addon.create", "addon", str(addon.id),
                     {"slug": data.slug}, request.client.host if request.client else None)
    return {"id": str(addon.id), "slug": addon.slug}


@router.put("/{addon_id}")
def update_addon(
    addon_id: UUID,
    data: AddonUpdate,
    request: Request,
    admin: AdminUser = Depends(require_permission("plans")),
    db: Session = Depends(get_db),
):
    addon = db.query(Addon).filter(Addon.id == addon_id).first()
    if not addon:
        raise HTTPException(status_code=404, detail="Addon not found")
    changes = data.model_dump(exclude_unset=True)
    for k, v in changes.items():
        setattr(addon, k, v)
    addon.updated_at = datetime.utcnow()
    db.commit()
    log_admin_action(db, admin.id, admin.email, "addon.update", "addon", str(addon_id),
                     changes, request.client.host if request.client else None)
    return {"status": "ok"}


@router.delete("/{addon_id}")
def delete_addon(
    addon_id: UUID,
    request: Request,
    admin: AdminUser = Depends(require_permission("plans")),
    db: Session = Depends(get_db),
):
    addon = db.query(Addon).filter(Addon.id == addon_id).first()
    if not addon:
        raise HTTPException(status_code=404, detail="Addon not found")
    db.delete(addon)
    db.commit()
    log_admin_action(db, admin.id, admin.email, "addon.delete", "addon", str(addon_id),
                     {"slug": addon.slug}, request.client.host if request.client else None)
    return {"status": "ok"}
