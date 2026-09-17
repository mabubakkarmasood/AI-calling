"""Curated context blocks for the LLM analyze step."""
from __future__ import annotations

from uuid import UUID

from sqlalchemy.orm import Session

from app.services.catalog_brand_service import brand_counts


def _customer_intent_hint(
    db: Session,
    project_id: UUID,
    customer_phone: str | None,
    *,
    channel: str | None = None,
) -> str:
    """Single-line LightGBM/hybrid score for known WhatsApp numbers only."""
    phone = (customer_phone or "").strip()
    if not phone or (channel or "").lower() not in ("whatsapp",):
        return ""

    from app.models.chat_analytics_rollup import AnalyticsNumberRollup
    from app.models.chat_project import ChatProject
    from app.services.chat_analytics_service import hybrid_intent_score

    project = db.query(ChatProject).filter(ChatProject.id == project_id).first()
    if not project or project.analytics_force_rules_only:
        return ""

    rollup = (
        db.query(AnalyticsNumberRollup)
        .filter(
            AnalyticsNumberRollup.chat_project_id == project_id,
            AnalyticsNumberRollup.phone_e164 == phone,
        )
        .first()
    )
    if not rollup or int(rollup.message_count or 0) < 2:
        return ""

    rule = float(rollup.intent_score_rule or 0)
    ml = rollup.intent_score_ml
    conf = (rollup.confidence or "low").strip() or "low"
    score = hybrid_intent_score(rule, ml, conf)
    parts = [
        f"Known WhatsApp customer shopping-intent score: {score:.0f}/100 (confidence: {conf}).",
    ]
    if int(rollup.shop_count or 0) > 0:
        parts.append(f"Past product searches from this number: {int(rollup.shop_count)}.")
    if score >= 55:
        parts.append(
            "If the message is ambiguous, lean toward product discovery rather than closing the chat."
        )
    return " ".join(parts)


def build_analyze_context_pack(
    db: Session,
    project_id: UUID,
    *,
    catalog_id: UUID | None = None,
    customer_phone: str | None = None,
    channel: str | None = None,
) -> str:
    """Optional analyze hints: WhatsApp intent score + catalog brands."""
    parts: list[str] = []

    intent_hint = _customer_intent_hint(
        db, project_id, customer_phone, channel=channel,
    )
    if intent_hint:
        parts.append(intent_hint)

    if catalog_id:
        counts = brand_counts(db, catalog_id, limit=20)
        if counts:
            brand_line = ", ".join(f"{name} ({cnt})" for name, cnt in counts)
            parts.append(
                f"Catalog brands (use exact brand names in search terms when customer asks): {brand_line}"
            )

    if not parts:
        return ""
    return "\n\n".join(parts)
