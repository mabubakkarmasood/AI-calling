"""Admin authentication endpoints."""
from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.admin_user import AdminUser
from app.utils.admin_auth import get_current_admin, create_admin_token

router = APIRouter()


class AdminLoginRequest(BaseModel):
    email: str
    password: str


class AdminLoginResponse(BaseModel):
    access_token: str
    admin: dict


@router.post("/login", response_model=AdminLoginResponse)
def admin_login(req: AdminLoginRequest, db: Session = Depends(get_db)):
    email_norm = (req.email or "").strip().lower()
    admin = db.query(AdminUser).filter(AdminUser.email == email_norm).first()
    if not admin:
        raise HTTPException(status_code=401, detail="Invalid email or password")
    if not admin.is_active:
        raise HTTPException(status_code=403, detail="Admin account deactivated")
    from app.utils.auth_utils import verify_password
    if not verify_password(req.password, admin.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    token = create_admin_token(str(admin.id))
    return AdminLoginResponse(
        access_token=token,
        admin={
            "id": str(admin.id),
            "email": admin.email,
            "full_name": admin.full_name,
            "role": admin.role,
            "permissions": admin.permissions or [],
        },
    )


@router.get("/me")
def admin_me(admin: AdminUser = Depends(get_current_admin)):
    return {
        "id": str(admin.id),
        "email": admin.email,
        "full_name": admin.full_name,
        "role": admin.role,
        "permissions": admin.permissions or [],
    }
