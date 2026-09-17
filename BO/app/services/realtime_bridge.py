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
)
from app.agent_voices import get_preset, get_default_preset
from app.utils.live_call_capacity import try_acquire_live_slot, release_live_slot

logger = logging.getLogger(__name__)
logger.setLevel(logging.DEBUG)
settings = get_settings()

OPENAI_REALTIME_URL = "wss://api.openai.com/v1/realtime?model=gpt-4o-realtime-preview-2024-12-17"

# Track active calls for cleanup
active_sessions: dict = {}


class _TwilioMessageStream:
    """Replays buffered messages then yields from websocket. Used when params come from 'start' message."""

    def __init__(self, websocket, buffered: list):
        self._ws = websocket
        self._buffered = buffered or []

    def __aiter__(self):
        return self._stream()

    async def _stream(self):
        for msg in self._buffered:
            yield msg
        async for msg in self._ws.iter_text():
            yield msg


def _finalize_system_prompt(
    base: str,
    preset: dict,
    campaign_prompt_override: str | None = None,
) -> str:
    prompt = base + "\n\n## PRESET STYLE (FOLLOW STRICTLY)\n" + preset["style_instructions"]
    if campaign_prompt_override and str(campaign_prompt_override).strip():
        prompt += "\n\n## CAMPAIGN-SPECIFIC INSTRUCTIONS (FOLLOW STRICTLY)\n" + str(campaign_prompt_override).strip()
    return prompt


def _apply_profile_prompt_override(prompt: str, profile_prompt_override: str | None) -> str:
    if profile_prompt_override and str(profile_prompt_override).strip():
        prompt += "\n\n## AGENT PROFILE OVERRIDE\n" + str(profile_prompt_override).strip()
    return prompt


def _get_system_prompt(
    tenant: Tenant,
    call_type: str = "cold_call",
    lead: Lead = None,
    db: Session = None,
    preset_id: str = "",
    campaign_prompt_override: str | None = None,
    profile_prompt_override: str | None = None,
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
        return _apply_profile_prompt_override(
            _finalize_system_prompt(base, preset, campaign_prompt_override),
            profile_prompt_override,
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
        if db:
            last_call = db.query(Call).filter(
                Call.lead_id == lead.id
            ).order_by(Call.created_at.desc()).first()

        meeting_info = ""
        meeting_context = ""
        if lead.meeting_time:
            meeting_info = lead.meeting_time.strftime("%A, %B %d at %I:%M %p")
            meeting_context = f"- Scheduled Meeting: {meeting_info}"

        base = FOLLOW_UP_CALL_PROMPT.format(
            company_name=tenant.name,
            agent_name=tenant.agent_name or "Sarah",
            lead_name=lead.name or "there",
            lead_status=lead.status or "contacted",
            last_call_summary=last_call.summary if last_call and last_call.summary else "No previous call notes available",
            interest_level=last_call.interest_level if last_call and last_call.interest_level else "unknown",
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

    return _apply_profile_prompt_override(
        _finalize_system_prompt(base, preset, campaign_prompt_override),
        profile_prompt_override,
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
                "description": "Update the caller's email in our records.",
                "parameters": {
                    "type": "object",
                    "properties": {"email": {"type": "string", "description": "The email address"}},
                    "required": ["email"],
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
                "description": "Schedule a meeting with the caller after confirming email and availability.",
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
                "description": "End the call when the caller says goodbye or the conversation is done.",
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
                "name": "end_call",
                "description": "End the call when the customer says goodbye or the conversation is done.",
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
            "description": "Update the lead's email in our records. Call this when the lead says their email has changed, they want to use a different email, or they correct the email we have on file. Use the new email they provide.",
            "parameters": {
                "type": "object",
                "properties": {
                    "email": {"type": "string", "description": "The new/corrected email address the lead provided"},
                },
                "required": ["email"],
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
            "description": "Schedule a meeting with the lead when they agree to one. Only call this AFTER confirming email (either from check_lead_email or asked directly) AND after checking availability with check_availability.",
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
            "name": "end_call",
            "description": "End the call when the lead says goodbye or wants to hang up. Call this IMMEDIATELY after saying a brief goodbye when you hear: 'bye', 'ok bye', 'goodbye', 'thanks bye', 'gotta go', 'talk later', 'have a good one', 'take care', 'I have to go', etc. Do NOT keep talking-call this right away.",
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


def _stream_is_authorized(call, tenant_id: str) -> bool:
    """Media stream is only for a live call owned by the tenant in the URL."""
    if call is None:
        return False
    if str(call.tenant_id) != str(tenant_id):
        return False
    return (call.status or "initiated") in _STREAMABLE_CALL_STATUSES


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

    try:
        # Twilio sends params in the 'start' message customParameters, not URL query params.
        stream_call_type = ""
        if not call_id or not tenant_id:
            buffered = []
            while True:
                msg = await websocket.receive_text()
                buffered.append(msg)
                data = json.loads(msg)
                if data.get("event") == "start":
                    params = data.get("start", {}).get("customParameters", {})
                    call_id = params.get("call_id", "") or call_id
                    tenant_id = params.get("tenant_id", "") or tenant_id
                    stream_call_type = params.get("call_type", "")
                    break
        else:
            buffered = []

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

        # Connect to OpenAI Realtime API (if this fails, Twilio will play "application error")
        headers = {
            "Authorization": f"Bearer {settings.OPENAI_API_KEY}",
            "OpenAI-Beta": "realtime=v1",
        }
        try:
            openai_ws = await websockets.connect(OPENAI_REALTIME_URL, additional_headers=headers)
        except Exception as e:
            logger.error(f"OpenAI Realtime API connection failed for call {call_id}: {e}. Check OPENAI_API_KEY and Realtime API access.")
            raise

        campaign = None
        campaign_prompt_override = None
        if call and call.campaign_id:
            from app.models.campaign import Campaign
            from app.services.chat_orchestrator.voice_orchestrator import (
                log_voice_routing,
                resolve_voice_agent,
            )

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

        session_dict = {
            "modalities": ["text", "audio"],
            "instructions": _get_system_prompt(
                tenant,
                call_type=call_type,
                lead=lead,
                db=db,
                preset_id=preset_id,
                campaign_prompt_override=campaign_prompt_override,
                profile_prompt_override=profile_prompt_override,
            ),
            "voice": preset["voice"],
            "input_audio_format": "g711_ulaw",
            "output_audio_format": "g711_ulaw",
            "input_audio_transcription": {
                "model": "gpt-4o-mini-transcribe",
                "language": "en",
            },
            "turn_detection": {
                "type": "server_vad",
                "create_response": True,
                "interrupt_response": True,
                "threshold": 0.5,
                "prefix_padding_ms": 150,
                "silence_duration_ms": 280,
            },
            "tools": _get_tools(call_type, preset_id=preset_id),
            "tool_choice": "auto",
            "temperature": 0.6,
        }
        session_config = {"type": "session.update", "session": session_dict}
        await openai_ws.send(json.dumps(session_config))

        company = tenant.name or "our company"
        agent_name = tenant.agent_name or "Sarah"

        if call_type and call_type.startswith("inbound"):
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
        elif preset_id == "ecommerce_order_taker":
            greeting_instruction = (
                f"[System: Call connected. You're calling from {company}. "
                f"Start IMMEDIATELY: 'Hi, this is {agent_name} from {company}. We sell [describe products from company info]. "
                f"I'm calling to see if you're interested or looking for something specific. Would you like to hear about our products or place an order?' "
                f"Be friendly and clear. You ARE {company}.]"
            )
        elif preset_id == "customer_support":
            greeting_instruction = (
                f"[System: Call connected. You're {agent_name} from {company} customer support. "
                f"Start: 'Hi, this is {agent_name} from {company}. How can I help you today?' "
                f"Use get_company_info for any question. You ARE {company}.]"
            )
        elif call_type == "follow_up" and lead:
            meeting_hint = ""
            if lead.status == "meeting_scheduled" and lead.meeting_time:
                meeting_hint = f" You have a meeting with them on {lead.meeting_time.strftime('%A, %B %d at %I:%M %p')}. This is a reminder call - confirm they're still available."
            elif lead.status == "interested":
                meeting_hint = " They showed interest last time but didn't book. Follow up warmly and try to close a meeting."
            elif lead.status == "not_interested":
                meeting_hint = " They said no last time. Be gentle and respectful. One soft re-approach only."
            else:
                meeting_hint = " You spoke before. Re-engage naturally and see if they're interested."
            greeting_instruction = (
                f"[System: Follow-up call connected. You're calling {lead_name} from {company} - you've spoken before. "
                f"Greet them warmly: 'Hey {lead_name}! It's {agent_name} from {company}, how's it going?'{meeting_hint} "
                f"Be warm, familiar, and get to the point fast. You ARE {company}.]"
            )
        else:
            greeting_instruction = (
                f"[System: Call connected. You're calling {lead_name} from {company}. "
                f"Start IMMEDIATELY with a fast, friendly greeting - 'Hey {lead_name}! This is {agent_name} from {company}, quick question for you...' "
                f"Keep it punchy. Get to the point in under 10 seconds. Do NOT use placeholders. You ARE {company}.]"
            )

        await openai_ws.send(json.dumps({
            "type": "conversation.item.create",
            "item": {
                "type": "message",
                "role": "user",
                "content": [{"type": "input_text", "text": greeting_instruction}],
            },
        }))
        # Force speech-only greeting: per-response override disables tools for just this turn.
        await openai_ws.send(json.dumps({
            "type": "response.create",
            "response": {
                "modalities": ["text", "audio"],
                "tool_choice": "none",
            },
        }))

        # Track session. Grace period: don't send lead audio to OpenAI until agent has spoken,
        # so line noise doesn't trigger speech_started and cancel the greeting.
        active_sessions[call_id] = {
            "stream_sid": None,
            "openai_ws": openai_ws,
            "twilio_ws": websocket,
            "transcript": [],
            "start_time": datetime.utcnow(),
            "greeting_played": False,
            "grace_period_active": True,
            # OpenAI often emits greeting audio before Twilio sends streamSid - buffer until then.
            "pending_twilio_audio": deque(maxlen=600),
        }

        # Wrap websocket to replay buffered messages (connected, start) for _listen_twilio
        twilio_stream = _TwilioMessageStream(websocket, buffered)

        # Run both listeners concurrently
        await asyncio.gather(
            _listen_twilio(twilio_stream, openai_ws, call_id, websocket),
            _listen_openai(openai_ws, websocket, call_id, tenant_id, db),
        )

    except websockets.exceptions.ConnectionClosed:
        logger.info(f"WebSocket closed for call {call_id}")
    except Exception as e:
        logger.error(f"Error in call {call_id}: {e}", exc_info=True)
    finally:
        # Cleanup
        if openai_ws:
            try:
                await openai_ws.close()
            except Exception:
                pass

        # Finalize call data
        await _finalize_call(call_id, tenant_id)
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
                    # Safety: end grace period after 5s in case agent never responds
                    start = active_sessions[call_id].get("start_time")
                    if start and (datetime.utcnow() - start).total_seconds() > 5:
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
                    if not active_sessions[call_id].get("greeting_played"):
                        logger.debug(f"[{call_id}] Ignoring speech_started during greeting grace period")
                    else:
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
                    sess = active_sessions[call_id]
                    stream_sid = sess.get("stream_sid")
                    if stream_sid:
                        try:
                            await twilio_ws.send_text(json.dumps({
                                "event": "media",
                                "streamSid": stream_sid,
                                "media": {"payload": audio_delta},
                            }))
                        except Exception:
                            break
                    else:
                        sess["pending_twilio_audio"].append(audio_delta)

            elif response_type == "conversation.item.input_audio_transcription.completed":
                # Lead's speech transcribed
                t = response.get("transcript", "")
                transcript = t if isinstance(t, str) else (t.get("text") or t.get("content") or "") if isinstance(t, dict) else ""
                if transcript and call_id in active_sessions:
                    active_sessions[call_id]["transcript"].append(f"Lead: {transcript}")
                    logger.debug(f"[{call_id}] Lead transcript captured: {transcript[:80]}...")

            elif response_type == "conversation.item.input_audio_transcription.failed":
                logger.warning(f"[{call_id}] Input transcription failed: {response.get('error', {})}")

            elif response_type == "response.audio_transcript.done":
                # AI's response transcribed - end grace period and allow interrupt handling
                if call_id in active_sessions:
                    active_sessions[call_id]["greeting_played"] = True
                    active_sessions[call_id]["grace_period_active"] = False
                t = response.get("transcript", "")
                transcript = t if isinstance(t, str) else (t.get("text") or t.get("content") or "") if isinstance(t, dict) else ""
                if transcript and call_id in active_sessions:
                    active_sessions[call_id]["transcript"].append(f"Agent: {transcript}")
                    logger.debug(f"[{call_id}] Agent transcript captured: {transcript[:80]}...")

            elif response_type == "response.done":
                # End grace period so we can clear on interrupt
                if call_id in active_sessions:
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
                        _agent_fk = feature_key_for_preset(getattr(tenant, "agent_voice_preset", None) if tenant else None)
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

            elif response_type == "error":
                logger.error(f"OpenAI error for call {call_id}: {response.get('error')}")

    except websockets.exceptions.ConnectionClosed:
        pass
    except Exception as e:
        from starlette.websockets import WebSocketDisconnect
        if isinstance(e, WebSocketDisconnect):
            logger.info(f"[{call_id}] Twilio WebSocket disconnected (call ended)")
        else:
            logger.error(f"OpenAI listener error for call {call_id}: {e}", exc_info=True)


def _products_context_for_query(db: Session, tenant_id: str, query: str, limit: int = 10) -> str:
    """Format matching active products from the catalog for AI tool responses."""
    from uuid import UUID

    from sqlalchemy import or_

    from app.models.product import Product

    try:
        tid = UUID(str(tenant_id))
    except ValueError:
        return ""

    q = db.query(Product).filter(Product.tenant_id == tid, Product.is_active == True)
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
            results = kb.query(tenant_id, query, top_k=3, knowledge_base_type="calling")
            result = "\n\n".join([r.content for r in results])
            product_ctx = _products_context_for_query(db, tenant_id, query)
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
                result = f"We have the lead's email on file: {lead.email}. Confirm this with the lead - say something like 'I have your email as {lead.email}, is that correct?' If they say no or want to change it, ask for the correct email and call update_lead_email."
            else:
                result = "No email on file for this lead. You need to ask them for their email address."
        except Exception as e:
            logger.error(f"check_lead_email error: {e}")
            result = "Could not check email. Ask the lead for their email."

    elif func_name == "update_lead_email":
        email = (arguments.get("email") or "").strip()
        try:
            if not email or "@" not in email:
                result = "Invalid email. Ask the lead to repeat their email address."
            else:
                call = db.query(Call).filter(Call.id == call_id).first()
                lead = db.query(Lead).filter(Lead.id == call.lead_id).first() if call else None
                if lead:
                    lead.email = email
                    db.commit()
                    result = f"Lead's email updated to {email}. Use this email for the meeting invite."
                else:
                    result = "Could not find lead. Ask for their email again and try update_lead_email."
        except Exception as e:
            logger.error(f"update_lead_email error: {e}")
            result = "Could not update email. Ask the lead to repeat it and try again."

    elif func_name == "check_availability":
        date_str = arguments.get("date", "")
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

    elif func_name == "schedule_meeting":
        date_str = arguments.get("date", "")
        time_str = arguments.get("time", "")
        lead_name = arguments.get("lead_name", "")
        email = arguments.get("email", "")
        try:
            call = db.query(Call).filter(Call.id == call_id).first()
            if call:
                meeting_dt = datetime.fromisoformat(f"{date_str}T{time_str}")
                call.meeting_time = meeting_dt
                call.meeting_notes = f"Meeting with {lead_name}"
                db.commit()
                # Update lead email if provided
                lead = db.query(Lead).filter(Lead.id == call.lead_id).first() if call else None
                if lead and email:
                    lead.email = email
                    db.commit()
            result = f"Meeting scheduled for {date_str} at {time_str} with {lead_name}. Calendar invite will be sent to {email}."
        except Exception as e:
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
            if not call or not call.vapi_call_id or not tenant:
                result = "Could not end call (missing call SID or tenant)."
            elif (call.direction or "outbound") == "outbound":
                # Model sometimes calls end_call immediately after connect; that hangs up on the lead
                # before they can speak. Block very early hangups on outbound dials only.
                ref = call.started_at or call.created_at
                min_outbound_sec = 15.0
                if ref:
                    elapsed = (datetime.utcnow() - ref).total_seconds()
                    if elapsed < min_outbound_sec:
                        logger.warning(
                            "end_call tool ignored: outbound %s only %.1fs in (min %.0fs, reason=%r)",
                            call_id,
                            elapsed,
                            min_outbound_sec,
                            reason,
                        )
                        result = (
                            f"It is too soon to end this outbound call ({elapsed:.0f}s). "
                            "You must speak your greeting, listen for the lead, and only end after they "
                            "clearly say goodbye, refuse, or the conversation is naturally over. "
                            "Do not call end_call again until then."
                        )
                    else:
                        from app.services.calling_service import CallingService

                        CallingService().end_call(call.vapi_call_id, tenant)
                        result = "Call ended successfully."
                else:
                    from app.services.calling_service import CallingService

                    CallingService().end_call(call.vapi_call_id, tenant)
                    result = "Call ended successfully."
            else:
                from app.services.calling_service import CallingService

                CallingService().end_call(call.vapi_call_id, tenant)
                result = "Call ended successfully."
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
        if call.status in ("initiated", "ringing", "in_progress"):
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
        if transcript_text.strip():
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
                        _agent_fk = feature_key_for_preset(getattr(tenant, "agent_voice_preset", None) if tenant else None)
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

        # Update lead status
        lead = None
        tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
        if call.lead_id:
            lead = db.query(Lead).filter(Lead.id == call.lead_id).first()
            if lead:
                lead.last_called_at = datetime.utcnow()
                lead.call_attempts = (lead.call_attempts or 0) + 1
                if call.status in ("no_answer", "busy", "voicemail"):
                    lead.status = "no_answer"
                elif call.status == "failed":
                    lead.status = "failed"
                elif call.meeting_time:
                    lead.status = "meeting_scheduled"
                    lead.meeting_time = call.meeting_time
                elif call.interest_level == "hot":
                    lead.status = "interested"
                elif call.interest_level in ("warm", "cold"):
                    lead.status = "contacted"
                elif call.interest_level == "not_interested":
                    lead.status = "not_interested"
                elif call.started_at:
                    lead.status = "contacted"
                else:
                    lead.status = "no_answer"
                logger.info(f"Lead {lead.id} status updated to: {lead.status}")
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

        # Schedule meeting in Google Calendar + send email to lead
        if call.meeting_time:
            try:
                from app.services.google_calendar import GoogleCalendarService
                await GoogleCalendarService().create_meeting_event(call, db)
            except Exception as e:
                logger.error(f"Failed to create calendar event: {e}")

            try:
                from app.services.gmail_service import GmailService
                await GmailService().send_meeting_confirmation(call, db)
            except Exception as e:
                logger.error(f"Failed to send meeting confirmation email: {e}")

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
            await HubSpotCRMService.push_contact(tenant.hubspot_credentials_encrypted, lead_data)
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
