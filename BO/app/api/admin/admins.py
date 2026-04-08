"""Admin management - CRUD for platform admins (super_admin only)."""
from typing import Optional, List
from uuid import UUID
from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.admin_user import AdminUser
from app.utils.auth_utils import hash_password
from app.utils.admin_auth import get_current_admin
from app.utils.audit import log_admin_action

router = APIRouter()


class AdminCreate(BaseModel):
    email: str
    password: str
    full_name: str
    role: str = "admin"
    permissions: List[str] = []


class AdminUpdate(BaseModel):
    full_name: Optional[str] = None
    role: Optional[str] = None
    permissions: Optional[List[str]] = None
    is_active: Optional[bool] = None


def require_super_admin(admin: AdminUser = Depends(get_current_admin)):
    if admin.role != "super_admin":
        raise HTTPException(status_code=403, detail="Super admin required")
    return admin


@router.get("")
def list_admins(
    admin: AdminUser = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    admins = db.query(AdminUser).all()
    return [{"id": str(a.id), "email": a.email, "full_name": a.full_name,
             "role": a.role, "permissions": a.permissions or [], "is_active": a.is_active} for a in admins]


@router.post("", status_code=201)
def create_admin(
    data: AdminCreate,
    request: Request,
    admin: AdminUser = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    if db.query(AdminUser).filter(AdminUser.email == data.email).first():
        raise HTTPException(status_code=400, detail="Email already registered")
    new_admin = AdminUser(
        email=data.email, password_hash=hash_password(data.password),
        full_name=data.full_name, role=data.role, permissions=data.permissions,
    )
    db.add(new_admin)
    db.commit()
    log_admin_action(db, admin.id, admin.email, "admin.create", "admin", str(new_admin.id),
                     {"email": data.email, "role": data.role}, request.client.host if request.client else None)
    return {"id": str(new_admin.id), "email": new_admin.email}


@router.put("/{admin_id}")
def update_admin(
    admin_id: UUID,
    data: AdminUpdate,
    request: Request,
    admin: AdminUser = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    target = db.query(AdminUser).filter(AdminUser.id == admin_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Admin not found")
    changes = data.model_dump(exclude_unset=True)
    for k, v in changes.items():
        setattr(target, k, v)
    db.commit()
    log_admin_action(db, admin.id, admin.email, "admin.update", "admin", str(admin_id),
                     changes, request.client.host if request.client else None)
    return {"status": "ok"}


@router.delete("/{admin_id}")
def delete_admin(
    admin_id: UUID,
    request: Request,
    admin: AdminUser = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    if str(admin.id) == str(admin_id):
        raise HTTPException(status_code=400, detail="Cannot delete yourself")
    target = db.query(AdminUser).filter(AdminUser.id == admin_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Admin not found")
    db.delete(target)
    db.commit()
    log_admin_action(db, admin.id, admin.email, "admin.delete", "admin", str(admin_id),
                     {"email": target.email}, request.client.host if request.client else None)
    return {"status": "ok"}
