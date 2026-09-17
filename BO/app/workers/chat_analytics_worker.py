"""Celery workers: analytics retention, rollups, ML training, backfill."""
from __future__ import annotations

import logging
import uuid
from datetime import datetime

from app.database import SessionLocal
from app.models.chat_project import ChatProject
from app.services.chat_analytics_aggregation_service import (
    purge_old_analytics_events,
    run_all_project_aggregations,
)
from app.services.chat_analytics_dashboard_service import mark_train_finished, mark_train_started
from app.services.chat_ml_service import apply_ml_scores_to_numbers, train_project_model
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="chat.analytics_retention_purge")
def analytics_retention_purge() -> dict:
    db = SessionLocal()
    try:
        return purge_old_analytics_events(db)
    finally:
        db.close()


@celery_app.task(name="chat.analytics_nightly_aggregations")
def analytics_nightly_aggregations() -> dict:
    db = SessionLocal()
    try:
        result = run_all_project_aggregations(db)
        for pid_row in db.query(ChatProject.id).filter(ChatProject.status == "active").all():
            apply_ml_scores_to_numbers(db, pid_row[0])
        return result
    finally:
        db.close()

@celery_app.task(name="chat.analytics_train_project")
def analytics_train_project(project_id: str) -> dict:
    """Manual or scheduled train for one chat project."""
    db = SessionLocal()
    try:
        pid = uuid.UUID(project_id)
        mark_train_started(db, pid)
        outcome = train_project_model(db, pid)
        success = outcome.get("status") == "trained"
        if success:
            apply_ml_scores_to_numbers(db, pid)
        msg = outcome.get("reason") or outcome.get("status") or "done"
        if success:
            msg = f"Model v{outcome.get('version')} promoted (holdout {outcome.get('holdout_acc')})"
        mark_train_finished(db, pid, success=success, message=str(msg))
        return {"project_id": project_id, **outcome}
    except Exception as exc:
        mark_train_finished(db, uuid.UUID(project_id), success=False, message=str(exc))
        logger.error("train project failed: %s", exc, exc_info=True)
        raise
    finally:
        db.close()


@celery_app.task(name="chat.analytics_train_lightgbm")
def analytics_train_lightgbm() -> dict:
    db = SessionLocal()
    trained: list[dict] = []
    try:
        for pid_row in db.query(ChatProject.id).filter(ChatProject.status == "active").all():
            outcome = train_project_model(db, pid_row[0])
            if outcome.get("status") == "trained":
                apply_ml_scores_to_numbers(db, pid_row[0])
            trained.append({"project_id": str(pid_row[0]), **outcome})
        return {"projects": trained}
    finally:
        db.close()


@celery_app.task(name="chat.analytics_backfill_all")
def analytics_backfill_all() -> dict:
    """Backfill analytics for every project that has chat history but missing events."""
    db = SessionLocal()
    try:
        from app.services.chat_analytics_service import get_analytics_health, run_analytics_backfill

        results: list[dict] = []
        for pid_row in db.query(ChatProject.id).filter(ChatProject.status == "active").all():
            pid = pid_row[0]
            health = get_analytics_health(db, pid)
            if not health["needs_backfill"]:
                continue
            outcome = run_analytics_backfill(db, pid)
            results.append({"project_id": str(pid), **outcome})
        return {"projects_backfilled": len(results), "projects": results}
    finally:
        db.close()


@celery_app.task(name="chat.analytics_backfill_project")
def analytics_backfill_project(project_id: str, limit: int = 10000) -> dict:
    """Optional backfill from existing chat messages + shopping_context."""
    db = SessionLocal()
    try:
        pid = uuid.UUID(project_id)
        from app.services.chat_analytics_service import run_analytics_backfill

        return run_analytics_backfill(db, pid, limit=limit)
    except Exception as exc:
        logger.error("analytics backfill failed: %s", exc, exc_info=True)
        raise
    finally:
        db.close()
