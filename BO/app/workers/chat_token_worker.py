"""Periodic chat token maintenance (subscription expiry sweep)."""
from __future__ import annotations

import logging

from app.database import SessionLocal
from app.models.tenant import Tenant
from app.services.chat_token_service import ChatTokenService
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="chat_token.expire_subscription_tokens_all")
def expire_subscription_tokens_all() -> dict:
    """Daily sweep: expire unused subscription tokens whose billing period ended."""
    db = SessionLocal()
    expired_tenants = 0
    try:
        tenants = db.query(Tenant).filter(Tenant.is_active == True).all()
        svc = ChatTokenService(db)
        for tenant in tenants:
            try:
                if svc.maybe_expire_subscription_tokens(tenant.id):
                    expired_tenants += 1
            except Exception as exc:
                logger.warning("token expiry failed for tenant %s: %s", tenant.id, exc)
        return {"expired_tenants": expired_tenants, "checked": len(tenants)}
    finally:
        db.close()
