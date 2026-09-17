"""Agent profile resolution and platform template seeding."""
from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.models.agent_profile import AgentProfile
from app.models.chat_project import ChatProject
from app.models.tenant import Tenant
from app.services.agent_entitlements import allowed_agent_feature_keys
from app.services.agent_feature_keys import (
    AGENT_MODULE_CATALOG,
    feature_key_for_preset,
)

# Default MCP tools per agent type (Phase 2).
_VOICE_TOOLS = ["crm_lookup", "client_config", "call_script"]
_CHAT_SUPPORT_TOOLS = ["kb_search", "faq_lookup", "handoff", "client_config"]
_ECOMMERCE_TOOLS = ["catalog_search", "kb_search", "faq_lookup", "order_capture", "client_config", "escalate_to_agent"]

_PRESET_TOOL_DEFAULTS: dict[str, list[str]] = {
    "marketing_pro": _VOICE_TOOLS,
    "cold_caller": _VOICE_TOOLS,
    "warm_outreach": _VOICE_TOOLS,
    "consultant": _VOICE_TOOLS + ["kb_search"],
    "sales_ace": _VOICE_TOOLS + ["catalog_search"],
    "executive": _VOICE_TOOLS + ["kb_search"],
    "customer_support": _CHAT_SUPPORT_TOOLS,
    "ecommerce_order_taker": _ECOMMERCE_TOOLS,
}

_PRESET_CHANNELS: dict[str, list[str]] = {
    "customer_support": ["embed", "whatsapp", "inbound_voice"],
    "ecommerce_order_taker": ["embed", "whatsapp", "outbound_voice"],
}


def _tools_for_preset(preset_id: str) -> list[str]:
    return list(_PRESET_TOOL_DEFAULTS.get(preset_id, _CHAT_SUPPORT_TOOLS))


def _channels_for_preset(preset_id: str) -> list[str]:
    if preset_id in _PRESET_CHANNELS:
        return list(_PRESET_CHANNELS[preset_id])
    return ["outbound_voice", "inbound_voice"]


def seed_platform_agent_templates(db: Session) -> int:
    """Insert platform-wide agent templates (tenant_id=NULL). Idempotent."""
    created = 0
    for feature_key, label, description, preset_id in AGENT_MODULE_CATALOG:
        existing = (
            db.query(AgentProfile)
            .filter(
                AgentProfile.is_platform_template.is_(True),
                AgentProfile.tenant_id.is_(None),
                AgentProfile.chat_project_id.is_(None),
                AgentProfile.preset_id == preset_id,
            )
            .first()
        )
        if existing:
            continue
        db.add(
            AgentProfile(
                id=uuid.uuid4(),
                tenant_id=None,
                chat_project_id=None,
                preset_id=preset_id,
                name=label,
                description=description,
                feature_key=feature_key,
                channels=_channels_for_preset(preset_id),
                allowed_tools=_tools_for_preset(preset_id),
                is_default=preset_id == "customer_support",
                is_platform_template=True,
                is_active=True,
            )
        )
        created += 1
    if created:
        db.commit()
    return created


def get_platform_template(db: Session, preset_id: str) -> AgentProfile | None:
    return (
        db.query(AgentProfile)
        .filter(
            AgentProfile.is_platform_template.is_(True),
            AgentProfile.preset_id == preset_id,
            AgentProfile.is_active.is_(True),
        )
        .first()
    )


def resolve_agent_profile(
    db: Session,
    *,
    tenant: Tenant,
    project: ChatProject | None,
    preset_id: str,
    channel: str,
) -> AgentProfile | None:
    """Best match: project override → tenant override → platform template."""
    entitled = allowed_agent_feature_keys(tenant, db)
    fk = feature_key_for_preset(preset_id)
    if fk and entitled and fk not in entitled:
        return None

    if project is not None:
        row = (
            db.query(AgentProfile)
            .filter(
                AgentProfile.chat_project_id == project.id,
                AgentProfile.preset_id == preset_id,
                AgentProfile.is_active.is_(True),
            )
            .first()
        )
        if row:
            return row

    row = (
        db.query(AgentProfile)
        .filter(
            AgentProfile.tenant_id == tenant.id,
            AgentProfile.chat_project_id.is_(None),
            AgentProfile.preset_id == preset_id,
            AgentProfile.is_active.is_(True),
        )
        .first()
    )
    if row:
        return row

    template = get_platform_template(db, preset_id)
    if template and channel in (template.channels or []):
        return template
    if template and channel not in (template.channels or []):
        return None
    return template


def resolve_default_chat_profile(
    db: Session,
    *,
    tenant: Tenant,
    project: ChatProject,
    channel: str,
) -> AgentProfile | None:
    preset = (project.agent_voice_preset or "customer_support").strip()
    profile = resolve_agent_profile(db, tenant=tenant, project=project, preset_id=preset, channel=channel)
    if profile:
        return profile
    return resolve_agent_profile(
        db, tenant=tenant, project=project, preset_id="customer_support", channel=channel
    )


def profile_to_dict(profile: AgentProfile) -> dict[str, Any]:
    return {
        "id": str(profile.id),
        "tenant_id": str(profile.tenant_id) if profile.tenant_id else None,
        "chat_project_id": str(profile.chat_project_id) if profile.chat_project_id else None,
        "preset_id": profile.preset_id,
        "name": profile.name,
        "description": profile.description,
        "feature_key": profile.feature_key,
        "channels": profile.channels or [],
        "allowed_tools": profile.allowed_tools or [],
        "is_default": profile.is_default,
        "is_platform_template": profile.is_platform_template,
        "is_active": profile.is_active,
        "monthly_token_budget": profile.monthly_token_budget,
    }


def list_profiles_for_project(db: Session, project: ChatProject) -> list[AgentProfile]:
    seed_platform_agent_templates(db)
    rows = (
        db.query(AgentProfile)
        .filter(
            AgentProfile.is_active.is_(True),
            (
                (AgentProfile.is_platform_template.is_(True))
                | (AgentProfile.chat_project_id == project.id)
                | (
                    (AgentProfile.tenant_id == project.tenant_id)
                    & (AgentProfile.chat_project_id.is_(None))
                )
            ),
        )
        .order_by(AgentProfile.is_platform_template.desc(), AgentProfile.name)
        .all()
    )
    return rows


def preset_allowed_tools(db: Session, preset_id: str) -> list[str]:
    template = get_platform_template(db, preset_id)
    if template and template.allowed_tools:
        return list(template.allowed_tools)
    return _tools_for_preset(preset_id)
