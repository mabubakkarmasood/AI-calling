"""Admin system settings - global config, kill switch."""
import logging
from datetime import datetime
from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.admin_user import AdminUser
from app.models.system_config import SystemConfig
from app.utils.admin_auth import require_permission, get_current_admin
from app.utils.audit import log_admin_action
from app.utils.provider_pricing import (
    PROVIDER_PRICING_KEY,
    default_provider_pricing_dict,
    parse_provider_pricing,
)
from app.utils.sync_voice_modules import sync_modules_from_provider_pricing

logger = logging.getLogger(__name__)
router = APIRouter()

DEFAULT_CONFIGS = {
    "global_kill_switch": {"enabled": False},
    "max_calls_per_minute": {"value": 10},
    "max_retries": {"value": 3},
    "default_plan": {"value": "free"},
    PROVIDER_PRICING_KEY: default_provider_pricing_dict(),
}


class ConfigUpdate(BaseModel):
    value: dict


@router.get("/config")
def get_all_config(
    admin: AdminUser = Depends(require_permission("system")),
    db: Session = Depends(get_db),
):
    configs = db.query(SystemConfig).all()
    result = {c.key: c.value for c in configs}
    for key, default in DEFAULT_CONFIGS.items():
        if key not in result:
            result[key] = default
    return result


@router.get("/provider-pricing")
def get_provider_pricing(
    admin: AdminUser = Depends(require_permission("system")),
    db: Session = Depends(get_db),
):
    """Normalized Twilio + OpenAI rates for Admin Config and Modules calculator."""
    _ = admin
    config = db.query(SystemConfig).filter(SystemConfig.key == PROVIDER_PRICING_KEY).first()
    raw = config.value if config and isinstance(config.value, dict) else default_provider_pricing_dict()
    return parse_provider_pricing(raw).to_dict()


@router.put("/config/{key}")
def update_config_value(
    key: str,
    data: ConfigUpdate,
    request: Request,
    admin: AdminUser = Depends(require_permission("system")),
    db: Session = Depends(get_db),
):
    voice_modules_synced: list[str] = []
    if key == PROVIDER_PRICING_KEY:
        normalized = parse_provider_pricing(data.value).to_dict()
        data = ConfigUpdate(value=normalized)
    config = db.query(SystemConfig).filter(SystemConfig.key == key).first()
    if config:
        config.value = data.value
        config.updated_by = admin.id
        config.updated_at = datetime.utcnow()
    else:
        config = SystemConfig(key=key, value=data.value, updated_by=admin.id)
        db.add(config)
    if key == PROVIDER_PRICING_KEY:
        voice_modules_synced = sync_modules_from_provider_pricing(
            db, parse_provider_pricing(data.value)
        )
    db.commit()
    log_admin_action(db, admin.id, admin.email, f"system.config.update.{key}", "system_config", key,
                     data.value, request.client.host if request.client else None)
    out: dict = {"status": "ok", "key": key, "value": data.value}
    if voice_modules_synced:
        out["voice_modules_synced"] = voice_modules_synced
    return out


@router.post("/kill-switch")
def toggle_kill_switch(
    request: Request,
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    if admin.role != "super_admin":
        raise HTTPException(status_code=403, detail="Only super admins can toggle kill switch")

    config = db.query(SystemConfig).filter(SystemConfig.key == "global_kill_switch").first()
    current = config.value if config else DEFAULT_CONFIGS["global_kill_switch"]
    new_enabled = not current.get("enabled", False)
    new_value = {
        "enabled": new_enabled,
        "toggled_by": admin.email,
        "toggled_at": datetime.utcnow().isoformat(),
    }

    if config:
        config.value = new_value
        config.updated_by = admin.id
        config.updated_at = datetime.utcnow()
    else:
        config = SystemConfig(key="global_kill_switch", value=new_value, updated_by=admin.id)
        db.add(config)
    db.commit()
    log_admin_action(db, admin.id, admin.email, "system.kill_switch", "system_config", "global_kill_switch",
                     new_value, request.client.host if request.client else None)
    return {"status": "ok", "kill_switch_enabled": new_enabled}


class ElevenLabsTestBody(BaseModel):
    text: str = "This is an Advancall ElevenLabs voice test."
    voice_id: str = ""
    model_id: str = ""


@router.get("/elevenlabs/status")
def get_elevenlabs_status(
    admin: AdminUser = Depends(require_permission("system")),
    db: Session = Depends(get_db),
):
    _ = admin
    from app.config import get_settings
    from app.utils.elevenlabs_voice import elevenlabs_public_status

    settings = get_settings()
    status = elevenlabs_public_status(db)
    return {
        **status,
        "env_voice_tts_provider": (settings.VOICE_TTS_PROVIDER or "openai").strip().lower(),
        "api_key_configured": bool((settings.ELEVENLABS_API_KEY or "").strip()),
    }


@router.post("/elevenlabs/test")
async def test_elevenlabs_tts(
    body: ElevenLabsTestBody,
    admin: AdminUser = Depends(require_permission("system")),
    db: Session = Depends(get_db),
):
    _ = admin
    from app.services.elevenlabs_service import is_api_configured, test_connection
    from app.utils.provider_pricing import load_provider_pricing

    if not is_api_configured():
        raise HTTPException(status_code=400, detail="ELEVENLABS_API_KEY is not set in the environment")
    cfg = load_provider_pricing(db).elevenlabs
    voice_id = (body.voice_id or cfg.default_voice_id or "").strip()
    if not voice_id:
        raise HTTPException(
            status_code=400,
            detail="Set default_voice_id in ElevenLabs config or pass voice_id in the request",
        )
    model_id = (body.model_id or cfg.default_model_id or "eleven_turbo_v2_5").strip()
    try:
        result = await test_connection(voice_id=voice_id, model_id=model_id)
        return {"status": "ok", **result, "voice_id": voice_id, "model_id": model_id}
    except Exception as e:
        logger.warning("ElevenLabs test failed: %s", e)
        raise HTTPException(status_code=502, detail=str(e))


@router.get("/elevenlabs/voices")
async def list_elevenlabs_voices(
    admin: AdminUser = Depends(require_permission("system")),
):
    _ = admin
    from app.services.elevenlabs_service import is_api_configured, list_voices_preview

    if not is_api_configured():
        raise HTTPException(status_code=400, detail="ELEVENLABS_API_KEY is not set")
    try:
        return {"voices": await list_voices_preview(limit=25)}
    except Exception as e:
        logger.warning("ElevenLabs list voices failed: %s", e)
        raise HTTPException(status_code=502, detail=str(e))
