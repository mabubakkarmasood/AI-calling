"""Delete chat messages older than retention window (keep contacts/conversations)."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta

from app.database import SessionLocal
from app.models.chat_conversation import ChatMessage
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)

RETENTION_DAYS = 14


@celery_app.task(name="chat.retention_purge_old_messages")
def purge_old_chat_messages(retention_days: int = RETENTION_DAYS) -> dict:
    cutoff = datetime.utcnow() - timedelta(days=max(1, retention_days))
    db = SessionLocal()
    try:
        deleted = (
            db.query(ChatMessage)
            .filter(ChatMessage.created_at < cutoff)
            .delete(synchronize_session=False)
        )
        db.commit()
        logger.info("Chat retention: deleted %s messages older than %s", deleted, cutoff.isoformat())
        return {"deleted_messages": deleted, "cutoff": cutoff.isoformat()}
    except Exception as exc:
        db.rollback()
        logger.error("Chat retention purge failed: %s", exc, exc_info=True)
        raise
    finally:
        db.close()
