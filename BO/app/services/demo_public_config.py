"""Website Try Live Demo — agent slugs, presets, and env-backed resource maps."""
from __future__ import annotations

import json
import logging
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.campaign import Campaign
from app.models.chat_project import ChatProject

logger = logging.getLogger(__name__)

# Marketing site agent id → backend voice preset id
AGENT_SLUG_TO_PRESET: dict[str, str] = {
    "marketing-pro": "marketing_pro",
    "cold-caller": "cold_caller",
    "warm-outreach": "warm_outreach",
    "consultant": "consultant",
    "sales-ace": "sales_ace",
    "executive-brief": "executive",
    "customer-support": "customer_support",
    "ecommerce-order-taker": "ecommerce_order_taker",
}

CHAT_ENABLED_AGENT_SLUGS = frozenset({"customer-support", "ecommerce-order-taker"})

VOICE_DEMO_AGENT_SLUGS = frozenset(AGENT_SLUG_TO_PRESET.keys())


def demo_public_enabled() -> bool:
    settings = get_settings()
    return bool(settings.DEMO_PUBLIC_ENABLED and (settings.DEMO_TENANT_ID or "").strip())


def demo_tenant_uuid() -> UUID:
    settings = get_settings()
    raw = (settings.DEMO_TENANT_ID or "").strip()
    if not raw:
        raise ValueError("DEMO_TENANT_ID is not configured")
    return UUID(raw)


def _parse_json_map(raw: str) -> dict[str, str]:
    text = (raw or "").strip()
    if not text:
        return {}
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        logger.warning("Invalid demo JSON map: %s", e)
        return {}
    if not isinstance(data, dict):
        return {}
    return {str(k): str(v) for k, v in data.items()}


def chat_project_id_for_agent(agent_slug: str) -> UUID | None:
    m = _parse_json_map(get_settings().DEMO_CHAT_PROJECT_IDS)
    pid = m.get(agent_slug)
    if not pid:
        return None
    try:
        return UUID(pid)
    except ValueError:
        return None


def campaign_id_for_agent(agent_slug: str) -> UUID | None:
    m = _parse_json_map(get_settings().DEMO_CAMPAIGN_IDS)
    cid = m.get(agent_slug)
    if not cid:
        return None
    try:
        return UUID(cid)
    except ValueError:
        return None


def resolve_chat_project(
    db: Session,
    tenant_id: UUID,
    agent_slug: str,
) -> ChatProject | None:
    if agent_slug not in CHAT_ENABLED_AGENT_SLUGS:
        return None
    explicit = chat_project_id_for_agent(agent_slug)
    if explicit:
        return (
            db.query(ChatProject)
            .filter(ChatProject.id == explicit, ChatProject.tenant_id == tenant_id)
            .first()
        )
    preset = AGENT_SLUG_TO_PRESET.get(agent_slug)
    if not preset:
        return None
    return (
        db.query(ChatProject)
        .filter(
            ChatProject.tenant_id == tenant_id,
            ChatProject.agent_voice_preset == preset,
            ChatProject.status == "active",
        )
        .order_by(ChatProject.created_at.asc())
        .first()
    )


def resolve_demo_campaign(
    db: Session,
    tenant_id: UUID,
    agent_slug: str,
) -> Campaign | None:
    if agent_slug not in VOICE_DEMO_AGENT_SLUGS:
        return None
    explicit = campaign_id_for_agent(agent_slug)
    if explicit:
        return (
            db.query(Campaign)
            .filter(Campaign.id == explicit, Campaign.tenant_id == tenant_id)
            .first()
        )
    preset = AGENT_SLUG_TO_PRESET.get(agent_slug)
    if not preset:
        return None
    return (
        db.query(Campaign)
        .filter(
            Campaign.tenant_id == tenant_id,
            Campaign.agent_voice_preset == preset,
        )
        .order_by(Campaign.created_at.asc())
        .first()
    )


def public_config_payload() -> dict[str, Any]:
    return {
        "enabled": demo_public_enabled(),
        "chat_agent_ids": sorted(CHAT_ENABLED_AGENT_SLUGS),
        "voice_agent_ids": sorted(VOICE_DEMO_AGENT_SLUGS),
    }
