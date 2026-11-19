"""API for agent voice presets."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.agent_voices import AGENT_VOICE_PRESETS
from app.database import get_db
from app.models.tenant import Tenant
from app.services.agent_entitlements import allowed_preset_ids_for_tenant
from app.services.agent_feature_keys import feature_key_for_preset
from app.utils.auth_utils import get_current_user
from app.models.user import User

router = APIRouter()


@router.get("/presets")
def list_agent_voice_presets(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List agent voice presets entitled on the tenant's active package."""
    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    allowed_ids = set(allowed_preset_ids_for_tenant(tenant, db)) if tenant else set()

    presets = []
    for p in AGENT_VOICE_PRESETS:
        pid = p.get("id", "")
        if tenant is not None and pid not in allowed_ids:
            continue
        row = dict(p)
        row["module_key"] = feature_key_for_preset(pid)
        presets.append(row)

    from app.utils.elevenlabs_voice import elevenlabs_public_status, resolve_elevenlabs_voice_id

    tts = elevenlabs_public_status(db)
    for row in presets:
        pid = row.get("id", "")
        el_id = resolve_elevenlabs_voice_id(db, pid) if tts.get("elevenlabs_active") else ""
        row["elevenlabs_voice_id"] = el_id or None
        row["tts_provider"] = tts.get("tts_provider", "openai")
        if tts.get("elevenlabs_active") and el_id:
            row["voice_display"] = f"ElevenLabs ({el_id[:8]}…)" if len(el_id) > 8 else f"ElevenLabs ({el_id})"
        else:
            row["voice_display"] = f"OpenAI ({row.get('voice', '')})"

    return {
        "presets": presets,
        "allowed_preset_ids": sorted(allowed_ids),
        "voice_tts": tts,
    }
