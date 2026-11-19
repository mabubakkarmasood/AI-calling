"""Sync demo tenant app login from DEMO_OWNER_EMAIL / DEMO_OWNER_PASSWORD in settings."""
from __future__ import annotations

import logging
from uuid import UUID

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.tenant import Tenant
from app.models.user import User
from app.utils.auth_utils import hash_password

logger = logging.getLogger(__name__)


def sync_demo_owner_user(db: Session) -> bool:
    """
    Create or update the main-app user for the website demo tenant.
    Returns True if a user row was created or updated.
    """
    settings = get_settings()
    tenant_raw = (settings.DEMO_TENANT_ID or "").strip()
    email = (settings.DEMO_OWNER_EMAIL or "").strip().lower()
    password = settings.DEMO_OWNER_PASSWORD or ""

    if not tenant_raw or not email or not password:
        return False

    try:
        tenant_id = UUID(tenant_raw)
    except ValueError:
        logger.warning("DEMO_TENANT_ID is not a valid UUID; skipping demo owner sync")
        return False

    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        logger.warning("Demo tenant %s not found; skipping demo owner sync", tenant_id)
        return False

    taken = (
        db.query(User)
        .filter(User.email == email, User.tenant_id != tenant_id)
        .first()
    )
    if taken:
        logger.warning(
            "DEMO_OWNER_EMAIL %s is already used on another tenant; skipping demo owner sync",
            email,
        )
        return False

    user = db.query(User).filter(User.tenant_id == tenant_id, User.email == email).first()
    if not user:
        user = (
            db.query(User)
            .filter(User.tenant_id == tenant_id)
            .order_by(User.created_at.asc())
            .first()
        )

    pwd_hash = hash_password(password)

    if user:
        user.email = email
        user.password_hash = pwd_hash
        user.full_platform_access = True
        user.email_verified = True
        user.is_active = True
        user.role = user.role or "admin"
        if not user.full_name:
            user.full_name = "Advancall Website Demo"
        db.add(user)
        db.commit()
        logger.info("Updated demo tenant login email for tenant %s", tenant_id)
        return True

    db.add(
        User(
            tenant_id=tenant_id,
            email=email,
            password_hash=pwd_hash,
            full_name="Advancall Website Demo",
            role="admin",
            email_verified=True,
            is_active=True,
            full_platform_access=True,
        )
    )
    db.commit()
    logger.info("Created demo tenant login %s", email)
    return True
