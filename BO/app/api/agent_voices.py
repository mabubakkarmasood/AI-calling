"""API for agent voice presets."""
from fastapi import APIRouter, Depends
from app.agent_voices import AGENT_VOICE_PRESETS
from app.utils.auth_utils import get_current_user
from app.models.user import User

router = APIRouter()


@router.get("/presets")
def list_agent_voice_presets(
    current_user: User = Depends(get_current_user),
):
    """List all available agent voice presets (Marketing Pro, Cold Caller, etc.)."""
    return {"presets": AGENT_VOICE_PRESETS}
