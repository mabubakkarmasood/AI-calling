"""
WebSocket bridge between Twilio Media Stream and OpenAI Realtime API.

This is the brain of the system. When a lead picks up the phone:
  1. Twilio streams their audio (mulaw/8kHz) to our WebSocket
  2. We forward that audio to OpenAI Realtime API
  3. OpenAI processes it (STT -> LLM -> TTS) and sends back audio
  4. We forward the response audio back to Twilio
  5. Twilio plays it to the lead

OpenAI Realtime API supports g711_ulaw format which is exactly what Twilio sends.
No audio conversion needed -- they speak the same language.
"""
import json
import base64
import asyncio
import logging
import re
import websockets
from collections import deque
from datetime import datetime
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import SessionLocal
from app.models.call import Call
from app.models.lead import Lead
from app.models.tenant import Tenant
from app.utils.prompts import (
    DEFAULT_COLD_CALL_PROMPT,
    FOLLOW_UP_CALL_PROMPT,
    CUSTOMER_SUPPORT_PROMPT,
    ECOMMERCE_ORDER_PROMPT,
    INBOUND_CALL_PROMPT,
    VOICE_DELIVERY_RULES,
)
from app.agent_voices import get_preset, get_default_preset
from app.services.chat_orchestrator.voice_orchestrator import (
    log_voice_routing,
    resolve_voice_agent,
)
from app.utils.live_call_capacity import try_acquire_live_slot, release_live_slot
from app.utils.openai_errors import is_openai_quota_error

logger = logging.getLogger(__name__)
logger.setLevel(logging.DEBUG)
settings = get_settings()

# Outbound: OpenAI Realtime handshake started at dial time or on answer (before Media Stream WS).
_outbound_openai_prewarm: dict[str, asyncio.Task] = {}


def schedule_outbound_openai_prewarm(call_id: str, tenant_id: str) -> None:
    if not call_id or not tenant_id:
        return
    existing = _outbound_openai_prewarm.get(call_id)
    if existing is not None and not existing.done():
        return
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    _outbound_openai_prewarm[call_id] = loop.create_task(
        _try_connect_openai_realtime(call_id, tenant_id)
    )
    logger.debug("OpenAI prewarm scheduled for outbound call %s", call_id)


def take_outbound_openai_prewarm(call_id: str) -> asyncio.Task | None:
    return _outbound_openai_prewarm.pop(call_id, None)

def _openai_realtime_ws_url() -> str:
    model = (settings.OPENAI_REALTIME_MODEL or "gpt-realtime").strip()
    return f"wss://api.openai.com/v1/realtime?model={model}"

# Track active calls for cleanup
active_sessions: dict = {}

AI_CONNECT_ENDED_REASONS = ("ai_quota", "ai_connect_failed")


def _flag_ai_connect_failed(call_id: str, exc: BaseException | str) -> None:
    """Remember that the AI never started talking so finalize does not mark no_answer."""
    if not call_id:
        return
    sess = active_sessions.setdefault(call_id, {"transcript": []})
    sess["ai_connect_failed"] = True
    sess["ai_connect_error"] = str(exc)
    sess["ai_quota_exhausted"] = is_openai_quota_error(exc)

END_CALL_HANGUP_DELAY_SEC = 5.0
_END_CALL_REASON_MARKERS = (
    "goodbye",
    "good bye",
    "bye",
    "gotta go",
    "got to go",
    "have to go",
    "hang up",
    "not interested",
    "stop calling",
    "take care",
    "talk later",
    "no thanks",
    "no thank you",
    "thank you",
    "thanks",
    "that's all",
    "thats all",
    "that is all",
    "all set",
    "we're good",
    "were good",
    "good to go",
    "we're done",
    "were done",
    "we are done",
    "wrap up",
    "wrapping up",
    "appreciate it",
    "declined",
    "no interest",
    "don't need",
    "do not need",
    "conversation ended",
)

# Stricter than reason markers: avoid bare "thanks" mid-call; include natural wrap-up phrases.
_TRANSCRIPT_END_MARKERS = (
    "goodbye",
    "good bye",
    "bye",
    "gotta go",
    "got to go",
    "have to go",
    "hang up",
    "not interested",
    "stop calling",
    "take care",
    "talk later",
    "no thanks",
    "no thank you",
    "that's all",
    "thats all",
    "that is all",
    "all set",
    "we're good",
    "were good",
    "good to go",
    "we're done",
    "were done",
    "we are done",
    "think we're done",
    "think were done",
    "that's it",
    "thats it",
    "all done",
    "wrap up",
    "wrapping up",
    "let you go",
    "let me go",
    "end the call",
    "appreciate it",
    "declined",
    "don't need",
    "do not need",
    "i don't need",
    "dont need",
)

END_CALL_TOOL_DESCRIPTION = (
    "End the call after the lead clearly declines, says goodbye, or wants to wrap up. "
    "NEVER end during scheduling, email collection, silence, or background noise. "
    "Say ONE short goodbye sentence, finish speaking, then call this tool. "
    "NEVER ask the lead to confirm goodbye again or say 'are you officially ending the call'  -  that sounds robotic. "
    "If they already said no, not interested, goodbye, good to go, or we're done, thank them once and end."
)


def _lead_explicitly_ending(reason: str) -> bool:
    text = (reason or "").lower()
    return any(marker in text for marker in _END_CALL_REASON_MARKERS)


def _spoken_requests_end(spoken: str) -> bool:
    if not spoken:
        return False
    s = spoken.lower().strip()
    short = s.rstrip(".!?, ")
    if short in ("no", "nope", "nah"):
        return True
    return any(marker in s for marker in _TRANSCRIPT_END_MARKERS)


def _transcript_line_requests_end(line: str) -> bool:
    """True if a lead transcript line is an explicit goodbye / hang-up / not interested."""
    if not line:
        return False
    lower = line.lower()
    if not lower.startswith("lead:"):
        return False
    spoken = lower.split(":", 1)[-1].strip()
    return _spoken_requests_end(spoken)


def _caller_end_requested(sess: dict) -> bool:
    if sess.get("caller_end_requested"):
        return True
    for line in sess.get("transcript") or []:
        if _transcript_line_requests_end(line):
            return True
    return False


def _may_authorize_end_call(sess: dict, reason: str) -> bool:
    """Hang up when the caller wrapped up or the model reports a clear end (transcript can lag the tool)."""
    if _caller_end_requested(sess):
        return True
    if sess.get("in_scheduling_flow"):
        return False
    # Lead STT often arrives a few hundred ms after the model calls end_call; trust explicit reasons off-scheduling.
    if _lead_explicitly_ending(reason):
        return True
    return False


# Outbound: block very early hangups unless the lead clearly ended the conversation.
_MIN_OUTBOUND_SEC_BEFORE_END_CALL = 45.0
_MIN_OUTBOUND_SEC_AFTER_CLEAR_END = 12.0


def _waive_outbound_min_duration(sess: dict, reason: str) -> bool:
    """Allow hangup before the long outbound minimum when the caller clearly wants off the line."""
    if _caller_end_requested(sess):
        return True
    text = (reason or "").lower()
    early_end = (
        "goodbye",
        "good bye",
        "bye",
        "not interested",
        "no interest",
        "don't need",
        "do not need",
        "stop calling",
        "hang up",
        "no thanks",
    )
    return any(m in text for m in early_end)


async def _deferred_twilio_hangup(call_sid: str, tenant: Tenant, delay: float = END_CALL_HANGUP_DELAY_SEC) -> None:
    """Let the agent finish the spoken goodbye before Twilio tears down the leg."""
    await asyncio.sleep(delay)
    try:
        from app.services.calling_service import CallingService

        CallingService().end_call(call_sid, tenant)
    except Exception as exc:
        logger.warning("Deferred hangup failed for SID %s: %s", call_sid, exc)


class _TwilioQueuedStream:
    """Replay early Twilio events, then drain a background pump queue (keeps WS read alive during OpenAI setup)."""

    def __init__(self, replay: list, queue: asyncio.Queue):
        self._replay = list(replay or [])
        self._queue = queue

    def __aiter__(self):
        return self._stream()

    async def _stream(self):
        for msg in self._replay:
            yield msg
        while True:
            msg = await self._queue.get()
            if msg is None:
                break
            yield msg


def _finalize_system_prompt(
    base: str,
    preset: dict,
    campaign_prompt_override: str | None = None,
) -> str:
    prompt = base + "\n\n" + VOICE_DELIVERY_RULES
    prompt += "\n\n## PRESET STYLE (FOLLOW STRICTLY)\n" + preset["style_instructions"]
    if campaign_prompt_override and str(campaign_prompt_override).strip():
        prompt += "\n\n## CAMPAIGN-SPECIFIC INSTRUCTIONS (FOLLOW STRICTLY)\n" + str(campaign_prompt_override).strip()
    return prompt


def _apply_profile_prompt_override(prompt: str, profile_prompt_override: str | None) -> str:
    if profile_prompt_override and str(profile_prompt_override).strip():
        prompt += "\n\n## AGENT PROFILE OVERRIDE\n" + str(profile_prompt_override).strip()
    return prompt


def _append_lead_contact_hints(prompt: str, lead: Lead | None) -> str:
    if not lead or not (lead.email or "").strip():
        return prompt
    em = lead.email.strip()
    return (
        prompt
        + "\n\n## LEAD CONTACT ON FILE\n"
        + f"The person you are speaking with provided email {em} before this call. "
        + "You already have it on file - do not make them repeat it from scratch unless they want to change it. "
        + "Before you end the call, confirm once in a friendly way, for example: "
        + f'Just to confirm, your email is {em} - is that correct? '
        + "If they confirm, call update_lead_email with verification_pass=1; do not ask them to confirm the same email again."
    )


def _get_system_prompt(
    tenant: Tenant,
    call_type: str = "cold_call",
    lead: Lead = None,
    db: Session = None,
    preset_id: str = "",
    campaign_prompt_override: str | None = None,
    profile_prompt_override: str | None = None,
    campaign_id=None,
) -> str:
    """Build the system prompt for the AI agent, including preset style instructions."""
    if preset_id:
        preset = get_preset(preset_id) or get_default_preset()
    else:
        preset = get_preset(tenant.agent_voice_preset or "") or get_default_preset()
    preset_id = preset.get("id", "")

    if call_type and call_type.startswith("inbound"):
        custom_prompt = getattr(tenant, "inbound_prompt", None)
        if custom_prompt and custom_prompt.strip():
            base = custom_prompt.format(
                company_name=tenant.name,
                agent_name=tenant.agent_name or "Sarah",
                company_description=tenant.company_description or "A professional services company.",
                knowledge_context="Use the get_company_info function to search the knowledge base for ANY question.",
            )
        else:
            base = INBOUND_CALL_PROMPT.format(
                company_name=tenant.name,
                agent_name=tenant.agent_name or "Sarah",
                company_description=tenant.company_description or "A professional services company.",
                knowledge_context="Use the get_company_info function to search the knowledge base for ANY question.",
            )
        return _append_lead_contact_hints(
            _apply_profile_prompt_override(
                _finalize_system_prompt(base, preset, campaign_prompt_override),
                profile_prompt_override,
            ),
            lead,
        )

    if preset_id == "customer_support":
        base = CUSTOMER_SUPPORT_PROMPT.format(
            company_name=tenant.name,
            agent_name=tenant.agent_name or "Sarah",
            company_description=tenant.company_description or "A professional services company.",
            knowledge_context="Use the get_company_info function to search the knowledge base for ANY question.",
        )
    elif preset_id == "ecommerce_order_taker":
        base = ECOMMERCE_ORDER_PROMPT.format(
            company_name=tenant.name,
            agent_name=tenant.agent_name or "Sarah",
            company_description=tenant.company_description or "A professional services company.",
            knowledge_context="Use the get_company_info function to look up products, pricing, and details.",
        )
    elif call_type == "follow_up" and lead:
        last_call = None
        lead_status = lead.status or "contacted"
        last_summary = "No previous call notes available"
        interest_level = "unknown"
        if db:
            from app.services.campaign_membership_state import followup_context

            ctx = followup_context(db, campaign_id, lead)
            lead_status = ctx["status"] or lead_status
            last_call = ctx.get("last_call")
            last_summary = ctx.get("summary") or last_summary
            interest_level = ctx.get("interest_level") or interest_level
            if ctx.get("notes") and ctx["notes"] not in last_summary:
                last_summary = (last_summary + "\nNotes: " + ctx["notes"]).strip()

        meeting_info = ""
        meeting_context = ""
        if lead.meeting_time:
            meeting_info = lead.meeting_time.strftime("%A, %B %d at %I:%M %p")
            meeting_context = f"- Scheduled Meeting: {meeting_info}"

        base = FOLLOW_UP_CALL_PROMPT.format(
            company_name=tenant.name,
            agent_name=tenant.agent_name or "Sarah",
            lead_name=lead.name or "there",
            lead_status=lead_status,
            last_call_summary=last_summary,
            interest_level=interest_level,
            meeting_context=meeting_context,
            meeting_info=meeting_info or "the scheduled time",
            company_description=tenant.company_description or "A professional services company.",
            knowledge_context="Use the get_company_info function to look up specific company details when asked.",
        )
    else:
        base = DEFAULT_COLD_CALL_PROMPT.format(
            company_name=tenant.name,
            agent_name=tenant.agent_name or "Sarah",
            company_description=tenant.company_description or "A professional services company.",
            knowledge_context="Use the get_company_info function to look up specific company details when asked.",
        )

    return _append_lead_contact_hints(
        _apply_profile_prompt_override(
            _finalize_system_prompt(base, preset, campaign_prompt_override),
            profile_prompt_override,
        ),
        lead,
    )


def _get_tools(call_type: str = "cold_call", preset_id: str = "") -> list:
    """Define the tools (functions) the AI agent can call during the conversation."""
    # Inbound calls: knowledge base, scheduling, email, end_call
    if call_type and call_type.startswith("inbound"):
        return [
            {
                "type": "function",
                "name": "get_company_info",
                "description": "Search the company knowledge base for information about products, services, pricing, or policies. Use this for ANY question the caller asks.",
                "parameters": {
                    "type": "object",
                    "properties": {"query": {"type": "string", "description": "The question or topic to search for"}},
                    "required": ["query"],
                },
            },
            {
                "type": "function",
                "name": "check_lead_email",
                "description": "Check if we already have the caller's email on file.",
                "parameters": {"type": "object", "properties": {}},
            },
            {
                "type": "function",
                "name": "update_lead_email",
                "description": (
                    "Save the caller's email after one verbal confirmation (read-back and they say yes). "
                    "If they spell it letter-by-letter, assemble the exact address from those letters. "
                    "Use verification_pass=1 after they confirm the read-back. Required before schedule_meeting."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "email": {"type": "string", "description": "The email address"},
                        "verification_pass": {
                            "type": "integer",
                            "description": "Use 1 after they confirm the read-back on the call",
                        },
                    },
                    "required": ["email", "verification_pass"],
                },
            },
            {
                "type": "function",
                "name": "check_availability",
                "description": "Check calendar availability for a given date. Returns available time slots.",
                "parameters": {
                    "type": "object",
                    "properties": {"date": {"type": "string", "description": "Date to check YYYY-MM-DD"}},
                    "required": ["date"],
                },
            },
            {
                "type": "function",
                "name": "schedule_meeting",
                "description": (
                    "Schedule after availability, date/time double-confirm, and update_lead_email "
                    "(verification_pass=1) after the caller confirmed their email once on the call."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "date": {"type": "string", "description": "Meeting date YYYY-MM-DD"},
                        "time": {"type": "string", "description": "Meeting time HH:MM (24h)"},
                        "lead_name": {"type": "string", "description": "Caller's name"},
                        "email": {"type": "string", "description": "Caller's email for the invite"},
                    },
                    "required": ["date", "time", "lead_name", "email"],
                },
            },
            {
                "type": "function",
                "name": "reschedule_meeting",
                "description": "Reschedule an existing appointment. Use check_availability first for the new date.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "new_date": {"type": "string", "description": "New meeting date YYYY-MM-DD"},
                        "new_time": {"type": "string", "description": "New meeting time HH:MM (24h)"},
                        "reason": {"type": "string", "description": "Brief reason"},
                    },
                    "required": ["new_date", "new_time"],
                },
            },
            {
                "type": "function",
                "name": "confirm_appointment",
                "description": "Confirm the caller's existing scheduled appointment on file (read date/time back to them).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "notes": {"type": "string", "description": "Optional confirmation notes"},
                    },
                },
            },
            {
                "type": "function",
                "name": "transfer_to_live_agent",
                "description": (
                    "Transfer the caller to a live human when they explicitly ask for a person, manager, "
                    "representative, or live agent (not for general product questions you can answer)."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "reason": {"type": "string", "description": "Why they asked for a human"},
                    },
                    "required": ["reason"],
                },
            },
            {
                "type": "function",
                "name": "log_lead_response",
                "description": "Log the caller's interest level and key points from the conversation.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "interest_level": {"type": "string", "enum": ["hot", "warm", "cold", "not_interested"]},
                        "notes": {"type": "string", "description": "Key points from the caller"},
                    },
                    "required": ["interest_level", "notes"],
                },
            },
            {
                "type": "function",
                "name": "end_call",
                "description": END_CALL_TOOL_DESCRIPTION,
                "parameters": {
                    "type": "object",
                    "properties": {"reason": {"type": "string", "description": "Brief reason"}},
                    "required": ["reason"],
                },
            },
        ]

    # Customer support: only knowledge base + end_call
    if preset_id == "customer_support":
        return [
            {
                "type": "function",
                "name": "get_company_info",
                "description": "Search the company knowledge base. Use for ANY question about products, services, pricing, or policies.",
                "parameters": {
                    "type": "object",
                    "properties": {"query": {"type": "string", "description": "The question or topic to search for"}},
                    "required": ["query"],
                },
            },
            {
                "type": "function",
                "name": "transfer_to_live_agent",
                "description": (
                    "Transfer the caller to a live human when they explicitly ask for a person, manager, "
                    "representative, or live agent."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "reason": {"type": "string", "description": "Why they asked for a human"},
                    },
                    "required": ["reason"],
                },
            },
            {
                "type": "function",
                "name": "end_call",
                "description": END_CALL_TOOL_DESCRIPTION,
                "parameters": {
                    "type": "object",
                    "properties": {"reason": {"type": "string", "description": "Brief reason"}},
                    "required": ["reason"],
                },
            },
        ]

    tools = [
        {
            "type": "function",
            "name": "get_company_info",
            "description": "Search the company knowledge base for information. Use when the lead asks about products, services, pricing, or company details.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "The question or topic to search for",
                    }
                },
                "required": ["query"],
            },
        },
        {
            "type": "function",
            "name": "check_lead_email",
            "description": "Check if we already have the lead's email on file. Call this ONLY when the lead has agreed to schedule a meeting and you need their email for the invite. Never call at the start of the call.",
            "parameters": {
                "type": "object",
                "properties": {},
            },
        },
        {
            "type": "function",
            "name": "update_lead_email",
            "description": (
                "Save the lead's email after ONE verbal confirmation (read the email back and they say yes). "
                "If they SPELL the address letter-by-letter, build the exact string from those letters "
                "(e.g. S-A-M-I-U at consultant dot com -> samiu@consultant.com). Never guess or reuse an old email on file. "
                "Use verification_pass=1 after they confirm the read-back. Required before schedule_meeting."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "email": {
                        "type": "string",
                        "description": "Full email exactly as confirmed/spelled on the call (user@domain.com)",
                    },
                    "verification_pass": {
                        "type": "integer",
                        "description": "Use 1 after they confirm the read-back on the call",
                    },
                },
                "required": ["email", "verification_pass"],
            },
        },
        {
            "type": "function",
            "name": "check_availability",
            "description": "Check our calendar availability for a given date. Call this BEFORE proposing specific meeting times to the lead. Returns available time slots for that day.",
            "parameters": {
                "type": "object",
                "properties": {
                    "date": {"type": "string", "description": "Date to check YYYY-MM-DD"},
                },
                "required": ["date"],
            },
        },
        {
            "type": "function",
            "name": "schedule_meeting",
            "description": (
                "Schedule after check_availability, date/time confirmed twice, and update_lead_email "
                "with verification_pass=1 (email confirmed once on the call)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "date": {"type": "string", "description": "Meeting date YYYY-MM-DD"},
                    "time": {"type": "string", "description": "Meeting time HH:MM (24h)"},
                    "lead_name": {"type": "string", "description": "Name of the lead"},
                    "email": {"type": "string", "description": "Lead's email for the invite"},
                },
                "required": ["date", "time", "lead_name", "email"],
            },
        },
        {
            "type": "function",
            "name": "log_lead_response",
            "description": "Log the lead's interest level and key points from the conversation.",
            "parameters": {
                "type": "object",
                "properties": {
                    "interest_level": {
                        "type": "string",
                        "enum": ["hot", "warm", "cold", "not_interested"],
                    },
                    "notes": {"type": "string", "description": "Key points from the lead"},
                },
                "required": ["interest_level", "notes"],
            },
        },
        {
            "type": "function",
            "name": "transfer_to_live_agent",
            "description": (
                "Transfer to a live human when they explicitly ask for a person, manager, "
                "representative, live agent, or want to talk to a human (not for normal sales Q&A you can answer)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "reason": {"type": "string", "description": "Why they asked for a human"},
                },
                "required": ["reason"],
            },
        },
        {
            "type": "function",
            "name": "end_call",
            "description": END_CALL_TOOL_DESCRIPTION,
            "parameters": {
                "type": "object",
                "properties": {
                    "reason": {"type": "string", "description": "Brief reason: e.g. 'lead said goodbye', 'call ended naturally'"},
                },
                "required": ["reason"],
            },
        },
    ]

    # Ecommerce order taker: get_company_info, save_order, end_call
    if preset_id == "ecommerce_order_taker":
        tools = [
            {
                "type": "function",
                "name": "get_company_info",
                "description": "Search the knowledge base for products, pricing, and details.",
                "parameters": {
                    "type": "object",
                    "properties": {"query": {"type": "string", "description": "Product or topic to search"}},
                    "required": ["query"],
                },
            },
            {
                "type": "function",
                "name": "save_order",
                "description": "Save an order to the spreadsheet. Call when the customer confirms their order with: name, product_id, product_name, quantity, price, address, phone_number.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "customer_name": {"type": "string", "description": "Customer name"},
                        "product_id": {"type": "string", "description": "Product ID or SKU"},
                        "product_name": {"type": "string", "description": "Product name"},
                        "quantity": {"type": "integer", "description": "Quantity ordered"},
                        "price": {"type": "number", "description": "Price per unit or total"},
                        "address": {"type": "string", "description": "Shipping address"},
                        "phone_number": {"type": "string", "description": "Customer phone"},
                        "status": {"type": "string", "description": "Order status, e.g. pending or confirmed"},
                    },
                    "required": ["customer_name", "product_name", "quantity", "price", "address", "phone_number"],
                },
            },
            {
                "type": "function",
                "name": "end_call",
                "description": "End the call when done.",
                "parameters": {
                    "type": "object",
                    "properties": {"reason": {"type": "string"}},
                    "required": ["reason"],
                },
            },
        ]
        return tools

    if call_type == "follow_up":
        tools.append({
            "type": "function",
            "name": "reschedule_meeting",
            "description": "Reschedule an existing meeting to a new date/time. Use when the lead wants to change their scheduled meeting. Call check_availability first to find open slots.",
            "parameters": {
                "type": "object",
                "properties": {
                    "new_date": {"type": "string", "description": "New meeting date YYYY-MM-DD"},
                    "new_time": {"type": "string", "description": "New meeting time HH:MM (24h)"},
                    "reason": {"type": "string", "description": "Brief reason for rescheduling"},
                },
                "required": ["new_date", "new_time"],
            },
        })

    return tools


_STREAMABLE_CALL_STATUSES = frozenset({"initiated", "ringing", "in_progress", "answered"})


def _build_realtime_session_update(
    *,
    instructions: str,
    voice: str,
    tools: list,
    use_elevenlabs_tts: bool = False,
) -> dict:
    """OpenAI Realtime GA session.update payload (Twilio G.711 u-law = audio/pcmu)."""
    speed = float(settings.OPENAI_REALTIME_OUTPUT_SPEED or 0.9)
    speed = max(0.25, min(1.5, speed))
    vad_threshold = float(settings.OPENAI_REALTIME_VAD_THRESHOLD or 0.62)
    silence_ms = int(settings.OPENAI_REALTIME_SILENCE_DURATION_MS or 450)
    prefix_ms = int(settings.OPENAI_REALTIME_PREFIX_PADDING_MS or 200)
    noise_type = (settings.OPENAI_REALTIME_NOISE_REDUCTION or "far_field").strip()
    input_audio: dict = {
        "format": {"type": "audio/pcmu"},
        "turn_detection": {
            "type": "server_vad",
            "create_response": True,
            "interrupt_response": True,
            "threshold": vad_threshold,
            "prefix_padding_ms": prefix_ms,
            "silence_duration_ms": silence_ms,
        },
    }
    if noise_type in ("near_field", "far_field"):
        input_audio["noise_reduction"] = {"type": noise_type}
    input_audio["transcription"] = {
        "model": (settings.OPENAI_REALTIME_INPUT_TRANSCRIPTION_MODEL or "whisper-1").strip(),
        "language": "en",
    }
    model = (settings.OPENAI_REALTIME_MODEL or "gpt-realtime").strip()
    if use_elevenlabs_tts:
        return {
            "type": "realtime",
            "model": model,
            "instructions": instructions,
            "output_modalities": ["text"],
            "audio": {"input": input_audio},
            "tools": tools,
            "tool_choice": "auto",
        }
    return {
        "type": "realtime",
        "model": model,
        "instructions": instructions,
        "output_modalities": ["audio"],
        "audio": {
            "input": input_audio,
            "output": {
                "format": {"type": "audio/pcmu"},
                "voice": voice,
                "speed": speed,
            },
        },
        "tools": tools,
        "tool_choice": "auto",
    }


def _stream_is_authorized(call, tenant_id: str) -> bool:
    """Media stream is only for a live call owned by the tenant in the URL."""
    if call is None:
        return False
    if str(call.tenant_id) != str(tenant_id):
        return False
    return (call.status or "initiated") in _STREAMABLE_CALL_STATUSES


def _is_inbound_call_type(call_type: str) -> bool:
    return bool(call_type and str(call_type).startswith("inbound"))


def _is_outbound_voice_call(call_type: str, direction: str) -> bool:
    if (direction or "").strip().lower() == "inbound":
        return False
    return not _is_inbound_call_type(call_type)


def _outbound_wait_for_callee_speech() -> bool:
    return bool(getattr(settings, "OUTBOUND_WAIT_FOR_CALLEE_SPEECH", True))


def _build_greeting_pair(
    *,
    call_type: str,
    preset_id: str,
    lead_name: str,
    company: str,
    agent_name: str,
    tenant: Tenant,
    lead: Lead | None,
) -> tuple[str, str | None]:
    """
    Model steering text plus an optional fixed spoken line for immediate outbound playback.
    Inbound calls only use the instruction (caller may speak first).
    """
    if _is_inbound_call_type(call_type):
        custom_greeting = getattr(tenant, "inbound_greeting", "") or ""
        if custom_greeting:
            greeting_instruction = (
                f"[System: Inbound call connected. Someone is calling {company}. You are {agent_name}, the receptionist. "
                f"Start with: '{custom_greeting}' then listen to what the caller needs. "
                f"You ARE {company}. Be warm and helpful.]"
            )
        else:
            greeting_instruction = (
                f"[System: Inbound call connected. Someone is calling {company}. You are {agent_name}, the receptionist. "
                f"Start with: 'Thanks for calling {company}, this is {agent_name}. How can I help you today?' "
                f"Then LISTEN to what the caller needs. Don't pitch anything - wait for them to speak. "
                f"You ARE {company}. Be warm, patient, and helpful.]"
            )
        return greeting_instruction, None

    wait_callee = _outbound_wait_for_callee_speech()

    if preset_id == "ecommerce_order_taker":
        spoken = (
            f"Hi, this is {agent_name} from {company}. "
            "I'm calling to see if you're interested in our products or would like to place an order."
        )
        if wait_callee:
            greeting_instruction = (
                f"[System: Outbound call connected. You are {agent_name} from {company}. "
                f"Stay SILENT until the lead says hello or speaks first. "
                f"When they speak, greet with something like: '{spoken}' You ARE {company}.]"
            )
            return greeting_instruction, None
        greeting_instruction = (
            f"[System: Outbound call connected  -  lead just answered. You are {agent_name} from {company}. "
            f"Speak your greeting immediately; do NOT wait for them to say hello. "
            f"Start with: '{spoken}' Speak at a calm pace. You ARE {company}.]"
        )
        return greeting_instruction, spoken

    if preset_id == "customer_support":
        spoken = f"Hi, this is {agent_name} from {company}. How can I help you today?"
        if wait_callee:
            greeting_instruction = (
                f"[System: Outbound call connected. You are {agent_name} from {company} customer support. "
                f"Do NOT speak until the lead says hello or speaks. Then help them. Example opener: '{spoken}' "
                f"Use get_company_info for questions. You ARE {company}.]"
            )
            return greeting_instruction, None
        greeting_instruction = (
            f"[System: Outbound call connected  -  lead just answered. You are {agent_name} from {company} customer support. "
            f"Speak immediately without waiting. Start: '{spoken}' "
            f"Use get_company_info for any question. You ARE {company}.]"
        )
        return greeting_instruction, spoken

    if call_type == "follow_up" and lead:
        spoken = f"Hey {lead_name}! It's {agent_name} from {company}, how's it going?"
        meeting_hint = ""
        if lead.status == "meeting_scheduled" and lead.meeting_time:
            meeting_hint = (
                f" You have a meeting with them on {lead.meeting_time.strftime('%A, %B %d at %I:%M %p')}. "
                "This is a reminder call - confirm they're still available."
            )
        elif lead.status == "interested":
            meeting_hint = " They showed interest last time but didn't book. Follow up warmly and try to close a meeting."
        elif lead.status == "not_interested":
            meeting_hint = " They said no last time. Be gentle and respectful. One soft re-approach only."
        else:
            meeting_hint = " You spoke before. Re-engage naturally and see if they're interested."
        if wait_callee:
            greeting_instruction = (
                f"[System: Follow-up outbound connected. You're {agent_name} calling {lead_name} from {company}. "
                f"Stay SILENT until they say hello or speak. Then greet warmly, e.g. '{spoken}'{meeting_hint} "
                f"You ARE {company}.]"
            )
            return greeting_instruction, None
        greeting_instruction = (
            f"[System: Follow-up outbound call connected  -  lead just answered. You're {agent_name} calling {lead_name} from {company}. "
            f"Speak your greeting immediately; do NOT wait for hello. "
            f"Greet them: '{spoken}'{meeting_hint} "
            f"Be warm, familiar, and clear  -  not rushed. You ARE {company}.]"
        )
        return greeting_instruction, spoken

    spoken = f"Hi {lead_name}, this is {agent_name} from {company}. Do you have a quick moment?"
    if wait_callee:
        greeting_instruction = (
            f"[System: Outbound cold call connected. You're {agent_name} calling {lead_name} from {company}. "
            f"Do NOT speak until the lead says hello, hi, yes, or any clear words (they may still be lifting the phone). "
            f"After they speak first, introduce yourself naturally, e.g.: '{spoken}' "
            f"Speak at a calm pace. You ARE {company}.]"
        )
        return greeting_instruction, None
    greeting_instruction = (
        f"[System: Outbound cold call connected  -  lead just answered. You're {agent_name} calling {lead_name} from {company}. "
        f"Speak your greeting immediately; do NOT wait for them to say hello. "
        f"Start with a warm, clear greeting  -  finish the full sentence before pausing: "
        f"'{spoken}' Speak at a calm pace. Do NOT use placeholders. You ARE {company}.]"
    )
    return greeting_instruction, spoken


async def _try_connect_openai_realtime(call_id: str, tenant_id: str):
    """Start OpenAI Realtime WS in parallel with Twilio stream handshake when URL carries call ids."""
    if not call_id or not tenant_id:
        return None
    db = SessionLocal()
    try:
        call = db.query(Call).filter(Call.id == call_id).first()
        tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
        if not tenant or not _stream_is_authorized(call, tenant_id):
            return None
        headers = {"Authorization": f"Bearer {settings.OPENAI_API_KEY}"}
        return await websockets.connect(_openai_realtime_ws_url(), additional_headers=headers)
    except Exception as exc:
        logger.debug("Parallel OpenAI connect skipped (call_id=%s): %s", call_id, exc)
        return None
    finally:
        db.close()


async def _deferred_live_transfer(call_id: str, tenant_id: str, to_number: str, reason: str) -> None:
    """Brief pause so the agent can say 'connecting you', then Twilio Dial."""
    await asyncio.sleep(2.0)
    db = SessionLocal()
    try:
        from app.services.calling_service import CallingService

        call = db.query(Call).filter(Call.id == call_id).first()
        tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
        sess = active_sessions.get(call_id) or {}
        if not call or not tenant or not call.vapi_call_id or sess.get("transfer_completed"):
            return
        try:
            CallingService(tenant).redirect_call_to_live_agent(call.vapi_call_id, tenant, to_number)
            call.transfer_status = "completed"
            call.transferred_to = to_number
            call.ended_reason = "transferred"
            call.status = "in_progress"
            meta = dict(call.call_data or {})
            meta["transfer_reason"] = (reason or "")[:500]
            call.call_data = meta
            db.commit()
            sess["transfer_completed"] = True
            sess["transfer_in_progress"] = False
            sess["hangup_authorized"] = True
            logger.info("[%s] Live transfer completed to configured agent", call_id)
        except Exception as exc:
            call.transfer_status = "failed"
            db.commit()
            sess["transfer_in_progress"] = False
            logger.error("[%s] Live transfer failed: %s", call_id, exc, exc_info=True)
    finally:
        db.close()


async def _outbound_greeting_watchdog(
    call_id: str,
    openai_ws,
    spoken_greeting: str,
    greet_modalities: list,
    use_elevenlabs: bool,
    twilio_ws,
) -> None:
    """If no audio reached the callee shortly after answer, force another greeting attempt."""
    await asyncio.sleep(4.0 if use_elevenlabs else 2.0)
    sess = active_sessions.get(call_id)
    if not sess or sess.get("greeting_played"):
        return
    if use_elevenlabs and (sess.get("el_tts_queued_text") or "").strip():
        logger.debug("[%s] Outbound greeting watchdog: ElevenLabs still pending", call_id)
    logger.warning("[%s] Outbound greeting stalled; retrying", call_id)
    try:
        await openai_ws.send(
            json.dumps(
                {
                    "type": "response.create",
                    "response": {
                        "output_modalities": greet_modalities,
                        "tool_choice": "none",
                        "instructions": (
                            "The lead just answered the phone. Speak immediately without waiting "
                            f"for them to say hello. Say exactly: {spoken_greeting}"
                        ),
                    },
                }
            )
        )
    except Exception as exc:
        logger.warning("[%s] Outbound greeting retry failed: %s", call_id, exc)
    if use_elevenlabs and not (sess.get("el_tts_queued_text") or "").strip():
        _enqueue_elevenlabs_tts(twilio_ws, call_id, spoken_greeting)


async def _hangup_twilio_if_still_active(call_id: str, tenant_id: str) -> None:
    """Hang up Twilio only when end_call was authorized (caller asked to end). Never hang up on bridge errors."""
    if not call_id or not tenant_id:
        return
    sess = active_sessions.get(call_id) or {}
    if not sess.get("hangup_authorized"):
        logger.info(
            "Media bridge ended for call %s without user-requested hangup; leaving Twilio leg for caller to disconnect",
            call_id,
        )
        return
    db = SessionLocal()
    try:
        call = db.query(Call).filter(Call.id == call_id).first()
        tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
        if not call or not tenant or not call.vapi_call_id:
            return
        try:
            from app.services.calling_service import CallingService, _twilio_client

            client = _twilio_client(tenant)
            twilio_call = client.calls(call.vapi_call_id).fetch()
            if twilio_call.status in ("completed", "canceled", "failed", "busy", "no-answer"):
                return
            CallingService().end_call(call.vapi_call_id, tenant)
            logger.info("Hung up Twilio call %s after authorized end_call", call.vapi_call_id)
        except Exception as exc:
            logger.warning("Could not hang up Twilio call for %s: %s", call_id, exc)
    finally:
        db.close()


async def handle_twilio_stream(websocket, call_id: str, tenant_id: str):
    """
    Main handler for a Twilio Media Stream WebSocket connection.
    Bridges audio between Twilio and OpenAI Realtime API.
    Twilio sends call_id and tenant_id in the 'start' message customParameters.
    """
    stream_sid = None
    openai_ws = None
    transcript_parts = []
    db = SessionLocal()
    capacity_acquired = False
    msg_queue: asyncio.Queue = asyncio.Queue()

    async def _pump_twilio_inbound() -> None:
        try:
            async for msg in websocket.iter_text():
                await msg_queue.put(msg)
        except Exception as exc:
            logger.debug("Twilio inbound pump stopped (call_id=%s): %s", call_id or "?", exc)
        finally:
            await msg_queue.put(None)

    pump_task = asyncio.create_task(_pump_twilio_inbound())
    prewarmed = take_outbound_openai_prewarm(call_id) if call_id else None
    early_openai_task = prewarmed or (
        asyncio.create_task(_try_connect_openai_realtime(call_id, tenant_id))
        if call_id and tenant_id
        else None
    )
    if prewarmed:
        logger.info("[%s] Using pre-warmed OpenAI Realtime connection", call_id)

    try:
        # Read until Twilio "start" while a background task keeps draining the socket (OpenAI setup can take 1-2s).
        stream_call_type = ""
        replay: list[str] = []
        try:
            while True:
                msg = await asyncio.wait_for(msg_queue.get(), timeout=45.0)
                if msg is None:
                    logger.error("Twilio media stream closed before start event (call_id=%s)", call_id or "?")
                    return
                replay.append(msg)
                try:
                    data = json.loads(msg)
                except json.JSONDecodeError:
                    continue
                if data.get("event") == "start":
                    params = data.get("start", {}).get("customParameters", {}) or {}
                    if not call_id:
                        call_id = params.get("call_id", "") or call_id
                    if not tenant_id:
                        tenant_id = params.get("tenant_id", "") or tenant_id
                    stream_call_type = params.get("call_type", "") or stream_call_type
                    break
        except asyncio.TimeoutError:
            logger.error("Timed out waiting for Twilio start event (call_id=%s)", call_id or "?")
            return

        if not call_id or not tenant_id:
            logger.error("Missing call_id or tenant_id in WebSocket stream")
            return

        # Load tenant and call data
        tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
        call = db.query(Call).filter(Call.id == call_id).first()
        lead = db.query(Lead).filter(Lead.id == call.lead_id).first() if call else None

        if not tenant:
            logger.error(f"Tenant {tenant_id} not found")
            return

        # The stream URL is public, so prove this call really belongs to this
        # tenant and is still live before spending the tenant's realtime minutes.
        if not _stream_is_authorized(call, tenant_id):
            logger.warning(
                "Rejecting media stream: call %s is not an active call for tenant %s",
                call_id,
                tenant_id,
            )
            try:
                await websocket.close(code=1008, reason="unauthorized_stream")
            except Exception:
                pass
            return

        ok_cap, cap_reason = try_acquire_live_slot(tenant_id)
        if not ok_cap:
            logger.warning(
                "Live call capacity reached for tenant %s (%s); closing media stream",
                tenant_id,
                cap_reason,
            )
            try:
                await websocket.close(code=1008, reason="capacity_full")
            except Exception:
                pass
            return
        capacity_acquired = True

        lead_name = lead.name if lead else "the person"
        call_type = stream_call_type or (call.call_type if call and call.call_type else "cold_call")

        if call and tenant and _is_inbound_call_type(call_type):
            from app.services.inbound_lead_service import ensure_inbound_call_lead

            lead = ensure_inbound_call_lead(db, call, tenant) or lead
            if lead:
                lead_name = lead.name or lead_name

        # Connect to OpenAI Realtime API (often already connected in parallel with Twilio handshake)
        headers = {
            "Authorization": f"Bearer {settings.OPENAI_API_KEY}",
        }
        if early_openai_task is not None:
            openai_ws = await early_openai_task
            early_openai_task = None
        if not openai_ws:
            try:
                openai_ws = await websockets.connect(_openai_realtime_ws_url(), additional_headers=headers)
            except Exception as e:
                logger.error(
                    f"OpenAI Realtime API connection failed for call {call_id}: {e}. "
                    "Check OPENAI_API_KEY and Realtime API access."
                )
                _flag_ai_connect_failed(call_id, e)
                raise

        campaign = None
        campaign_prompt_override = None
        if call and call.campaign_id:
            from app.models.campaign import Campaign

            campaign = db.query(Campaign).filter(Campaign.id == call.campaign_id).first()
            if campaign and campaign.agent_prompt_override:
                campaign_prompt_override = campaign.agent_prompt_override

        direction = (call.direction if call and call.direction else "outbound") or "outbound"
        voice_resolution = resolve_voice_agent(
            db,
            tenant=tenant,
            campaign=campaign,
            call_type=call_type,
            direction=direction,
        )
        preset = voice_resolution.preset
        preset_id = voice_resolution.preset_id
        profile_prompt_override = (
            voice_resolution.profile.system_prompt_override
            if voice_resolution.profile
            else None
        )

        log_voice_routing(
            db,
            tenant_id=tenant.id,
            resolution=voice_resolution,
            call_id=call.id if call else None,
            campaign_id=campaign.id if campaign else None,
            lead_id=lead.id if lead else None,
            call_type=call_type,
        )

        logger.info(
            "VOICE_ROUTE preset=%s channel=%s reason=%s call=%s campaign=%s",
            preset_id,
            voice_resolution.channel,
            voice_resolution.reason,
            call_id,
            campaign.id if campaign else None,
        )

        from app.utils.elevenlabs_voice import (
            elevenlabs_tts_skip_reason,
            resolve_elevenlabs_voice_id,
        )
        from app.utils.provider_pricing import load_provider_pricing

        el_skip = elevenlabs_tts_skip_reason(db)
        use_elevenlabs = el_skip is None
        el_cfg = load_provider_pricing(db).elevenlabs
        el_voice_id = resolve_elevenlabs_voice_id(db, preset_id) if use_elevenlabs else ""
        if use_elevenlabs and not el_voice_id:
            logger.warning(
                "[%s] ElevenLabs enabled but no voice_id for preset %s; using OpenAI audio",
                call_id,
                preset_id,
            )
            use_elevenlabs = False
        elif el_skip:
            logger.info("[%s] Voice TTS=openai (%s)", call_id, el_skip)
        if use_elevenlabs:
            logger.info("[%s] Voice TTS=elevenlabs preset=%s voice_id=%s", call_id, preset_id, el_voice_id)

        company = tenant.name or "our company"
        agent_name = tenant.agent_name or "Sarah"
        greeting_instruction, spoken_greeting = _build_greeting_pair(
            call_type=call_type,
            preset_id=preset_id,
            lead_name=lead_name,
            company=company,
            agent_name=agent_name,
            tenant=tenant,
            lead=lead,
        )
        outbound_call = _is_outbound_voice_call(call_type, direction)
        wait_callee = outbound_call and _outbound_wait_for_callee_speech()

        # Track session. Grace period: don't send lead audio to OpenAI until agent has spoken,
        # so line noise doesn't trigger speech_started and cancel the greeting.
        campaign_doc_id = None
        catalog_doc_id = None
        product_project_id = None
        if campaign:
            if getattr(campaign, "knowledge_document_id", None):
                campaign_doc_id = str(campaign.knowledge_document_id)
            if getattr(campaign, "catalog_knowledge_document_id", None):
                catalog_doc_id = str(campaign.catalog_knowledge_document_id)
            if getattr(campaign, "product_project_id", None):
                product_project_id = str(campaign.product_project_id)

        active_sessions[call_id] = {
            "stream_sid": None,
            "openai_ws": openai_ws,
            "twilio_ws": websocket,
            "transcript": [],
            "start_time": datetime.utcnow(),
            "greeting_played": False,
            "grace_period_active": not wait_callee,
            "outbound_wait_for_callee": wait_callee,
            "preset_id": preset_id,
            "knowledge_document_id": campaign_doc_id,
            "catalog_knowledge_document_id": catalog_doc_id,
            "product_project_id": product_project_id,
            # OpenAI often emits greeting audio before Twilio sends streamSid - buffer until then.
            "pending_twilio_audio": deque(maxlen=600),
            "in_scheduling_flow": False,
            "email_schedule_ready": False,
            "caller_end_requested": False,
            "hangup_authorized": False,
            "use_elevenlabs_tts": use_elevenlabs,
            "elevenlabs_voice_id": el_voice_id if use_elevenlabs else "",
            "elevenlabs_model_id": el_cfg.default_model_id if use_elevenlabs else "",
            "elevenlabs_output_format": el_cfg.output_format if use_elevenlabs else "",
            "elevenlabs_fallback_openai": el_cfg.fallback_to_openai if use_elevenlabs else False,
            "elevenlabs_chars": 0,
            "assistant_output_text": "",
            "elevenlabs_tts_queue": None,
            "elevenlabs_tts_task": None,
            "elevenlabs_tts_cancel": False,
            "el_tts_queued_text": "",
            "outbound_instant_greeting_text": spoken_greeting if outbound_call else "",
        }

        if use_elevenlabs:
            _start_elevenlabs_tts_worker(websocket, call_id)
            asyncio.create_task(
                _warm_elevenlabs_voice(
                    call_id,
                    el_voice_id,
                    el_cfg.default_model_id,
                    el_cfg.output_format,
                )
            )
            if outbound_call and spoken_greeting and not wait_callee:
                logger.info("[%s] Outbound instant greeting (pre-session ElevenLabs)", call_id)
                _enqueue_elevenlabs_tts(websocket, call_id, spoken_greeting)

        base_instructions = _get_system_prompt(
            tenant,
            call_type=call_type,
            lead=lead,
            db=db,
            preset_id=preset_id,
            campaign_prompt_override=campaign_prompt_override,
            profile_prompt_override=profile_prompt_override,
            campaign_id=campaign.id if campaign else None,
        )
        if wait_callee:
            base_instructions += (
                "\n\n## OUTBOUND ANSWER ETIQUETTE (MANDATORY)\n"
                "- Do NOT speak first on this outbound call.\n"
                "- Wait silently until the lead says hello, hi, yes, or any clear speech.\n"
                "- Only after they speak, introduce yourself and continue the call.\n"
                "- Never launch into your pitch while they are silent at pickup."
            )

        session_dict = _build_realtime_session_update(
            instructions=base_instructions,
            voice=preset["voice"],
            tools=_get_tools(call_type, preset_id=preset_id),
            use_elevenlabs_tts=use_elevenlabs,
        )
        session_config = {"type": "session.update", "session": session_dict}
        try:
            await openai_ws.send(json.dumps(session_config))
        except websockets.exceptions.ConnectionClosed as exc:
            logger.error(
                "OpenAI Realtime closed during session.update for call %s (check API key / model access): %s",
                call_id,
                exc,
            )
            _flag_ai_connect_failed(call_id, exc)
            raise

        await openai_ws.send(json.dumps({
            "type": "conversation.item.create",
            "item": {
                "type": "message",
                "role": "user",
                "content": [{"type": "input_text", "text": greeting_instruction}],
            },
        }))

        if wait_callee:
            logger.info("[%s] Outbound: waiting for callee speech before agent speaks", call_id)
        elif outbound_call and spoken_greeting:
            greet_modalities = ["text"] if use_elevenlabs else ["audio"]
            greet_response: dict = {
                "output_modalities": greet_modalities,
                "tool_choice": "none",
            }
            if use_elevenlabs:
                greet_response["instructions"] = (
                    "The lead just answered. Your greeting is playing now via text-to-speech. "
                    "Do not repeat it  -  stay silent on this turn and wait for them to respond."
                )
            else:
                greet_response["instructions"] = (
                    "The lead just answered. Speak immediately without waiting for them to say hello. "
                    f"Say exactly: {spoken_greeting}"
                )
            await openai_ws.send(json.dumps({
                "type": "response.create",
                "response": greet_response,
            }))
            asyncio.create_task(
                _outbound_greeting_watchdog(
                    call_id,
                    openai_ws,
                    spoken_greeting,
                    greet_modalities,
                    use_elevenlabs,
                    websocket,
                )
            )
        elif not outbound_call:
            greet_modalities = ["text"] if use_elevenlabs else ["audio"]
            await openai_ws.send(json.dumps({
                "type": "response.create",
                "response": {
                    "output_modalities": greet_modalities,
                    "tool_choice": "none",
                },
            }))

        twilio_stream = _TwilioQueuedStream(replay, msg_queue)

        # Run both listeners concurrently
        await asyncio.gather(
            _listen_twilio(twilio_stream, openai_ws, call_id, websocket),
            _listen_openai(openai_ws, websocket, call_id, tenant_id, db),
        )

    except websockets.exceptions.ConnectionClosed as exc:
        logger.info(f"WebSocket closed for call {call_id}")
        sess = active_sessions.get(call_id) or {}
        if not sess.get("transcript") and not sess.get("greeting_played"):
            _flag_ai_connect_failed(call_id, exc)
    except Exception as e:
        logger.error(f"Error in call {call_id}: {e}", exc_info=True)
        sess = active_sessions.get(call_id) or {}
        if not sess.get("transcript") and not sess.get("greeting_played"):
            _flag_ai_connect_failed(call_id, e)
    finally:
        # Cleanup
        if early_openai_task is not None and not early_openai_task.done():
            early_openai_task.cancel()
        if openai_ws:
            try:
                await openai_ws.close()
            except Exception:
                pass

        pump_task.cancel()
        try:
            await pump_task
        except asyncio.CancelledError:
            pass
        except Exception:
            pass

        await _hangup_twilio_if_still_active(call_id, tenant_id)

        # Finalize call data
        await _finalize_call(call_id, tenant_id)
        await _stop_elevenlabs_tts_worker(call_id)
        active_sessions.pop(call_id, None)
        if capacity_acquired:
            release_live_slot(tenant_id)
            capacity_acquired = False
        db.close()


async def _flush_pending_twilio_audio(twilio_out_ws, call_id: str, stream_sid: str) -> None:
    """Send AI audio that arrived before Twilio's stream started (race with streamSid)."""
    if not twilio_out_ws or not stream_sid or call_id not in active_sessions:
        return
    pending = active_sessions[call_id].get("pending_twilio_audio")
    if not pending:
        return
    n = len(pending)
    if n:
        logger.info("[%s] Flushing %s buffered AI audio chunk(s) (Twilio streamSid ready)", call_id, n)
    while pending:
        chunk = pending.popleft()
        if not isinstance(chunk, str) or not chunk:
            continue
        try:
            await twilio_out_ws.send_text(
                json.dumps(
                    {
                        "event": "media",
                        "streamSid": stream_sid,
                        "media": {"payload": chunk},
                    }
                )
            )
        except Exception:
            logger.warning("[%s] Failed while flushing pending audio to Twilio", call_id)
            break


async def _send_mulaw_chunk_to_twilio(twilio_ws, call_id: str, audio_delta: str) -> None:
    if not audio_delta or call_id not in active_sessions:
        return
    sess = active_sessions[call_id]
    stream_sid = sess.get("stream_sid")
    if sess.get("twilio_stream_closed"):
        return
    if stream_sid:
        try:
            await twilio_ws.send_text(
                json.dumps(
                    {
                        "event": "media",
                        "streamSid": stream_sid,
                        "media": {"payload": audio_delta},
                    }
                )
            )
        except RuntimeError:
            sess["twilio_stream_closed"] = True
            sess["elevenlabs_tts_cancel"] = True
    else:
        sess["pending_twilio_audio"].append(audio_delta)


_ELEVENLABS_SENTENCE_MIN_CHARS = 18


def _drain_speakable_sentences(buffer: str) -> tuple[list[str], str]:
    """Return leading complete sentences for early TTS; keep incomplete tail in buffer."""
    ready: list[str] = []
    rest = buffer or ""
    while rest:
        rest_l = rest.lstrip()
        if not rest_l:
            break
        m = re.match(r"^(.+?[.!?])(?:\s*)(.*)$", rest_l, re.DOTALL)
        if not m:
            break
        sentence = m.group(1).strip()
        tail = m.group(2) or ""
        if len(sentence) < _ELEVENLABS_SENTENCE_MIN_CHARS:
            break
        ready.append(sentence)
        rest = tail
    return ready, rest


def _enqueue_elevenlabs_tts(twilio_ws, call_id: str, text: str) -> None:
    cleaned = (text or "").strip()
    if not cleaned or call_id not in active_sessions:
        return
    sess = active_sessions[call_id]
    if not sess.get("use_elevenlabs_tts"):
        return
    instant = (sess.get("outbound_instant_greeting_text") or "").strip()
    if instant and not sess.get("greeting_played"):
        low_instant, low_clean = instant.lower(), cleaned.lower()
        if low_clean == low_instant or low_instant.startswith(low_clean) or low_clean in low_instant:
            logger.debug("[%s] Skipping duplicate outbound greeting TTS from model", call_id)
            return
    queue = sess.get("elevenlabs_tts_queue")
    if queue is None:
        return
    try:
        queue.put_nowait(cleaned)
    except asyncio.QueueFull:
        logger.warning("[%s] ElevenLabs TTS queue full; dropping segment", call_id)
        return
    prior = (sess.get("el_tts_queued_text") or "").strip()
    sess["el_tts_queued_text"] = f"{prior} {cleaned}".strip() if prior else cleaned


async def _elevenlabs_tts_worker(twilio_ws, call_id: str) -> None:
    while call_id in active_sessions:
        queue = active_sessions[call_id].get("elevenlabs_tts_queue")
        if queue is None:
            break
        try:
            text = await queue.get()
        except asyncio.CancelledError:
            break
        if text is None:
            break
        if call_id not in active_sessions:
            break
        active_sessions[call_id]["elevenlabs_tts_cancel"] = False
        await _synthesize_agent_text_to_twilio(twilio_ws, call_id, text)


def _start_elevenlabs_tts_worker(twilio_ws, call_id: str) -> None:
    if call_id not in active_sessions:
        return
    sess = active_sessions[call_id]
    if sess.get("elevenlabs_tts_queue") is not None:
        return
    sess["elevenlabs_tts_queue"] = asyncio.Queue(maxsize=32)
    sess["elevenlabs_tts_cancel"] = False
    sess["el_tts_queued_text"] = ""
    sess["elevenlabs_tts_task"] = asyncio.create_task(_elevenlabs_tts_worker(twilio_ws, call_id))


async def _stop_elevenlabs_tts_worker(call_id: str) -> None:
    sess = active_sessions.get(call_id)
    if not sess:
        return
    queue = sess.get("elevenlabs_tts_queue")
    task = sess.get("elevenlabs_tts_task")
    if queue is not None:
        try:
            queue.put_nowait(None)
        except Exception:
            pass
    if task and not task.done():
        try:
            await asyncio.wait_for(task, timeout=45.0)
        except Exception:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
            except Exception:
                pass


async def _warm_elevenlabs_voice(
    call_id: str,
    voice_id: str,
    model_id: str,
    output_format: str,
) -> None:
    """One short synthesis to warm DNS/TLS and ElevenLabs before the greeting."""
    if not voice_id or call_id not in active_sessions:
        return
    from app.services.elevenlabs_service import stream_speech_mulaw_base64

    try:
        async for _chunk in stream_speech_mulaw_base64(
            "Hi.",
            voice_id=voice_id,
            model_id=model_id or "eleven_turbo_v2_5",
            output_format=output_format or "ulaw_8000",
        ):
            break
        logger.info("[%s] ElevenLabs connection warm-up ok", call_id)
    except Exception as e:
        logger.debug("[%s] ElevenLabs warm-up skipped: %s", call_id, e)


def _cancel_elevenlabs_tts_playback(call_id: str) -> None:
    if call_id not in active_sessions:
        return
    sess = active_sessions[call_id]
    if not sess.get("use_elevenlabs_tts"):
        return
    sess["elevenlabs_tts_cancel"] = True
    queue = sess.get("elevenlabs_tts_queue")
    if queue is None:
        return
    try:
        while True:
            queue.get_nowait()
    except asyncio.QueueEmpty:
        pass


async def _synthesize_agent_text_to_twilio(twilio_ws, call_id: str, text: str) -> None:
    cleaned = (text or "").strip()
    if not cleaned or call_id not in active_sessions:
        return
    sess = active_sessions[call_id]
    if not sess.get("use_elevenlabs_tts"):
        return
    voice_id = (sess.get("elevenlabs_voice_id") or "").strip()
    if not voice_id:
        logger.warning("[%s] ElevenLabs enabled but no voice_id for preset", call_id)
        return
    from app.services.elevenlabs_service import stream_speech_mulaw_base64

    model_id = (sess.get("elevenlabs_model_id") or "eleven_turbo_v2_5").strip()
    output_format = (sess.get("elevenlabs_output_format") or "ulaw_8000").strip()
    sess["elevenlabs_chars"] = int(sess.get("elevenlabs_chars") or 0) + len(cleaned)
    logger.info("[%s] ElevenLabs TTS %d chars voice=%s", call_id, len(cleaned), voice_id[:12])
    try:
        sent_audio = False
        async for chunk in stream_speech_mulaw_base64(
            cleaned,
            voice_id=voice_id,
            model_id=model_id,
            output_format=output_format,
        ):
            if sess.get("elevenlabs_tts_cancel"):
                logger.debug("[%s] ElevenLabs TTS stopped (barge-in)", call_id)
                break
            await _send_mulaw_chunk_to_twilio(twilio_ws, call_id, chunk)
            if not sent_audio:
                sent_audio = True
                sess["greeting_played"] = True
                sess["grace_period_active"] = False
        if sent_audio:
            sess["greeting_played"] = True
            sess["grace_period_active"] = False
    except RuntimeError as e:
        if "websocket.send" in str(e):
            sess["twilio_stream_closed"] = True
            sess["elevenlabs_tts_cancel"] = True
            logger.debug("[%s] ElevenLabs TTS stopped (Twilio stream closed)", call_id)
        else:
            logger.error("[%s] ElevenLabs TTS failed: %s", call_id, e, exc_info=True)
    except Exception as e:
        logger.error("[%s] ElevenLabs TTS failed: %s", call_id, e, exc_info=True)


async def _listen_twilio(twilio_ws, openai_ws, call_id: str, twilio_out_ws=None):
    """Listen for audio from Twilio and forward to OpenAI."""
    try:
        async for message in twilio_ws:
            data = json.loads(message)
            event_type = data.get("event")

            if event_type == "connected":
                logger.info(f"Twilio stream connected for call {call_id}")

            elif event_type == "start":
                stream_sid = data["start"]["streamSid"]
                if call_id in active_sessions:
                    active_sessions[call_id]["stream_sid"] = stream_sid
                    await _flush_pending_twilio_audio(twilio_out_ws, call_id, stream_sid)
                # Set started_at when media stream connects (lead answered)
                try:
                    _db = SessionLocal()
                    _call = _db.query(Call).filter(Call.id == call_id).first()
                    if _call and not _call.started_at:
                        _call.started_at = datetime.utcnow()
                        _call.status = "in_progress"
                        _db.commit()
                    _db.close()
                except Exception as e:
                    logger.warning(f"Could not update call started_at: {e}")
                logger.info(f"Twilio stream started: {stream_sid}")

            elif event_type == "media":
                # Forward audio from Twilio to OpenAI
                # Skip during grace period: line noise can trigger speech_started and cancel the greeting
                if call_id in active_sessions and active_sessions[call_id].get("grace_period_active"):
                    start = active_sessions[call_id].get("start_time")
                    max_grace = 4.0
                    if start and (datetime.utcnow() - start).total_seconds() > max_grace:
                        active_sessions[call_id]["grace_period_active"] = False
                    else:
                        continue
                audio_payload = data["media"]["payload"]  # base64-encoded mulaw audio
                if openai_ws:
                    try:
                        await openai_ws.send(json.dumps({
                            "type": "input_audio_buffer.append",
                            "audio": audio_payload,
                        }))
                    except Exception:
                        break

            elif event_type == "stop":
                logger.info(f"Twilio stream stopped for call {call_id}")
                break

    except websockets.exceptions.ConnectionClosed:
        pass
    except Exception as e:
        logger.error(f"Twilio listener error for call {call_id}: {e}")


async def _listen_openai(openai_ws, twilio_ws, call_id: str, tenant_id: str, db: Session):
    """Listen for responses from OpenAI and forward audio to Twilio."""
    try:
        async for message in openai_ws:
            try:
                raw = message if isinstance(message, str) else message.decode() if isinstance(message, bytes) else str(message)
                response = json.loads(raw)
            except (json.JSONDecodeError, TypeError):
                continue
            if not isinstance(response, dict):
                continue
            response_type = response.get("type", "")

            # Debug: log non-audio event types to trace transcript flow
            if response_type and "audio.delta" not in response_type and "audio_buffer" not in response_type:
                logger.debug(f"[{call_id}] OpenAI event: {response_type}")

            if response_type == "input_audio_buffer.speech_started":
                # User started speaking-clear Twilio's audio buffer so agent stops immediately.
                # BUT: Skip during greeting grace period. Line noise can trigger speech_started
                # before the agent speaks, which would clear/cancel the greeting. Let greeting play first.
                if call_id in active_sessions:
                    sess_sp = active_sessions[call_id]
                    if not sess_sp.get("greeting_played") and not sess_sp.get("outbound_wait_for_callee"):
                        logger.debug(f"[{call_id}] Ignoring speech_started during greeting grace period")
                    elif not sess_sp.get("greeting_played") and sess_sp.get("outbound_wait_for_callee"):
                        logger.debug(f"[{call_id}] Callee speech detected (outbound wait-for-hello mode)")
                    else:
                        _cancel_elevenlabs_tts_playback(call_id)
                        stream_sid = active_sessions[call_id].get("stream_sid")
                        if stream_sid:
                            try:
                                await twilio_ws.send_text(json.dumps({
                                    "event": "clear",
                                    "streamSid": stream_sid,
                                }))
                                logger.debug(f"[{call_id}] Cleared Twilio buffer (user interrupted)")
                            except Exception:
                                pass

            elif response_type in ("response.audio.interrupted", "response.canceled", "response.output_item.canceled"):
                # OpenAI confirmed response was interrupted-clear any buffered audio
                if call_id in active_sessions:
                    _cancel_elevenlabs_tts_playback(call_id)
                    stream_sid = active_sessions[call_id].get("stream_sid")
                    if stream_sid:
                        try:
                            await twilio_ws.send_text(json.dumps({
                                "event": "clear",
                                "streamSid": stream_sid,
                            }))
                            logger.debug(f"[{call_id}] Cleared Twilio buffer (response interrupted)")
                        except Exception:
                            pass

            elif response_type == "response.created":
                if call_id in active_sessions and active_sessions[call_id].get("use_elevenlabs_tts"):
                    active_sessions[call_id]["assistant_output_text"] = ""
                    active_sessions[call_id]["el_tts_queued_text"] = ""

            elif response_type in ("response.audio.delta", "response.output_audio.delta"):
                # Forward AI audio back to Twilio (delta is base64 string)
                delta_val = response.get("delta", "")
                if isinstance(delta_val, str):
                    audio_delta = delta_val
                elif isinstance(delta_val, dict):
                    audio_delta = delta_val.get("content", "")
                else:
                    audio_delta = ""
                if not audio_delta:
                    oa = response.get("output_audio")
                    if isinstance(oa, dict):
                        d = oa.get("delta", "")
                        audio_delta = d if isinstance(d, str) else ""
                if not audio_delta and isinstance(response.get("audio"), str):
                    audio_delta = response["audio"]
                if audio_delta and call_id in active_sessions:
                    if active_sessions[call_id].get("use_elevenlabs_tts"):
                        pass
                    else:
                        try:
                            await _send_mulaw_chunk_to_twilio(twilio_ws, call_id, audio_delta)
                        except Exception:
                            break

            elif response_type == "response.output_text.delta":
                delta = response.get("delta", "")
                if isinstance(delta, str) and delta and call_id in active_sessions:
                    active_sessions[call_id]["assistant_output_text"] = (
                        (active_sessions[call_id].get("assistant_output_text") or "") + delta
                    )
                    if active_sessions[call_id].get("use_elevenlabs_tts"):
                        buf = active_sessions[call_id]["assistant_output_text"]
                        ready, rest = _drain_speakable_sentences(buf)
                        active_sessions[call_id]["assistant_output_text"] = rest
                        for segment in ready:
                            _enqueue_elevenlabs_tts(twilio_ws, call_id, segment)

            elif response_type == "response.output_text.done":
                full = response.get("text") or active_sessions.get(call_id, {}).get("assistant_output_text") or ""
                if isinstance(full, str) and full.strip() and call_id in active_sessions:
                    if active_sessions[call_id].get("use_elevenlabs_tts"):
                        remainder = (active_sessions[call_id].get("assistant_output_text") or "").strip()
                        active_sessions[call_id]["assistant_output_text"] = ""
                        if not remainder:
                            full_text = (response.get("text") or full).strip()
                            queued = (active_sessions[call_id].get("el_tts_queued_text") or "").strip()
                            if full_text and queued and full_text.startswith(queued):
                                remainder = full_text[len(queued) :].strip()
                            elif full_text and not queued:
                                remainder = full_text
                        if remainder:
                            _enqueue_elevenlabs_tts(twilio_ws, call_id, remainder)
                    else:
                        active_sessions[call_id]["assistant_output_text"] = ""
                    line = full.strip()
                    active_sessions[call_id]["transcript"].append(f"Agent: {line}")

            elif response_type == "conversation.item.input_audio_transcription.delta":
                delta = response.get("delta", "")
                if isinstance(delta, str) and delta.strip() and call_id in active_sessions:
                    active_sessions[call_id]["pending_lead_transcript"] = (
                        (active_sessions[call_id].get("pending_lead_transcript") or "") + delta
                    )

            elif response_type == "conversation.item.input_audio_transcription.completed":
                # Lead's speech transcribed
                t = response.get("transcript", "")
                transcript = t if isinstance(t, str) else (t.get("text") or t.get("content") or "") if isinstance(t, dict) else ""
                if not transcript and call_id in active_sessions:
                    transcript = (active_sessions[call_id].get("pending_lead_transcript") or "").strip()
                if transcript and call_id in active_sessions:
                    line = f"Lead: {transcript}"
                    active_sessions[call_id]["transcript"].append(line)
                    active_sessions[call_id]["pending_lead_transcript"] = ""
                    if _transcript_line_requests_end(line):
                        active_sessions[call_id]["caller_end_requested"] = True
                    logger.debug(f"[{call_id}] Lead transcript captured: {transcript[:80]}...")

            elif response_type == "conversation.item.input_audio_transcription.failed":
                logger.warning(f"[{call_id}] Input transcription failed: {response.get('error', {})}")

            elif response_type in (
                "response.audio_transcript.done",
                "response.output_audio_transcript.done",
            ):
                # AI's response transcribed - end grace period and allow interrupt handling
                if call_id in active_sessions:
                    active_sessions[call_id]["greeting_played"] = True
                    active_sessions[call_id]["grace_period_active"] = False
                t = response.get("transcript", "")
                transcript = t if isinstance(t, str) else (t.get("text") or t.get("content") or "") if isinstance(t, dict) else ""
                if transcript and call_id in active_sessions:
                    active_sessions[call_id]["transcript"].append(f"Agent: {transcript}")
                    logger.debug(f"[{call_id}] Agent transcript captured: {transcript[:80]}...")

            elif response_type == "error":
                logger.error(f"OpenAI error for call {call_id}: {response.get('error')}")

            elif response_type == "response.done":
                # ElevenLabs: keep greeting grace until first TTS chunk (set in _synthesize_agent_text_to_twilio)
                if call_id in active_sessions:
                    if not active_sessions[call_id].get("use_elevenlabs_tts"):
                        active_sessions[call_id]["greeting_played"] = True
                        active_sessions[call_id]["grace_period_active"] = False

                resp = response.get("response", {})
                output_items = resp.get("output", [])
                output_types = [f"{it.get('type','?')}({it.get('role','')})" for it in output_items]
                logger.info(f"[{call_id}] response.done: status={resp.get('status')}, outputs={output_types}")

                try:
                    usage_payload = resp.get("usage") or {}
                    total_tokens = int(usage_payload.get("total_tokens") or 0)
                    if total_tokens > 0 and tenant_id:
                        from app.services.usage_service import UsageService
                        from app.services.agent_feature_keys import feature_key_for_preset
                        from uuid import UUID as _UUID
                        _preset = active_sessions.get(call_id, {}).get("preset_id")
                        _agent_fk = feature_key_for_preset(_preset)
                        UsageService(db).increment_tokens(
                            _UUID(tenant_id), total_tokens, feature_key=_agent_fk
                        )
                except Exception as _te:
                    logger.warning("[%s] realtime_bridge: failed to increment token usage: %s", call_id, _te)

                # Extract transcripts from response output items
                for item in output_items:
                    if item.get("type") == "message" and call_id in active_sessions:
                        for part in item.get("content", []):
                            t = part.get("transcript") or part.get("text") or ""
                            if t and not any(t in line for line in active_sessions[call_id]["transcript"][-3:]):
                                active_sessions[call_id]["transcript"].append(f"Agent: {t}")

            elif response_type == "response.function_call_arguments.done":
                # AI wants to call a tool
                await _handle_tool_call(response, openai_ws, call_id, tenant_id, db)

    except websockets.exceptions.ConnectionClosed:
        pass
    except Exception as e:
        from starlette.websockets import WebSocketDisconnect
        if isinstance(e, WebSocketDisconnect):
            logger.info(f"[{call_id}] Twilio WebSocket disconnected (call ended)")
        else:
            logger.error(f"OpenAI listener error for call {call_id}: {e}", exc_info=True)


def _products_context_for_query(
    db: Session,
    tenant_id: str,
    query: str,
    limit: int = 10,
    product_project_id: str | None = None,
) -> str:
    """Format matching active products from the catalog for AI tool responses."""
    from uuid import UUID

    from sqlalchemy import or_

    from app.models.product import Product

    try:
        tid = UUID(str(tenant_id))
    except ValueError:
        return ""

    q = db.query(Product).filter(Product.tenant_id == tid, Product.is_active == True)
    if product_project_id:
        try:
            q = q.filter(Product.product_project_id == UUID(str(product_project_id)))
        except ValueError:
            pass
    if query and query.strip():
        term = f"%{query.strip()}%"
        q = q.filter(
            or_(
                Product.name.ilike(term),
                Product.description.ilike(term),
                Product.category.ilike(term),
            )
        )
    products = q.order_by(Product.sort_order, Product.name).limit(limit).all()
    if not products:
        return ""

    lines = []
    for p in products:
        price_str = f"{p.currency} {float(p.price):.2f}" if p.price is not None else "Price on request"
        desc = (p.description or "")[:200]
        line = f"- {p.name} (product_id: {p.id}): {price_str}"
        if desc:
            line += f". {desc}"
        if p.category:
            line += f" [{p.category}]"
        lines.append(line)
    return "Product catalog:\n" + "\n".join(lines)


async def _handle_tool_call(response: dict, openai_ws, call_id: str, tenant_id: str, db: Session):
    """Handle function/tool calls from OpenAI during the conversation."""
    func_name = response.get("name", "")
    call_item_id = response.get("call_id", "")
    arguments_raw = response.get("arguments", "{}")

    if isinstance(arguments_raw, dict):
        arguments = arguments_raw
    else:
        try:
            arguments = json.loads(arguments_raw) if isinstance(arguments_raw, str) else {}
        except json.JSONDecodeError:
            arguments = {}

    result = ""

    if func_name == "get_company_info":
        query = arguments.get("query", "")
        try:
            from app.services.knowledge_base import KnowledgeBaseService
            kb = KnowledgeBaseService()
            doc_id = None
            catalog_doc_id = None
            product_project_id = None
            if call_id in active_sessions:
                sess = active_sessions[call_id]
                doc_id = sess.get("knowledge_document_id")
                catalog_doc_id = sess.get("catalog_knowledge_document_id")
                product_project_id = sess.get("product_project_id")
            results = kb.query(
                tenant_id,
                query,
                top_k=3,
                knowledge_base_type="calling",
                document_id=doc_id,
            )
            catalog_chunks: list[str] = []
            if catalog_doc_id:
                catalog_chunks = [
                    r.content
                    for r in kb.query(
                        tenant_id,
                        query,
                        top_k=3,
                        knowledge_base_type="ecommerce",
                        product_project_id=product_project_id,
                        document_id=catalog_doc_id,
                    )
                ]
            parts = [r.content for r in results] + catalog_chunks
            result = "\n\n".join(parts)
            product_ctx = _products_context_for_query(
                db, tenant_id, query, product_project_id=product_project_id
            )
            if product_ctx:
                result = f"{result}\n\n{product_ctx}".strip() if result else product_ctx
            if not result:
                tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
                fallback = (tenant.company_description or "").strip()
                result = fallback or "Use the company information from your instructions. Describe the services generally based on the company name and context."
        except Exception as e:
            logger.error(f"Knowledge base query error: {e}")
            product_ctx = _products_context_for_query(db, tenant_id, query)
            tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
            fallback = (tenant.company_description or "").strip() if tenant else ""
            result = product_ctx or fallback or "Use the company information from your instructions. Answer confidently based on what you know about the company."

    elif func_name == "check_lead_email":
        try:
            call = db.query(Call).filter(Call.id == call_id).first()
            lead = db.query(Lead).filter(Lead.id == call.lead_id).first() if call else None
            if lead and lead.email:
                result = (
                    f"We have the lead's email on file: {lead.email}. "
                    "Read it back slowly and ask if it is correct. "
                    "If they confirm (or give a correction), call update_lead_email with verification_pass=1."
                )
            else:
                result = (
                    "No email on file. Ask for their email, read it back once, and after they confirm "
                    "call update_lead_email with verification_pass=1 before schedule_meeting."
                )
        except Exception as e:
            logger.error(f"check_lead_email error: {e}")
            result = "Could not check email. Ask the lead for their email."

    elif func_name == "update_lead_email":
        from app.utils.email_voice import normalize_email_address, reconcile_email_with_transcript

        email = normalize_email_address(arguments.get("email") or "")
        vpass = arguments.get("verification_pass")
        try:
            vpass = int(vpass) if vpass is not None else 0
        except (TypeError, ValueError):
            vpass = 0
        try:
            if not email or "@" not in email:
                result = "Invalid email. Ask the lead to repeat their email address."
            elif vpass not in (1, 2):
                result = (
                    "Include verification_pass: 1 after they confirm the email read-back on the call."
                )
            else:
                call = db.query(Call).filter(Call.id == call_id).first()
                tenant_row = db.query(Tenant).filter(Tenant.id == tenant_id).first()
                lead = db.query(Lead).filter(Lead.id == call.lead_id).first() if call else None
                if not lead and call and tenant_row and _is_inbound_call_type(call.call_type or ""):
                    from app.services.inbound_lead_service import ensure_inbound_call_lead

                    lead = ensure_inbound_call_lead(db, call, tenant_row)
                if lead:
                    if call_id not in active_sessions:
                        active_sessions[call_id] = {}
                    sess = active_sessions[call_id]
                    email, reconcile_note = reconcile_email_with_transcript(
                        email,
                        sess.get("transcript") or [],
                        prefer_transcript_when_spelled=True,
                    )
                    if reconcile_note:
                        logger.info(
                            "[%s] update_lead_email corrected to %s from transcript",
                            call_id,
                            email,
                        )
                    lead.email = email
                    db.commit()
                    if sess is not None:
                        sess["in_scheduling_flow"] = True
                        sess["email_schedule_ready"] = True
                        sess["confirmed_meeting_email"] = email
                        if call:
                            meta = dict(call.call_data or {})
                            meta["meeting_invite_email"] = email
                            call.call_data = meta
                            db.commit()
                        result = reconcile_note or (
                            f"Email confirmed and saved as {email}. "
                            "You may now call schedule_meeting with this exact email. "
                            "Do not call end_call yet unless they say goodbye."
                        )
                    else:
                        result = reconcile_note or f"Lead's email updated to {email}."
                else:
                    result = "Could not find lead. Ask for their email again and try update_lead_email."
        except Exception as e:
            logger.error(f"update_lead_email error: {e}")
            result = "Could not update email. Ask the lead to repeat it and try again."

    elif func_name == "check_availability":
        date_str = arguments.get("date", "")
        if call_id in active_sessions:
            active_sessions[call_id]["in_scheduling_flow"] = True
        try:
            from app.services.google_calendar import GoogleCalendarService
            cal = GoogleCalendarService()
            availability = cal.check_availability(tenant_id, date_str, db)
            slots = availability.get("available_slots", [])
            if slots:
                slot_list = ", ".join(slots[:6])
                result = f"Available slots on {date_str}: {slot_list}. Suggest 2-3 of these times to the lead and let them pick."
            else:
                result = f"No available slots on {date_str}. Suggest the lead try a different day."
        except Exception as e:
            logger.error(f"check_availability error: {e}")
            result = f"Could not check calendar. Go ahead and propose times - we'll confirm availability later."

    elif func_name == "confirm_appointment":
        try:
            call = db.query(Call).filter(Call.id == call_id).first()
            tenant_row = db.query(Tenant).filter(Tenant.id == tenant_id).first()
            if call and tenant_row and not call.lead_id:
                from app.services.inbound_lead_service import ensure_inbound_call_lead

                ensure_inbound_call_lead(db, call, tenant_row)
            lead = db.query(Lead).filter(Lead.id == call.lead_id).first() if call else None
            meeting_dt = None
            if lead and lead.meeting_time:
                meeting_dt = lead.meeting_time
            elif call and call.meeting_time:
                meeting_dt = call.meeting_time
            if meeting_dt:
                if lead:
                    lead.status = "meeting_scheduled"
                    db.commit()
                when = meeting_dt.strftime("%A, %B %d at %I:%M %p")
                result = (
                    f"Appointment confirmed for {when}. Read that time back to the caller and ask if that still works for them."
                )
            else:
                result = (
                    "No appointment on file. Ask if they want to schedule one, then use check_availability and schedule_meeting."
                )
        except Exception as e:
            logger.error("confirm_appointment error: %s", e)
            result = "Could not confirm appointment. Offer to schedule a new time."

    elif func_name == "transfer_to_live_agent":
        reason = (arguments.get("reason") or "caller requested live agent").strip()
        try:
            from app.services.voice_transfer import live_transfer_target

            call = db.query(Call).filter(Call.id == call_id).first()
            tenant_row = db.query(Tenant).filter(Tenant.id == tenant_id).first()
            sess = active_sessions.get(call_id) or {}
            if sess.get("transfer_completed") or sess.get("transfer_in_progress"):
                result = "Transfer is already in progress."
            elif not call:
                result = "Could not transfer - call not found."
            elif not tenant_row:
                result = "Could not transfer - configuration missing."
            else:
                ok, to_num = live_transfer_target(tenant_row)
                if not ok or not call.vapi_call_id:
                    result = (
                        "Live transfer is not available. Apologize, offer to take a message, "
                        "or help schedule a callback with schedule_meeting."
                    )
                else:
                    sess["transfer_in_progress"] = True
                    call.transfer_status = "requested"
                    db.commit()
                    label = (getattr(tenant_row, "inbound_live_transfer_label", None) or "a team member").strip()
                    asyncio.create_task(_deferred_live_transfer(call_id, str(tenant_id), to_num, reason))
                    result = (
                        f"Say: 'I'll connect you with {label} now - please hold.' Keep it brief; transfer starts automatically."
                    )
        except Exception as e:
            logger.error("transfer_to_live_agent error: %s", e)
            result = "Transfer failed. Offer another way to help them."

    elif func_name == "schedule_meeting":
        from app.utils.email_voice import normalize_email_address

        date_str = arguments.get("date", "")
        time_str = arguments.get("time", "")
        lead_name = arguments.get("lead_name", "")
        email = normalize_email_address(arguments.get("email", ""))
        sess = active_sessions.get(call_id) or {}
        try:
            call_row = db.query(Call).filter(Call.id == call_id).first()
            tenant_row = db.query(Tenant).filter(Tenant.id == tenant_id).first()
            if call_row and tenant_row and not call_row.lead_id:
                from app.services.inbound_lead_service import ensure_inbound_call_lead

                ensure_inbound_call_lead(db, call_row, tenant_row, name=lead_name)
        except Exception:
            pass
        if not sess.get("email_schedule_ready"):
            result = (
                "BLOCKED: Confirm the email once on the call (read-back and yes), "
                "then call update_lead_email with verification_pass=1 before schedule_meeting."
            )
        else:
            try:
                call = db.query(Call).filter(Call.id == call_id).first()
                if call:
                    meeting_dt = datetime.fromisoformat(f"{date_str}T{time_str}")
                    call.meeting_time = meeting_dt
                    call.meeting_notes = f"Meeting with {lead_name}"
                    db.commit()
                    lead = db.query(Lead).filter(Lead.id == call.lead_id).first() if call else None
                    if lead:
                        confirmed = (sess.get("confirmed_meeting_email") or "").strip().lower()
                        tool_email = email.strip().lower()
                        if confirmed:
                            if tool_email and tool_email != confirmed:
                                logger.warning(
                                    "[%s] schedule_meeting email %s ignored; using confirmed %s",
                                    call_id,
                                    email,
                                    confirmed,
                                )
                            invite_email = confirmed
                        else:
                            invite_email = (tool_email or (lead.email or "").strip().lower())
                        if invite_email:
                            lead.email = invite_email
                            meta = dict(call.call_data or {})
                            meta["meeting_invite_email"] = invite_email
                            call.call_data = meta
                        if lead_name and lead_name.strip():
                            lead.name = lead_name.strip()
                        lead.meeting_time = meeting_dt
                        lead.status = "meeting_scheduled"
                        db.commit()
                    if call_id in active_sessions:
                        active_sessions[call_id]["in_scheduling_flow"] = False
                        active_sessions[call_id]["meeting_booked"] = True
                    asyncio.create_task(_deliver_meeting_invites(str(call_id), str(tenant_id)))
                result = (
                    f"Meeting scheduled for {date_str} at {time_str} with {lead_name}. "
                    f"Calendar invite will be sent to {email}. "
                    "Thank them and stay on the line unless they say goodbye."
                )
            except Exception as e:
                logger.error("schedule_meeting error: %s", e)
                result = f"I'll note that meeting request for {date_str} at {time_str}."

    elif func_name == "reschedule_meeting":
        new_date = arguments.get("new_date", "")
        new_time = arguments.get("new_time", "")
        reason = arguments.get("reason", "lead requested reschedule")
        try:
            call = db.query(Call).filter(Call.id == call_id).first()
            lead = db.query(Lead).filter(Lead.id == call.lead_id).first() if call else None
            new_meeting_dt = datetime.fromisoformat(f"{new_date}T{new_time}")

            if call:
                old_time = call.meeting_time
                call.meeting_time = new_meeting_dt
                call.meeting_notes = f"Rescheduled from {old_time} - {reason}"
                db.commit()

            if lead:
                lead.meeting_time = new_meeting_dt
                lead.status = "meeting_scheduled"
                db.commit()

            result = f"Meeting rescheduled to {new_date} at {new_time}. Updated calendar invite will be sent. Tell the lead it's confirmed."
        except Exception as e:
            logger.error(f"reschedule_meeting error: {e}")
            result = f"I'll note the reschedule to {new_date} at {new_time}."

    elif func_name == "log_lead_response":
        interest = arguments.get("interest_level", "")
        notes = arguments.get("notes", "")
        try:
            call = db.query(Call).filter(Call.id == call_id).first()
            if call:
                call.interest_level = interest
                call.client_response = notes
                db.commit()
            result = "Response logged."
        except Exception:
            result = "Noted."

    elif func_name == "save_order":
        customer_name = arguments.get("customer_name", "")
        product_id = arguments.get("product_id", "")
        product_name = arguments.get("product_name", "")
        quantity = arguments.get("quantity", 1)
        price = arguments.get("price", 0)
        address = arguments.get("address", "")
        phone_number = arguments.get("phone_number", "")
        status = arguments.get("status", "pending")
        try:
            call = db.query(Call).filter(Call.id == call_id).first()
            if not call:
                result = "Could not save order - call not found."
            else:
                from app.services.google_sheets import GoogleSheetsService
                sheets_svc = GoogleSheetsService()
                order_date = datetime.utcnow().strftime("%Y-%m-%d %H:%M")
                await sheets_svc.append_order(
                    tenant_id=tenant_id,
                    call_id=call_id,
                    customer_name=customer_name,
                    product_id=product_id or "",
                    product_name=product_name,
                    quantity=int(quantity) if quantity else 1,
                    price=float(price) if price else 0,
                    address=address,
                    phone_number=phone_number,
                    order_date=order_date,
                    status=status,
                    db=db,
                )
                result = f"Order saved: {product_name} x{quantity} for {customer_name}. Status: {status}. It will appear in your Orders sheet."
        except Exception as e:
            logger.error(f"save_order error: {e}", exc_info=True)
            result = f"Could not save order - {str(e)}. Try again or ask the customer to call back."

    elif func_name == "end_call":
        reason = arguments.get("reason", "lead said goodbye")
        try:
            call = db.query(Call).filter(Call.id == call_id).first()
            tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
            sess = active_sessions.get(call_id) or {}
            if not call or not call.vapi_call_id or not tenant:
                result = "Could not end call (missing call SID or tenant)."
            elif sess.get("in_scheduling_flow") and not _caller_end_requested(sess):
                result = (
                    "Do not end the call yet  -  you are still scheduling or confirming email. "
                    "Finish the booking flow unless the lead clearly says goodbye or not interested."
                )
            elif not _may_authorize_end_call(sess, reason):
                logger.warning("end_call rejected: caller has not said goodbye on the line (%r)", reason)
                result = (
                    "Cannot end yet  -  wait until they clearly decline, say goodbye, good to go, or we're done. "
                    "Do NOT ask them to confirm goodbye again. When you hear it, one brief thank-you and call end_call."
                )
            elif not _lead_explicitly_ending(reason):
                logger.warning("end_call rejected: reason not explicit goodbye (%r)", reason)
                result = (
                    "Do not end the call yet. Only call end_call after the lead clearly says goodbye, "
                    "not interested, or asks to hang up. Reason must mention that (e.g. 'lead said goodbye')."
                )
            elif (call.direction or "outbound") == "outbound":
                ref = call.started_at or call.created_at
                if ref:
                    elapsed = (datetime.utcnow() - ref).total_seconds()
                    min_sec = (
                        _MIN_OUTBOUND_SEC_AFTER_CLEAR_END
                        if _waive_outbound_min_duration(sess, reason)
                        else _MIN_OUTBOUND_SEC_BEFORE_END_CALL
                    )
                    if elapsed < min_sec:
                        logger.warning(
                            "end_call tool ignored: outbound %s only %.1fs in (min %.0fs, reason=%r)",
                            call_id,
                            elapsed,
                            min_sec,
                            reason,
                        )
                        result = (
                            f"Wait {max(1, int(min_sec - elapsed))} more seconds, then call end_call again. "
                            "Say nothing else unless the lead speaks."
                        )
                    else:
                        sess["hangup_authorized"] = True
                        asyncio.create_task(
                            _deferred_twilio_hangup(call.vapi_call_id, tenant)
                        )
                        result = (
                            "Call will end in a few seconds so your goodbye can finish playing. "
                            "Do not speak further unless the lead says something else."
                        )
                else:
                    sess["hangup_authorized"] = True
                    asyncio.create_task(_deferred_twilio_hangup(call.vapi_call_id, tenant))
                    result = "Call ending shortly after your goodbye."
            else:
                sess["hangup_authorized"] = True
                asyncio.create_task(_deferred_twilio_hangup(call.vapi_call_id, tenant))
                result = "Call ending shortly after your goodbye."
        except Exception as e:
            logger.error(f"end_call error: {e}", exc_info=True)
            result = "Could not end call."

    # Send tool result back to OpenAI
    await openai_ws.send(json.dumps({
        "type": "conversation.item.create",
        "item": {
            "type": "function_call_output",
            "call_id": call_item_id,
            "output": result,
        },
    }))
    await openai_ws.send(json.dumps({"type": "response.create"}))


async def _deliver_meeting_invites(call_id: str, tenant_id: str) -> None:
    """Send Google Calendar + Gmail confirmation once per call (also retried on finalize if this failed)."""
    db = SessionLocal()
    try:
        call = db.query(Call).filter(Call.id == call_id).first()
        if not call or not call.meeting_time:
            return
        meta = dict(call.call_data or {})
        if meta.get("meeting_invites_sent"):
            return
        lead = db.query(Lead).filter(Lead.id == call.lead_id).first() if call.lead_id else None
        invite_email = (meta.get("meeting_invite_email") or "").strip()
        if invite_email and lead and lead.email != invite_email:
            lead.email = invite_email
            db.commit()
            db.refresh(lead)
        elif invite_email and lead is None:
            logger.warning("Call %s has meeting_invite_email but no lead row", call_id)
        recipient = (lead.email if lead else None) or invite_email
        if not recipient:
            logger.warning("No email for meeting invites on call %s; skipping calendar/Gmail", call_id)
            return
        from app.services.google_calendar import GoogleCalendarService
        from app.services.tenant_email_service import send_meeting_confirmation_email

        logger.info("Sending meeting invites for call %s to %s", call_id, recipient)
        try:
            await GoogleCalendarService().create_meeting_event(call, db)
        except Exception as e:
            logger.error(
                "Meeting calendar invite failed for call %s (tenant %s): %s",
                call_id,
                tenant_id,
                e,
                exc_info=True,
            )
            return
        try:
            await send_meeting_confirmation_email(call, db)
        except Exception as e:
            logger.error(
                "Meeting confirmation email failed for call %s (tenant %s): %s",
                call_id,
                tenant_id,
                e,
                exc_info=True,
            )
            return
        meta["meeting_invites_sent"] = True
        meta["meeting_invite_sent_to"] = recipient
        call.call_data = meta
        db.commit()
        logger.info("Meeting invites sent for call %s to %s", call_id, recipient)
        sess = active_sessions.get(call_id)
        if sess is not None:
            sess["meeting_invites_sent"] = True
    finally:
        db.close()


async def _finalize_call(call_id: str, tenant_id: str):
    """After the call ends, save transcript and process results."""
    if not call_id:
        return
    db = SessionLocal()
    try:
        call = db.query(Call).filter(Call.id == call_id).first()
        if not call:
            return

        session = active_sessions.get(call_id, {})
        transcript_lines = session.get("transcript", [])
        start_time = session.get("start_time")

        logger.info(f"Finalizing call {call_id}: {len(transcript_lines)} transcript lines, session exists: {call_id in active_sessions}")

        # Save transcript
        call.transcript = "\n".join(transcript_lines)

        # Calculate duration
        if start_time:
            duration = (datetime.utcnow() - start_time).total_seconds()
            call.duration = int(duration)

        call.ended_at = datetime.utcnow()
        ai_connect_failed = bool(session.get("ai_connect_failed"))
        ai_quota = bool(session.get("ai_quota_exhausted"))
        if not ai_quota and session.get("ai_connect_error"):
            ai_quota = is_openai_quota_error(session.get("ai_connect_error") or "")
        if ai_connect_failed:
            call.status = "failed"
            call.ended_reason = "ai_quota" if ai_quota else "ai_connect_failed"
            err = (session.get("ai_connect_error") or "").strip()
            meta = dict(call.call_data or {})
            meta["ai_connect_failed"] = True
            if err:
                meta["ai_connect_error"] = err[:500]
            call.call_data = meta
            if not (call.summary or "").strip():
                call.summary = (
                    "AI voice failed: OpenAI quota exhausted. Add billing credits and restart the campaign."
                    if ai_quota
                    else "AI voice failed to start. The lead was connected but heard silence."
                )
        elif call.status in ("initiated", "ringing", "in_progress"):
            call.status = "completed" if call.started_at else "no_answer"

        db.commit()

        # Build transcript text - use in-memory lines, or fallback to DB transcript
        transcript_text = "\n".join(transcript_lines) if transcript_lines else (call.transcript or "")

        # If still no transcript, build a minimal one from call metadata
        if not transcript_text.strip() and call.client_response:
            transcript_text = f"Call summary from tool data:\nClient response: {call.client_response}"
            if call.interest_level:
                transcript_text += f"\nInterest level: {call.interest_level}"
            if call.meeting_time:
                transcript_text += f"\nMeeting scheduled: {call.meeting_time}"
            call.transcript = transcript_text
            db.commit()

        # Generate summary + structured AI notes using OpenAI
        if transcript_text.strip() and not ai_connect_failed:
            try:
                from app.utils.openai_client import openai_client
                client = openai_client()

                logger.info(f"Generating summary + AI notes for call {call_id} ({len(transcript_text)} chars)")

                # Generate brief summary
                summary_response = client.chat.completions.create(
                    model="gpt-4o-mini",
                    messages=[
                        {
                            "role": "system",
                            "content": "Summarize this sales call transcript in 2-3 sentences. Include: lead's interest level, key points discussed, and whether a meeting was scheduled.",
                        },
                        {"role": "user", "content": transcript_text},
                    ],
                    max_tokens=200,
                )
                call.summary = summary_response.choices[0].message.content

                # Generate structured AI notes (unique features)
                notes_response = client.chat.completions.create(
                    model="gpt-4o-mini",
                    messages=[
                        {
                            "role": "system",
                            "content": """Analyze this sales call transcript and return a JSON object with these fields:
{
  "key_discussion_points": ["point 1", "point 2", ...],
  "lead_pain_points": ["pain point 1", ...],
  "objections_raised": ["objection 1", ...],
  "buying_signals": ["signal 1", ...],
  "competitor_mentions": ["competitor or alternative mentioned", ...],
  "action_items": ["follow up on X", "send Y", ...],
  "sentiment": "positive" | "neutral" | "negative" | "mixed",
  "sentiment_shifts": ["Started hesitant but warmed up after pricing discussion", ...],
  "budget_indicators": "any budget/pricing info mentioned or null",
  "decision_timeline": "any timeline info or null",
  "decision_makers": ["names/roles of decision makers mentioned", ...],
  "recommended_next_steps": ["step 1", "step 2", ...],
  "meeting_prep_notes": "What the sales rep should know/prepare for the follow-up meeting"
}
Return ONLY valid JSON. For empty arrays use []. For null strings use null. Be specific and actionable.""",
                        },
                        {"role": "user", "content": transcript_text},
                    ],
                    max_tokens=800,
                    response_format={"type": "json_object"},
                )
                import json as _json
                ai_notes = _json.loads(notes_response.choices[0].message.content)
                call.ai_notes = ai_notes
                logger.info(f"AI notes generated for call {call_id}: sentiment={ai_notes.get('sentiment')}")

                db.commit()

                try:
                    _tok_sum = 0
                    if summary_response.usage:
                        _tok_sum += int(summary_response.usage.total_tokens or 0)
                    if notes_response.usage:
                        _tok_sum += int(notes_response.usage.total_tokens or 0)
                    if _tok_sum > 0 and tenant_id:
                        from app.services.usage_service import UsageService
                        from app.services.agent_feature_keys import feature_key_for_preset
                        from uuid import UUID as _UUID
                        _preset = session.get("preset_id")
                        _agent_fk = feature_key_for_preset(_preset)
                        UsageService(db).increment_tokens(
                            _UUID(tenant_id), _tok_sum, feature_key=_agent_fk
                        )
                except Exception as _te:
                    logger.warning("[%s] realtime_bridge ai_notes: failed to increment token usage: %s", call_id, _te)
            except Exception as e:
                logger.error(f"Failed to generate AI notes for call {call_id}: {e}", exc_info=True)
                try:
                    db.rollback()
                except Exception:
                    pass

        # Update campaign membership (this campaign only)
        lead = None
        tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
        if call.lead_id:
            lead = db.query(Lead).filter(Lead.id == call.lead_id).first()
            if lead:
                from app.services.campaign_membership_state import apply_membership_outcome

                if ai_connect_failed:
                    skip = (
                        "AI voice failed (OpenAI quota exhausted)"
                        if ai_quota
                        else "AI voice failed to start"
                    )
                    new_st = apply_membership_outcome(
                        db,
                        call,
                        lead,
                        status_override="queued",
                        skip_reason=skip,
                        touch_last_called=False,
                    )
                    if ai_quota and call.campaign_id:
                        from app.models.campaign import Campaign

                        camp = (
                            db.query(Campaign)
                            .filter(Campaign.id == call.campaign_id)
                            .first()
                        )
                        if camp and camp.status == "active":
                            camp.status = "paused"
                            camp.is_active = False
                            logger.warning(
                                "Paused campaign %s after OpenAI quota failure on call %s",
                                camp.id,
                                call.id,
                            )
                else:
                    new_st = apply_membership_outcome(db, call, lead)
                logger.info(
                    "Call %s membership/lead status updated to: %s",
                    call.id,
                    new_st,
                )
                db.commit()

        # WebSocket notification
        try:
            from app.api.ws import notify_call_update
            await notify_call_update(str(call.tenant_id), {
                "call_id": str(call.id),
                "status": call.status,
                "summary": call.summary,
                "interest_level": call.interest_level,
                "meeting_time": call.meeting_time.isoformat() if call.meeting_time else None,
            })
        except Exception:
            pass

        # Update Google Sheet
        try:
            from app.services.google_sheets import GoogleSheetsService
            sheets_svc = GoogleSheetsService()
            await sheets_svc.update_call_outcome(call, db)
        except Exception as e:
            logger.error(f"Failed to update Google Sheet: {e}")

        # Auto-sync lead updates back to source CRM
        if call.lead_id:
            await _sync_lead_to_crm(call, lead, tenant, db)

        # Schedule meeting in Google Calendar + send email to lead (skip if already sent during call)
        if call.meeting_time:
            meta = dict(call.call_data or {})
            if not meta.get("meeting_invites_sent"):
                await _deliver_meeting_invites(str(call.id), str(tenant_id))
                db.refresh(call)

            # Notify company team about the meeting (SMTP or Gmail API fallback)
            await _send_meeting_notification_to_team(call, lead, tenant, db)

            # Append to Call Outcomes sheet (AI notes, summary, transcript)
            try:
                from app.services.google_sheets import GoogleSheetsService
                sheets_svc = GoogleSheetsService()
                await sheets_svc.append_call_outcome(call, db)
            except Exception as e:
                logger.error(f"Failed to append call outcome to sheet: {e}")

        logger.info(f"Call {call_id} finalized: status={call.status}, duration={call.duration}s")

    except Exception as e:
        logger.error(f"Error finalizing call {call_id}: {e}")
    finally:
        db.close()


async def _send_meeting_notification_to_team(call: Call, lead: Lead | None, tenant: Tenant | None, db: Session):
    """Send email notification to company admin(s) when a meeting is booked. Uses Gmail API if SMTP is unavailable."""
    if not tenant or not call.meeting_time:
        return
    try:
        from app.models.user import User
        from app.services.email_service import send_notification_email

        admins = db.query(User).filter(
            User.tenant_id == tenant.id,
            User.role == "admin",
            User.is_active == True,
        ).all()

        if not admins:
            return

        lead_name = lead.name if lead else "Unknown Lead"
        lead_email = lead.email if lead else "N/A"
        lead_company = lead.company if lead else "N/A"
        lead_phone = lead.phone if lead else "N/A"
        meeting_dt = call.meeting_time.strftime("%B %d, %Y at %I:%M %p")
        interest = call.interest_level or "Unknown"
        notes = call.ai_notes or {}
        prep_notes = notes.get("meeting_prep_notes", "No prep notes available.")
        pain_points = notes.get("lead_pain_points", [])
        action_items = notes.get("action_items", [])
        key_points = notes.get("key_discussion_points", [])

        pain_html = "".join(f"<li>{p}</li>" for p in pain_points) if pain_points else "<li>None identified</li>"
        action_html = "".join(f"<li>{a}</li>" for a in action_items) if action_items else "<li>None</li>"
        key_html = "".join(f"<li>{k}</li>" for k in key_points) if key_points else "<li>None</li>"

        subject = f"Meeting Booked: {lead_name} ({lead_company}) - {meeting_dt}"

        html_body = f"""
        <!DOCTYPE html>
        <html>
        <head><meta charset="utf-8"><style>
            body {{ font-family: Arial, sans-serif; color: #333; line-height: 1.6; }}
            .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
            .header {{ background: #2563eb; color: white; padding: 20px; border-radius: 8px 8px 0 0; }}
            .body {{ background: #f9fafb; padding: 20px; border: 1px solid #e5e7eb; }}
            .section {{ margin-bottom: 16px; }}
            .section h3 {{ color: #1f2937; font-size: 14px; margin-bottom: 6px; text-transform: uppercase; letter-spacing: 0.5px; }}
            .badge {{ display: inline-block; padding: 2px 10px; border-radius: 12px; font-size: 12px; font-weight: 600; }}
            .badge-hot {{ background: #fef2f2; color: #dc2626; }}
            .badge-warm {{ background: #fffbeb; color: #d97706; }}
            .detail-row {{ display: flex; padding: 6px 0; border-bottom: 1px solid #f3f4f6; }}
            .detail-label {{ font-weight: 600; min-width: 120px; color: #6b7280; font-size: 13px; }}
            .detail-value {{ color: #111827; font-size: 13px; }}
            ul {{ margin: 4px 0; padding-left: 20px; }}
            li {{ font-size: 13px; margin-bottom: 4px; }}
            .prep-box {{ background: #eff6ff; border-left: 4px solid #2563eb; padding: 12px 16px; border-radius: 0 6px 6px 0; font-size: 13px; }}
            .footer {{ padding: 16px 20px; font-size: 11px; color: #9ca3af; border-top: 1px solid #e5e7eb; }}
        </style></head>
        <body>
        <div class="container">
            <div class="header">
                <h2 style="margin:0;">New Meeting Booked</h2>
                <p style="margin:4px 0 0;opacity:0.9;">AI Caller scheduled a meeting with {lead_name}</p>
            </div>
            <div class="body">
                <div class="section">
                    <h3>Meeting Details</h3>
                    <div class="detail-row"><span class="detail-label">Date & Time</span><span class="detail-value"><strong>{meeting_dt}</strong></span></div>
                    <div class="detail-row"><span class="detail-label">Lead</span><span class="detail-value">{lead_name}</span></div>
                    <div class="detail-row"><span class="detail-label">Company</span><span class="detail-value">{lead_company}</span></div>
                    <div class="detail-row"><span class="detail-label">Email</span><span class="detail-value">{lead_email}</span></div>
                    <div class="detail-row"><span class="detail-label">Phone</span><span class="detail-value">{lead_phone}</span></div>
                    <div class="detail-row"><span class="detail-label">Interest Level</span><span class="detail-value"><span class="badge badge-{'hot' if interest == 'hot' else 'warm'}">{interest.upper()}</span></span></div>
                </div>

                <div class="section">
                    <h3>Key Discussion Points</h3>
                    <ul>{key_html}</ul>
                </div>

                <div class="section">
                    <h3>Pain Points Identified</h3>
                    <ul>{pain_html}</ul>
                </div>

                <div class="section">
                    <h3>Action Items</h3>
                    <ul>{action_html}</ul>
                </div>

                <div class="section">
                    <h3>Meeting Prep Notes</h3>
                    <div class="prep-box">{prep_notes}</div>
                </div>
            </div>
            <div class="footer">
                Sent by {tenant.name} AI Caller &bull; This meeting was booked automatically during an AI call.
            </div>
        </div>
        </body></html>
        """

        text_body = f"""Meeting Booked: {lead_name} ({lead_company})
Date: {meeting_dt}
Email: {lead_email} | Phone: {lead_phone}
Interest: {interest}

Key Points: {', '.join(key_points) if key_points else 'None'}
Pain Points: {', '.join(pain_points) if pain_points else 'None'}
Action Items: {', '.join(action_items) if action_items else 'None'}

Prep Notes: {prep_notes}
"""

        # Try SMTP first, fall back to Gmail API
        smtp_host = getattr(settings, 'SMTP_HOST', None)
        smtp_available = bool(smtp_host)

        for admin in admins:
            sent = False
            if smtp_available:
                try:
                    send_notification_email(admin.email, subject, html_body, text_body)
                    sent = True
                except Exception as e:
                    logger.warning(f"SMTP notification failed for {admin.email}: {e}")

            if not sent:
                try:
                    from app.services.gmail_service import GmailService
                    gmail_svc = GmailService()
                    await gmail_svc.send_custom_email(
                        tenant_id=str(tenant.id),
                        to_email=admin.email,
                        subject=subject,
                        body=text_body,
                        db=db,
                    )
                    logger.info(f"Sent meeting notification to {admin.email} via Gmail API")
                except Exception as e:
                    logger.error(f"Failed to notify admin {admin.email} (both SMTP and Gmail failed): {e}")

    except Exception as e:
        logger.error(f"Failed to send meeting notification to team: {e}")


async def _sync_lead_to_crm(call: Call, lead: Lead | None, tenant: Tenant | None, db: Session):
    """Push updated lead data back to the CRM it was imported from."""
    if not lead or not tenant:
        return
    source = (lead.integration_source or "").lower()
    if not source or source == "manual":
        return

    lead_data = {
        "name": lead.name,
        "phone": lead.phone,
        "email": lead.email or "",
        "company": lead.company or "",
        "title": lead.title or "",
        "notes": f"Call status: {lead.status}. {call.summary or call.client_response or ''}".strip(),
        "status": lead.status,
    }

    call_outcome = {
        "subject": f"AI Call - {lead.name}",
        "description": call.summary or call.client_response or "Call completed",
        "interest_level": call.interest_level or "unknown",
        "duration": call.duration or 0,
        "meeting_time": call.meeting_time.isoformat() if call.meeting_time else None,
    }

    try:
        if source == "zoho" and tenant.zoho_credentials_encrypted:
            from app.services.crm.zoho import ZohoCRMService
            await ZohoCRMService.push_lead(tenant.zoho_credentials_encrypted, lead_data)
            logger.info(f"Synced lead {lead.id} back to Zoho")

        elif source == "hubspot" and tenant.hubspot_credentials_encrypted:
            from app.services.crm.hubspot import HubSpotCRMService

            meta = dict(lead.metadata_json or {})
            hs_id = meta.get("hubspot_contact_id")
            if not hs_id and lead.phone:
                hs_id = await HubSpotCRMService.search_contact_by_phone(
                    tenant.hubspot_credentials_encrypted, lead.phone
                )
            if hs_id:
                meta["hubspot_contact_id"] = str(hs_id)
                lead.metadata_json = meta
                db.commit()
                await HubSpotCRMService.patch_contact(
                    tenant.hubspot_credentials_encrypted, str(hs_id), lead_data
                )
                outcome_payload = {
                    **call_outcome,
                    "status": lead.status or call.status or "completed",
                    "summary": call.summary or call.client_response or call_outcome.get("description"),
                }
                await HubSpotCRMService.push_call_outcome(
                    tenant.hubspot_credentials_encrypted, str(hs_id), outcome_payload
                )
            else:
                created = await HubSpotCRMService.push_contact(
                    tenant.hubspot_credentials_encrypted, lead_data
                )
                new_id = created.get("id")
                if new_id:
                    meta["hubspot_contact_id"] = str(new_id)
                    lead.metadata_json = meta
                    db.commit()
                    outcome_payload = {
                        **call_outcome,
                        "status": lead.status or call.status or "completed",
                        "summary": call.summary or call.client_response or call_outcome.get("description"),
                    }
                    await HubSpotCRMService.push_call_outcome(
                        tenant.hubspot_credentials_encrypted, str(new_id), outcome_payload
                    )
            logger.info(f"Synced lead {lead.id} back to HubSpot")

        elif source == "salesforce" and tenant.salesforce_credentials_encrypted:
            from app.services.crm.salesforce import SalesforceCRMService
            await SalesforceCRMService.push_lead(tenant.salesforce_credentials_encrypted, lead_data)
            logger.info(f"Synced lead {lead.id} back to Salesforce")

        elif source == "brevo" and tenant.brevo_api_key_encrypted:
            from app.services.crm.brevo import BrevoCRMService
            await BrevoCRMService.push_contact(tenant.brevo_api_key_encrypted, lead_data)
            logger.info(f"Synced lead {lead.id} back to Brevo")

        elif source == "apollo" and tenant.apollo_api_key_encrypted:
            from app.services.crm.apollo import ApolloCRMService
            await ApolloCRMService.push_contact(tenant.apollo_api_key_encrypted, lead_data)
            logger.info(f"Synced lead {lead.id} back to Apollo")

        elif source == "google_sheets":
            pass  # Already handled by Google Sheets sync above

    except Exception as e:
        logger.error(f"Failed to sync lead {lead.id} back to {source}: {e}")
