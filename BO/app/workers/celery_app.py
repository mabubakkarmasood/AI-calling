from celery import Celery
from app.config import get_settings

settings = get_settings()

celery_app = Celery(
    "ai_calling",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=[
        "app.workers.call_worker",
        "app.workers.catalog_worker",
        "app.workers.doc_worker",
        "app.workers.faq_worker",
        "app.workers.chat_token_worker",
        "app.workers.chat_retention_worker",
        "app.workers.chat_analytics_worker",
    ],
)

celery_app.conf.beat_schedule = {
    "expire-chat-subscription-tokens-daily": {
        "task": "chat_token.expire_subscription_tokens_all",
        "schedule": 86400.0,
    },
    "purge-old-chat-messages-daily": {
        "task": "chat.retention_purge_old_messages",
        "schedule": 86400.0,
    },
    "purge-analytics-events-daily": {
        "task": "chat.analytics_retention_purge",
        "schedule": 86400.0,
    },
    "analytics-nightly-aggregations": {
        "task": "chat.analytics_nightly_aggregations",
        "schedule": 86400.0,
    },
    "analytics-train-lightgbm-nightly": {
        "task": "chat.analytics_train_lightgbm",
        "schedule": 86400.0,
    },
    "analytics-backfill-hourly": {
        "task": "chat.analytics_backfill_all",
        "schedule": 3600.0,
    },
}

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
)
