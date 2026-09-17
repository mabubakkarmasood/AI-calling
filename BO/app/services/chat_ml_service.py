"""LightGBM intent scoring per chat project (optional dependency)."""
from __future__ import annotations

import json
import logging
import os
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.chat_analytics_event import ChatAnalyticsEvent
from app.models.chat_analytics_rollup import AnalyticsNumberRollup
from app.models.chat_ml_model import ChatMlModel
from app.models.chat_project import ChatProject
from app.services.chat_analytics_service import (
    LGBM_MIN_SHOP_EVENTS,
    LGBM_MIN_UNIQUE_NUMBERS,
    hybrid_intent_score,
    rule_intent_score,
)

logger = logging.getLogger(__name__)

try:
    import lightgbm as lgb
    import numpy as np

    LGB_AVAILABLE = True
except (ImportError, OSError) as exc:
    LGB_AVAILABLE = False
    lgb = None  # type: ignore
    np = None  # type: ignore
    logger.warning("LightGBM unavailable: %s", exc)

_MODEL_ROOT = Path(os.environ.get("CHAT_ML_MODEL_DIR", "data/chat_ml_models"))
_INFERENCE_CACHE: dict[str, tuple[float, datetime]] = {}
_INFERENCE_TTL_SEC = 600


def _model_dir(project_id: UUID) -> Path:
    path = _MODEL_ROOT / str(project_id)
    path.mkdir(parents=True, exist_ok=True)
    return path


def _confidence_band(score: float, sample_size: int) -> str:
    if sample_size >= 8 and score >= 70:
        return "high"
    if sample_size >= 4 and score >= 45:
        return "medium"
    return "low"


def get_active_model(db: Session, project_id: UUID) -> ChatMlModel | None:
    return (
        db.query(ChatMlModel)
        .filter(
            ChatMlModel.chat_project_id == project_id,
            ChatMlModel.status == "active",
        )
        .order_by(ChatMlModel.version.desc())
        .first()
    )


def _build_training_matrix(db: Session, project_id: UUID) -> tuple[Any, Any, list[str]] | None:
    if not LGB_AVAILABLE:
        return None
    numbers = (
        db.query(AnalyticsNumberRollup)
        .filter(AnalyticsNumberRollup.chat_project_id == project_id)
        .all()
    )
    if len(numbers) < 50:
        return None

    feature_names = [
        "message_count",
        "shop_count",
        "faq_count",
        "handoff_count",
        "zero_result_count",
        "shop_ratio",
        "handoff_ratio",
    ]
    X_rows: list[list[float]] = []
    y_rows: list[int] = []
    for n in numbers:
        mc = max(1, n.message_count or 0)
        shop = n.shop_count or 0
        faq = n.faq_count or 0
        handoff = n.handoff_count or 0
        zero = n.zero_result_count or 0
        shop_ratio = shop / mc
        handoff_ratio = handoff / mc
        label = 1 if shop >= 2 and shop > faq else 0
        X_rows.append([mc, shop, faq, handoff, zero, shop_ratio, handoff_ratio])
        y_rows.append(label)

    return np.array(X_rows), np.array(y_rows), feature_names  # type: ignore[union-attr]


def _eligible_for_training(db: Session, project_id: UUID) -> bool:
    unique_numbers = (
        db.query(func.count(func.distinct(ChatAnalyticsEvent.customer_phone)))
        .filter(
            ChatAnalyticsEvent.chat_project_id == project_id,
            ChatAnalyticsEvent.customer_phone.isnot(None),
            ChatAnalyticsEvent.channel == "whatsapp",
        )
        .scalar()
        or 0
    )
    shop_events = (
        db.query(func.count(ChatAnalyticsEvent.id))
        .filter(
            ChatAnalyticsEvent.chat_project_id == project_id,
            ChatAnalyticsEvent.conversation_type == "shop",
        )
        .scalar()
        or 0
    )
    recent = (
        db.query(func.count(ChatAnalyticsEvent.id))
        .filter(
            ChatAnalyticsEvent.chat_project_id == project_id,
            ChatAnalyticsEvent.created_at >= datetime.utcnow() - timedelta(days=14),
        )
        .scalar()
        or 0
    )
    return (
        unique_numbers >= LGBM_MIN_UNIQUE_NUMBERS
        and shop_events >= LGBM_MIN_SHOP_EVENTS
        and recent >= 100
    )


def train_project_model(db: Session, project_id: UUID) -> dict[str, Any]:
    project = db.query(ChatProject).filter(ChatProject.id == project_id).first()
    if not project or project.analytics_force_rules_only:
        return {"status": "skipped", "reason": "rules_only"}
    if not LGB_AVAILABLE:
        return {"status": "skipped", "reason": "lightgbm_not_installed"}
    if not _eligible_for_training(db, project_id):
        return {"status": "skipped", "reason": "thresholds_not_met"}

    matrix = _build_training_matrix(db, project_id)
    if not matrix:
        return {"status": "skipped", "reason": "insufficient_features"}
    X, y, feature_names = matrix
    if len(y) < 100:
        return {"status": "skipped", "reason": "insufficient_rows"}

    split = int(len(y) * 0.8)
    X_train, X_hold = X[:split], X[split:]
    y_train, y_hold = y[:split], y[split:]

    train_set = lgb.Dataset(X_train, label=y_train, feature_name=feature_names)
    params = {
        "objective": "binary",
        "metric": "auc",
        "verbosity": -1,
        "learning_rate": 0.05,
        "num_leaves": 31,
    }
    booster = lgb.train(params, train_set, num_boost_round=80)

    hold_pred = booster.predict(X_hold)
    hold_labels = y_hold
    auc_proxy = float(np.mean((hold_pred >= 0.5) == hold_labels)) if len(hold_labels) else 0.0

    rule_hold = []
    for row in X_hold:
        rule_hold.append(
            rule_intent_score(int(row[1]), int(row[0]), int(row[3]), int(row[4])) / 100.0
        )
    rule_acc = float(np.mean((np.array(rule_hold) >= 0.5) == hold_labels)) if len(hold_labels) else 0.0
    if auc_proxy < rule_acc:
        return {"status": "rejected", "reason": "quality_gate", "holdout_acc": auc_proxy, "rule_acc": rule_acc}

    last_version = (
        db.query(func.max(ChatMlModel.version))
        .filter(ChatMlModel.chat_project_id == project_id)
        .scalar()
        or 0
    )
    version = int(last_version) + 1
    model_path = _model_dir(project_id) / f"v{version}.txt"
    booster.save_model(str(model_path))

    db.query(ChatMlModel).filter(
        ChatMlModel.chat_project_id == project_id,
        ChatMlModel.status == "active",
    ).update({"status": "archived"}, synchronize_session=False)

    row = ChatMlModel(
        id=uuid.uuid4(),
        tenant_id=project.tenant_id,
        chat_project_id=project_id,
        version=version,
        status="active",
        model_path=str(model_path),
        metrics={"holdout_acc": auc_proxy, "rule_baseline": rule_acc, "features": feature_names},
        feature_count=len(feature_names),
        training_rows=len(y),
        promoted_at=datetime.utcnow(),
    )
    db.add(row)
    db.commit()
    return {"status": "trained", "version": version, "holdout_acc": auc_proxy}


def predict_ml_score(
    db: Session,
    project_id: UUID,
    *,
    message_count: int,
    shop_count: int,
    faq_count: int,
    handoff_count: int,
    zero_result_count: int,
) -> float | None:
    if not LGB_AVAILABLE:
        return None
    model_row = get_active_model(db, project_id)
    if not model_row or not model_row.model_path or not Path(model_row.model_path).exists():
        return None

    cache_key = f"{project_id}:{message_count}:{shop_count}:{handoff_count}"
    cached = _INFERENCE_CACHE.get(cache_key)
    if cached and (datetime.utcnow() - cached[1]).total_seconds() < _INFERENCE_TTL_SEC:
        return cached[0]

    mc = max(1, message_count)
    features = [
        message_count,
        shop_count,
        faq_count,
        handoff_count,
        zero_result_count,
        shop_count / mc,
        handoff_count / mc,
    ]
    booster = lgb.Booster(model_file=model_row.model_path)
    prob = float(booster.predict(np.array([features]))[0])
    score = round(prob * 100.0, 1)
    _INFERENCE_CACHE[cache_key] = (score, datetime.utcnow())
    return score


def apply_ml_scores_to_numbers(db: Session, project_id: UUID) -> int:
    project = db.query(ChatProject).filter(ChatProject.id == project_id).first()
    if not project or project.analytics_force_rules_only:
        return 0
    if not get_active_model(db, project_id):
        return 0

    updated = 0
    numbers = (
        db.query(AnalyticsNumberRollup)
        .filter(AnalyticsNumberRollup.chat_project_id == project_id)
        .all()
    )
    for n in numbers:
        ml = predict_ml_score(
            db,
            project_id,
            message_count=n.message_count or 0,
            shop_count=n.shop_count or 0,
            faq_count=n.faq_count or 0,
            handoff_count=n.handoff_count or 0,
            zero_result_count=n.zero_result_count or 0,
        )
        if ml is None:
            continue
        rule = n.intent_score_rule or 0.0
        conf = _confidence_band(ml, n.message_count or 0)
        n.intent_score_ml = ml
        n.confidence = conf
        n.intent_score_rule = hybrid_intent_score(rule, ml, conf)
        updated += 1
    db.commit()
    return updated
