"""Bundled dashboard reads, secondary context, and ML train panel."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.models.chat_analytics_event import ChatAnalyticsEvent
from app.models.chat_ml_model import ChatMlModel
from app.models.chat_project import ChatProject
from app.services.analytics_time_range import build_time_series, resolve_time_range
from app.services.chat_analytics_read_service import (
    get_conversation_types,
    get_live_trending,
    get_predictions,
    get_recommended_actions,
    get_zero_result_keywords,
)
from app.services.chat_analytics_service import (
    LGBM_MIN_UNIQUE_NUMBERS,
    _engine_status,
    get_analysis_keywords,
    get_analysis_overview,
    get_analytics_health,
)
from app.services.chat_ml_service import LGB_AVAILABLE, get_active_model

TRAIN_COOLDOWN_MINUTES = 60
TRAIN_DURATION_ESTIMATE = "5-15 minutes"


def get_secondary_context(
    db: Session,
    project_id: UUID,
    *,
    phone: str | None = None,
    session_id: str | None = None,
    limit: int = 20,
) -> dict[str, Any]:
    """Summary from secondary analytics when primary messages were purged."""
    q = db.query(ChatAnalyticsEvent).filter(ChatAnalyticsEvent.chat_project_id == project_id)
    if phone:
        q = q.filter(ChatAnalyticsEvent.customer_phone == phone)
    elif session_id:
        q = q.filter(ChatAnalyticsEvent.session_id == session_id)
    else:
        return {"events": [], "top_keywords": [], "summary": None}

    rows = q.order_by(ChatAnalyticsEvent.created_at.desc()).limit(limit).all()
    if not rows:
        return {"events": [], "top_keywords": [], "summary": None}

    from collections import Counter

    kw_counts: Counter[str] = Counter()
    product_ids: Counter[str] = Counter()
    for r in rows:
        if r.primary_keyword:
            kw_counts[r.primary_keyword] += 1
        if isinstance(r.product_ids, list):
            for pid in r.product_ids:
                product_ids[str(pid)] += 1

    return {
        "top_keywords": [{"keyword": k, "count": c} for k, c in kw_counts.most_common(10)],
        "top_products": [{"product_id": p, "count": c} for p, c in product_ids.most_common(10)],
        "recent_events": [
            {
                "at": r.created_at.isoformat() if r.created_at else None,
                "type": r.conversation_type,
                "keyword": r.primary_keyword,
                "products_shown": r.products_shown_count,
            }
            for r in rows[:10]
        ],
        "message_count_in_analytics": len(rows),
    }


def get_ml_panel(db: Session, project: ChatProject) -> dict[str, Any]:
    engine = _engine_status(db, project.id)
    active = get_active_model(db, project.id)
    unique_analytics = int(engine.get("unique_whatsapp_numbers_analytics", 0))
    unique_chats = int(engine.get("unique_whatsapp_numbers_chats", 0))
    unique_display = max(unique_analytics, unique_chats)
    eligible = unique_analytics >= LGBM_MIN_UNIQUE_NUMBERS and not project.analytics_force_rules_only

    status = project.analytics_last_train_status or ("idle" if active else "collecting")
    if not eligible and not active:
        status = "collecting"

    next_scheduled = None
    if project.analytics_train_schedule and project.analytics_train_schedule != "off":
        try:
            tz = ZoneInfo(project.analytics_train_timezone or "UTC")
            now_local = datetime.now(tz)
            hh, mm = (project.analytics_train_time or "02:00").split(":")
            candidate = now_local.replace(hour=int(hh), minute=int(mm), second=0, microsecond=0)
            if candidate <= now_local:
                candidate += timedelta(days=1 if project.analytics_train_schedule == "daily" else 7)
            next_scheduled = candidate.isoformat()
        except Exception:
            next_scheduled = None

    cooldown_remaining = 0
    if project.analytics_last_train_started_at:
        elapsed = datetime.utcnow() - project.analytics_last_train_started_at
        remain = TRAIN_COOLDOWN_MINUTES * 60 - elapsed.total_seconds()
        cooldown_remaining = max(0, int(remain // 60))

    return {
        "lightgbm_available": LGB_AVAILABLE,
        "eligible": eligible,
        "unique_numbers": unique_display,
        "unique_numbers_analytics": unique_analytics,
        "unique_numbers_chats": unique_chats,
        "threshold": LGBM_MIN_UNIQUE_NUMBERS,
        "progress_pct": min(100, round(100 * unique_display / LGBM_MIN_UNIQUE_NUMBERS, 1)) if LGBM_MIN_UNIQUE_NUMBERS else 0,
        "active_model_version": active.version if active else None,
        "active_model_metrics": active.metrics if active else None,
        "train_status": status,
        "last_train_started_at": project.analytics_last_train_started_at.isoformat() if project.analytics_last_train_started_at else None,
        "last_train_finished_at": project.analytics_last_train_finished_at.isoformat() if project.analytics_last_train_finished_at else None,
        "last_train_message": project.analytics_last_train_message,
        "train_schedule": project.analytics_train_schedule or "daily",
        "train_time": project.analytics_train_time or "02:00",
        "train_timezone": project.analytics_train_timezone or "UTC",
        "next_scheduled_train": next_scheduled,
        "train_duration_estimate": TRAIN_DURATION_ESTIMATE,
        "cooldown_remaining_minutes": cooldown_remaining,
        "can_train_now": eligible and LGB_AVAILABLE and cooldown_remaining == 0 and status != "running",
        **engine,
    }


def update_train_schedule(
    db: Session,
    project: ChatProject,
    *,
    schedule: str | None = None,
    train_time: str | None = None,
    timezone: str | None = None,
) -> dict[str, Any]:
    if schedule is not None and schedule in ("off", "daily", "weekly"):
        project.analytics_train_schedule = schedule
    if train_time is not None:
        project.analytics_train_time = train_time[:8]
    if timezone is not None:
        project.analytics_train_timezone = timezone[:64]
    db.commit()
    db.refresh(project)
    return get_ml_panel(db, project)


def mark_train_started(db: Session, project_id: UUID) -> None:
    project = db.query(ChatProject).filter(ChatProject.id == project_id).first()
    if not project:
        return
    project.analytics_last_train_started_at = datetime.utcnow()
    project.analytics_last_train_status = "running"
    project.analytics_last_train_message = "Training in progress..."
    db.commit()


def mark_train_finished(db: Session, project_id: UUID, *, success: bool, message: str) -> None:
    project = db.query(ChatProject).filter(ChatProject.id == project_id).first()
    if not project:
        return
    project.analytics_last_train_finished_at = datetime.utcnow()
    project.analytics_last_train_status = "success" if success else "failed"
    project.analytics_last_train_message = message[:2000]
    db.commit()


def get_dashboard(
    db: Session,
    project: ChatProject,
    *,
    range_preset: str | None = None,
    from_dt: datetime | None = None,
    to_dt: datetime | None = None,
    channel: str | None = None,
    keyword_page: int = 1,
    keyword_page_size: int = 25,
) -> dict[str, Any]:
    start, end, preset = resolve_time_range(
        range_preset=range_preset,
        from_dt=from_dt,
        to_dt=to_dt,
        project_created_at=project.created_at,
    )

    health = get_analytics_health(db, project.id)
    if health["needs_backfill"]:
        try:
            from app.workers.chat_analytics_worker import analytics_backfill_project

            analytics_backfill_project.delay(str(project.id))
            health = {**health, "backfill_queued": True}
        except Exception:
            health = {**health, "backfill_queued": False, "backfill_deferred": True}

    ch = (channel or "").strip().lower()
    q = db.query(ChatAnalyticsEvent).filter(
        ChatAnalyticsEvent.chat_project_id == project.id,
        ChatAnalyticsEvent.created_at >= start,
        ChatAnalyticsEvent.created_at <= end,
    )
    if ch in ("embed", "whatsapp"):
        q = q.filter(ChatAnalyticsEvent.channel == ch)
    rows = q.all()

    overview = get_analysis_overview(
        db, project.id, from_dt=start, to_dt=end, channel=channel, rows=rows,
    )
    live = get_live_trending(db, project.id)
    overview["live_trending_24h"] = live["trending_24h"]
    overview["new_terms_this_week"] = live["new_terms_this_week"]
    overview["range_preset"] = preset
    overview["time_series"] = build_time_series(rows, start=start, end=end, preset=preset)

    keywords = get_analysis_keywords(
        db,
        project.id,
        from_dt=start,
        to_dt=end,
        channel=channel,
        page=keyword_page,
        page_size=keyword_page_size,
        rows=rows,
    )
    types = get_conversation_types(
        db, project.id, from_dt=start, to_dt=end, channel=channel, rows=rows, overview=overview,
    )
    zero = get_zero_result_keywords(db, project.id, limit=15, from_dt=start, to_dt=end, rows=rows)
    actions = get_recommended_actions(db, project.id)
    predictions = get_predictions(db, project.id)
    ml_panel = get_ml_panel(db, project)

    return {
        "project_id": str(project.id),
        "project_name": project.company_name,
        "range_preset": preset,
        "from": start.isoformat(),
        "to": end.isoformat(),
        "overview": overview,
        "keywords": keywords,
        "conversation_types": types,
        "zero_result_keywords": zero.get("zero_result_keywords", []),
        "recommended_actions": actions.get("actions", []),
        "predictions": predictions,
        "ml_panel": ml_panel,
        "health": health,
        "refreshed_at": datetime.utcnow().isoformat(),
    }
