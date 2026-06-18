"""Main-app subscription access (paid plan required; cancellation revoke blocks app)."""
from __future__ import annotations

from fastapi import Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.tenant import Tenant
from app.models.user import User
from app.services.cancellation_accept import tenant_has_revoked_cancellation_access
from app.services.feature_usage_registry import tenant_has_active_paid_plan
from app.utils.auth_utils import get_current_user
from app.utils.full_platform import user_has_full_platform_access


def subscription_access_revoked(db: Session, tenant: Tenant | None) -> bool:
    if not tenant:
        return False
    return tenant_has_revoked_cancellation_access(db, tenant.id)


def user_has_main_app_access(db: Session, user: User) -> bool:
    if user_has_full_platform_access(user):
        return True
    tenant = db.query(Tenant).filter(Tenant.id == user.tenant_id).first()
    if not tenant:
        return False
    if subscription_access_revoked(db, tenant):
        return False
    return tenant_has_active_paid_plan(tenant)


def build_user_subscription_fields(db: Session, user: User) -> dict:
    tenant = db.query(Tenant).filter(Tenant.id == user.tenant_id).first()
    plan = (tenant.subscription_plan or "free") if tenant else "free"
    revoked = subscription_access_revoked(db, tenant)
    fpa = user_has_full_platform_access(user)
    requires_plan = (not fpa) and (revoked or (plan or "free").strip().lower() == "free")
    return {
        "subscription_plan": plan,
        "subscription_access_revoked": revoked,
        "full_platform_access": fpa,
        "requires_plan_selection": requires_plan,
    }


def require_main_app_access(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> User:
    """Block app APIs for cancelled/revoked tenants and unpaid free accounts."""
    if user_has_main_app_access(db, current_user):
        return current_user
    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    if tenant and subscription_access_revoked(db, tenant):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your subscription was cancelled. Choose a package to continue.",
        )
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Choose a package to access the app.",
    )
