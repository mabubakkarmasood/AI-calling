"""Admin authentication and permission checks."""
from datetime import datetime, timedelta
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models.admin_user import AdminUser
settings = get_settings()
admin_security = HTTPBearer()


def create_admin_token(admin_id: str) -> str:
    to_encode = {"sub": admin_id, "type": "admin"}
    expire = datetime.utcnow() + timedelta(hours=24)
    to_encode["exp"] = expire
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def get_current_admin(
    credentials: HTTPAuthorizationCredentials = Depends(admin_security),
    db: Session = Depends(get_db),
) -> AdminUser:
    try:
        payload = jwt.decode(
            credentials.credentials,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
        )
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if payload.get("type") != "admin":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token type",
        )
    admin_id = payload.get("sub")
    if not admin_id:
        raise HTTPException(status_code=401, detail="Invalid token payload")
    admin = db.query(AdminUser).filter(AdminUser.id == admin_id).first()
    if not admin:
        raise HTTPException(status_code=401, detail="Admin not found")
    if not admin.is_active:
        raise HTTPException(status_code=403, detail="Admin account deactivated")
    return admin


# Permission aliases for admin UI consistency
PERMISSION_ALIASES = {
    "plans": ["plans", "billing"],
    "billing": ["billing", "plans"],
    "calls": ["calls", "monitoring"],
    "integrations": ["integrations", "system"],
    "tenants": ["tenants", "system"],
    "system": ["system"],
}


def require_permission(permission: str):
    """Dependency: admin must have permission or be super_admin."""
    def checker(admin: AdminUser = Depends(get_current_admin)):
        if admin.role == "super_admin":
            return admin
        perms = admin.permissions or []
        allowed = [permission]
        if permission in PERMISSION_ALIASES:
            allowed = PERMISSION_ALIASES[permission]
        if not any(p in perms for p in allowed):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permission required: {permission}",
            )
        return admin
    return checker
