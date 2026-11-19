"""Resolve ElevenLabs voice_id for agent presets (admin map + preset defaults)."""
from __future__ import annotations

from typing import Any, Optional

from sqlalchemy.orm import Session

from app.agent_voices import AGENT_VOICE_PRESETS, get_preset
from app.utils.provider_pricing import ElevenLabsPricingConfig, load_provider_pricing


def default_preset_voice_map() -> dict[str, str]:
    """Placeholder IDs; set voice_id in Admin Config ElevenLabs preset map."""
    return {
        "marketing_pro": "",
        "cold_caller": "",
        "warm_outreach": "",
        "consultant": "",
        "sales_ace": "",
        "executive": "",
        "customer_support": "",
        "ecommerce_order_taker": "",
    }


def preset_default_elevenlabs_id(preset_id: str) -> str:
    preset = get_preset(preset_id)
    if not preset:
        return ""
    return str(preset.get("elevenlabs_voice_id") or "").strip()


def resolve_elevenlabs_voice_id(
    db: Session,
    preset_id: str,
    *,
    pricing: Optional[ElevenLabsPricingConfig] = None,
) -> str:
    cfg = pricing or load_provider_pricing(db).elevenlabs
    mapped = (cfg.preset_voice_map or {}).get(preset_id) or ""
    mapped = str(mapped).strip()
    if mapped:
        return mapped
    return preset_default_elevenlabs_id(preset_id) or str(cfg.default_voice_id or "").strip()


def elevenlabs_tts_skip_reason(db: Session) -> str | None:
    """Why ElevenLabs TTS is off, or None if all gates pass."""
    from app.config import get_settings

    settings = get_settings()
    provider = (settings.VOICE_TTS_PROVIDER or "openai").strip().lower()
    if provider != "elevenlabs":
        return f"VOICE_TTS_PROVIDER is '{provider or 'openai'}' (need 'elevenlabs')"
    if not (settings.ELEVENLABS_API_KEY or "").strip():
        return "ELEVENLABS_API_KEY is missing in the API container environment"
    cfg = load_provider_pricing(db).elevenlabs
    if not cfg.enabled_globally:
        return "ElevenLabs is disabled in Admin (provider pricing enabled_globally=false)"
    return None


def should_use_elevenlabs_tts(db: Session) -> bool:
    return elevenlabs_tts_skip_reason(db) is None


def elevenlabs_public_status(db: Session) -> dict[str, Any]:
    from app.config import get_settings

    settings = get_settings()
    cfg = load_provider_pricing(db).elevenlabs
    key_set = bool((settings.ELEVENLABS_API_KEY or "").strip())
    env_wants = (settings.VOICE_TTS_PROVIDER or "openai").strip().lower() == "elevenlabs"
    active = env_wants and key_set and cfg.enabled_globally
    return {
        "tts_provider": "elevenlabs" if active else "openai",
        "elevenlabs_configured": key_set,
        "elevenlabs_enabled_globally": cfg.enabled_globally,
        "elevenlabs_active": active,
        "default_model_id": cfg.default_model_id,
        "fallback_to_openai": cfg.fallback_to_openai,
    }
