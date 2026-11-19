"""Detect whether Celery workers are available for background jobs."""
import logging

logger = logging.getLogger(__name__)


def celery_workers_online(timeout: float = 1.5) -> bool:
    """
    Return True if at least one Celery worker responds to inspect.ping().
    False when Redis is down, no workers are running, or inspect times out.
    """
    try:
        from app.workers.celery_app import celery_app

        inspect = celery_app.control.inspect(timeout=timeout)
        if not inspect:
            return False
        ping = inspect.ping()
        return bool(ping)
    except Exception as e:
        logger.debug("Celery worker inspect failed: %s", e)
        return False


def campaign_should_use_celery() -> bool:
    from app.config import get_settings

    settings = get_settings()
    if not getattr(settings, "CAMPAIGN_USE_CELERY", True):
        return False
    return celery_workers_online()
