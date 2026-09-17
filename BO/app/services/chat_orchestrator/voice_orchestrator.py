"""Voice agent orchestrator (Phase 3) — campaign/tenant preset resolution."""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from app.agent_voices import AgentVoicePreset, get_default_preset, get_preset
from app.models.agent_profile import AgentProfile
from app.models.campaign import Campaign
from app.models.tenant import Tenant

logger = logging.getLogger(__name__)

# Campaign type → default voice agent when campaign.agent_voice_preset is unset.
CAMPAIGN_TYPE_DEFAULT_PRESET: dict[str, str] = {
    "new_leads": "cold_caller",
    "followup": "warm_outreach",
}

from app.services.chat_orchestrator.channel_constants import (
    VOICE_CHANNELS,
    VOICE_ONLY_PRESETS,
    preset_allowed_on_channel,
)

VOICE_FALLBACK_PRESET = "cold_caller"
INBOUND_FALLBACK_PRESET = "customer_support"


@dataclass
class VoiceAgentResolution:
    preset_id: str
    preset: AgentVoicePreset
    profile: AgentProfile | None
    channel: str
    reason: str
    allowed_tools: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "preset_id": self.preset_id,
            "channel": self.channel,
            "reason": self.reason,
            "allowed_tools": self.allowed_tools,
            "agent_profile_id": str(self.profile.id) if self.profile else None,
            "voice": self.preset.get("voice"),
            "agent_name": self.preset.get("name"),
        }


def voice_channel_for_call(*, call_type: str = "", direction: str = "outbound") -> str:
    ct = (call_type or "").strip().lower()
    if ct.startswith("inbound") or (direction or "").strip().lower() == "inbound":
        return "inbound_voice"
    return "outbound_voice"


def resolve_campaign_preset(campaign: Campaign | None) -> str | None:
    if campaign is None:
        return None
    explicit = (getattr(campaign, "agent_voice_preset", None) or "").strip()
    if explicit:
        return explicit
    ctype = (campaign.campaign_type or "").strip().lower()
    return CAMPAIGN_TYPE_DEFAULT_PRESET.get(ctype)


def resolve_voice_agent(
    db: Session,
    *,
    tenant: Tenant,
    campaign: Campaign | None = None,
    call_type: str = "cold_call",
    direction: str = "outbound",
) -> VoiceAgentResolution:
    """Pick voice agent preset from campaign → tenant defaults with entitlements + channel guard."""
    from app.services.agent_entitlements import allowed_agent_feature_keys, tenant_may_use_preset
    from app.services.agent_profile_service import resolve_agent_profile, seed_platform_agent_templates

    seed_platform_agent_templates(db)
    channel = voice_channel_for_call(call_type=call_type, direction=direction)
    reason_parts: list[str] = []

    preset_id = resolve_campaign_preset(campaign)
    if preset_id:
        reason_parts.append("campaign_preset" if getattr(campaign, "agent_voice_preset", None) else "campaign_type_default")
    else:
        preset_id = (tenant.agent_voice_preset or "").strip() or get_default_preset()["id"]
        reason_parts.append("tenant_default")

    if channel == "inbound_voice" and preset_id in VOICE_ONLY_PRESETS and preset_id != "customer_support":
        # Inbound calls default to support-style unless tenant explicitly set inbound agent
        if not (tenant.agent_voice_preset or "").strip():
            preset_id = INBOUND_FALLBACK_PRESET
            reason_parts.append("inbound_support_default")

    if not preset_allowed_on_channel(preset_id, channel):
        preset_id = VOICE_FALLBACK_PRESET if channel in VOICE_CHANNELS else "customer_support"
        reason_parts.append("channel_isolation_fallback")

    if not tenant_may_use_preset(tenant, preset_id, db):
        entitled = allowed_agent_feature_keys(tenant, db)
        fallback = VOICE_FALLBACK_PRESET
        for candidate in (tenant.agent_voice_preset, "marketing_pro", "cold_caller"):
            if candidate and tenant_may_use_preset(tenant, candidate, db):
                fallback = candidate
                break
        preset_id = fallback
        reason_parts.append("entitlement_fallback")

    preset = get_preset(preset_id) or get_default_preset()
    preset_id = preset["id"]

    profile = resolve_agent_profile(
        db,
        tenant=tenant,
        project=None,
        preset_id=preset_id,
        channel=channel,
    )
    allowed_tools = list(profile.allowed_tools) if profile and profile.allowed_tools else []

    return VoiceAgentResolution(
        preset_id=preset_id,
        preset=preset,
        profile=profile,
        channel=channel,
        reason="+".join(reason_parts),
        allowed_tools=allowed_tools,
    )


def log_voice_routing(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    resolution: VoiceAgentResolution,
    call_id: uuid.UUID | None = None,
    campaign_id: uuid.UUID | None = None,
    lead_id: uuid.UUID | None = None,
    call_type: str | None = None,
) -> None:
    from app.models.voice_routing_log import VoiceRoutingLog

    try:
        db.add(
            VoiceRoutingLog(
                id=uuid.uuid4(),
                tenant_id=tenant_id,
                call_id=call_id,
                campaign_id=campaign_id,
                lead_id=lead_id,
                channel=resolution.channel,
                call_type=call_type,
                agent_preset_id=resolution.preset_id,
                agent_profile_id=resolution.profile.id if resolution.profile else None,
                reason=resolution.reason[:120] if resolution.reason else None,
                routing_payload=resolution.to_dict(),
            )
        )
        db.commit()
    except Exception:
        logger.debug("voice routing log failed", exc_info=True)
        db.rollback()
