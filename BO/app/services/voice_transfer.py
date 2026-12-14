"""Twilio live-agent transfer TwiML and helpers."""
from __future__ import annotations

import html
import logging
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.models.tenant import Tenant

logger = logging.getLogger(__name__)


def _xml_escape(text: str) -> str:
    return html.escape((text or "").strip(), quote=True)


def live_transfer_target(tenant: "Tenant") -> tuple[bool, str]:
    """Return (enabled, E.164 or empty). Used for inbound IVR, inbound AI, and outbound AI transfers."""
    enabled = bool(getattr(tenant, "inbound_live_transfer_enabled", False))
    raw = (getattr(tenant, "inbound_live_transfer_number", None) or "").strip()
    if not enabled or not raw:
        return False, ""
    from app.utils.phone import normalize_phone_e164

    normalized = normalize_phone_e164(raw)
    if not normalized:
        return False, ""
    return True, normalized


def build_live_transfer_twiml(
    to_number: str,
    *,
    caller_id: str = "",
    say_message: str = "Please hold while we connect you to a team member.",
) -> str:
    to_norm = (to_number or "").strip()
    if not to_norm:
        return """<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Say voice="alice">We're sorry, a live agent is not available right now. Please try again later.</Say>
    <Hangup/>
</Response>"""
    say = _xml_escape(say_message or "Please hold while we connect you.")
    caller_attr = ""
    if caller_id and caller_id.strip():
        caller_attr = f' callerId="{_xml_escape(caller_id.strip())}"'
    dial_num = to_norm.replace("&", "&amp;").replace("<", "&lt;")
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Say voice="alice">{say}</Say>
    <Dial timeout="30" answerOnBridge="true"{caller_attr}>{dial_num}</Dial>
</Response>"""


def ivr_option_is_live_agent(opt: dict) -> bool:
    if not isinstance(opt, dict):
        return False
    action = (opt.get("action") or "ai_route").strip().lower()
    return action in ("live_agent", "live", "human")