"""Full 8-agent catalog API (Phase 4)."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.agent_voices import AGENT_VOICE_PRESETS, get_preset
from app.database import get_db
from app.models.tenant import Tenant
from app.models.user import User
from app.services.agent_entitlements import allowed_preset_ids_for_tenant
from app.services.agent_feature_keys import AGENT_MODULE_CATALOG, feature_key_for_preset
from app.services.agent_profile_service import preset_allowed_tools, seed_platform_agent_templates
from app.services.chat_orchestrator.channel_constants import (
    CHAT_CHANNELS,
    CHAT_ONLY_PRESETS,
    VOICE_CHANNELS,
    VOICE_ONLY_PRESETS,
    preset_allowed_on_channel,
)
from app.utils.auth_utils import get_current_user

router = APIRouter()


def _channel_type(preset_id: str) -> str:
    if preset_id in CHAT_ONLY_PRESETS:
        return "chat"
    if preset_id in VOICE_ONLY_PRESETS:
        return "voice"
    return "both"


def _channels_for_preset(preset_id: str) -> list[str]:
    if preset_id in CHAT_ONLY_PRESETS:
        return sorted(CHAT_CHANNELS)
    if preset_id in VOICE_ONLY_PRESETS:
        return sorted(VOICE_CHANNELS)
    return sorted(CHAT_CHANNELS | VOICE_CHANNELS)


@router.get("/catalog")
def list_agent_catalog(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """All 8 platform agents with entitlement, channel, and tool metadata."""
    seed_platform_agent_templates(db)
    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    allowed_ids = set(allowed_preset_ids_for_tenant(tenant, db)) if tenant else set()

    catalog_meta = {row[3]: {"feature_key": row[0], "label": row[1], "description": row[2]} for row in AGENT_MODULE_CATALOG}
    voice_meta = {p["id"]: p for p in AGENT_VOICE_PRESETS}

    agents = []
    for preset_id, meta in catalog_meta.items():
        voice = voice_meta.get(preset_id) or get_preset(preset_id) or {}
        entitled = preset_id in allowed_ids if tenant else True
        channels = _channels_for_preset(preset_id)
        agents.append(
            {
                "preset_id": preset_id,
                "name": meta["label"],
                "description": meta["description"],
                "feature_key": meta["feature_key"],
                "entitled": entitled,
                "channel_type": _channel_type(preset_id),
                "channels": channels,
                "allowed_tools": preset_allowed_tools(db, preset_id),
                "voice": voice.get("voice"),
                "avatar": voice.get("avatar"),
                "embed_allowed": preset_allowed_on_channel(preset_id, "embed"),
                "whatsapp_allowed": preset_allowed_on_channel(preset_id, "whatsapp"),
                "outbound_voice_allowed": preset_allowed_on_channel(preset_id, "outbound_voice"),
                "inbound_voice_allowed": preset_allowed_on_channel(preset_id, "inbound_voice"),
            }
        )

    return {
        "agents": agents,
        "allowed_preset_ids": sorted(allowed_ids),
        "total": len(agents),
    }
