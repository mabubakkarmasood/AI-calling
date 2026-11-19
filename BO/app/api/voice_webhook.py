"""
Twilio voice webhooks.

Handles:
  - TwiML response (tells Twilio to stream audio to our WebSocket)
  - Call status updates (ringing, answered, completed)
  - Recording callbacks
  - Inbound call handling (AI agent + optional IVR)
  - Inbound WebSocket for Twilio Media Streams
"""
import logging
import re
from datetime import datetime
from fastapi import APIRouter, WebSocket, Request, Query, HTTPException
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models.call import Call
from app.models.lead import Lead
from app.models.tenant import Tenant
from app.models.phone_number import PhoneNumber
from app.config import get_settings
from app.services.realtime_bridge import handle_twilio_stream
from app.services.voice_transfer import (
    build_live_transfer_twiml,
    ivr_option_is_live_agent,
    live_transfer_target,
)

logger = logging.getLogger(__name__)
settings = get_settings()
router = APIRouter()


def _twilio_validation_url(request: Request) -> str:
    """Public URL Twilio signed - must match WEBHOOK_BASE_URL when behind a reverse proxy."""
    webhook_base = (settings.WEBHOOK_BASE_URL or "").strip().rstrip("/")
    path = request.url.path
    query = request.url.query
    if webhook_base:
        url = f"{webhook_base}{path}"
    else:
        proto = request.headers.get("x-forwarded-proto", request.url.scheme)
        host = (
            request.headers.get("x-forwarded-host")
            or request.headers.get("host")
            or request.url.netloc
        )
        url = f"{proto}://{host}{path}"
    if query:
        url = f"{url}?{query}"
    return url


async def _validate_twilio_signature(request: Request) -> bool:
    """Verify that the request actually came from Twilio using X-Twilio-Signature."""
    if not settings.TWILIO_AUTH_TOKEN:
        logger.error(
            "TWILIO_AUTH_TOKEN is not configured - webhook %s cannot be verified",
            request.url.path,
        )
        return bool(settings.ALLOW_UNSIGNED_WEBHOOKS)
    sig = request.headers.get("X-Twilio-Signature", "")
    if not sig:
        # Fail closed: an unsigned request is exactly what a forger would send.
        logger.warning("Rejecting webhook %s: missing X-Twilio-Signature", request.url.path)
        return bool(settings.ALLOW_UNSIGNED_WEBHOOKS)
    try:
        from twilio.request_validator import RequestValidator
        validator = RequestValidator(settings.TWILIO_AUTH_TOKEN)
        url = _twilio_validation_url(request)
        if request.method == "POST":
            form = await request.form()
            params = {k: v for k, v in form.multi_items()}
        else:
            params = dict(request.query_params)
        valid = validator.validate(url, params, sig)
        if not valid:
            logger.warning(
                "Twilio signature validation failed: url=%s method=%s params=%s",
                url,
                request.method,
                sorted(params.keys()),
            )
        return valid
    except Exception as e:
        logger.error("Twilio signature validation error: %s", e)
        return False


@router.api_route("/twiml", methods=["GET", "POST"])
async def twiml_handler(
    request: Request,
    call_id: str = Query(""),
    tenant_id: str = Query(""),
):
    """
    Twilio fetches this URL when the lead answers the phone.
    We return TwiML that tells Twilio to stream audio to our WebSocket.
    """
    if not await _validate_twilio_signature(request):
        raise HTTPException(status_code=403, detail="Invalid Twilio signature")
    logger.info(f"Twilio TwiML requested: call_id={call_id}, tenant_id={tenant_id}")
    # Mark call as answered when Twilio fetches TwiML (lead picked up)
    if call_id:
        _db = SessionLocal()
        try:
            call = _db.query(Call).filter(Call.id == call_id).first()
            if call and not call.started_at:
                call.started_at = datetime.utcnow()
                call.status = "in_progress"
                _db.commit()
        except Exception as e:
            logger.warning(f"Could not update call on TwiML: {e}")
        finally:
            _db.close()
    # WebSocket URL for Twilio media stream (query params + Parameters for compatibility)
    webhook_base = settings.WEBHOOK_BASE_URL.strip().rstrip("/")
    host = webhook_base.replace("https://", "wss://").replace("http://", "ws://")
    stream_url = f"{host}/api/voice/media-stream?call_id={call_id}&tenant_id={tenant_id}"
    # XML requires & to be escaped as &amp; in attribute values
    stream_url_escaped = stream_url.replace("&", "&amp;")

    # Stream statusCallback helps debug connection/audio issues
    status_cb = f"{webhook_base}/api/voice/stream-status?call_id={call_id}"
    status_cb_escaped = status_cb.replace("&", "&amp;")
    twiml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Connect>
        <Stream url="{stream_url_escaped}" statusCallback="{status_cb_escaped}">
            <Parameter name="call_id" value="{call_id}" />
            <Parameter name="tenant_id" value="{tenant_id}" />
        </Stream>
    </Connect>
</Response>"""

    return Response(
        content=twiml,
        media_type="text/xml; charset=utf-8",
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.api_route("/stream-status", methods=["GET", "POST"])
async def stream_status_callback(request: Request, call_id: str = Query("")):
    """
    Twilio sends stream lifecycle events: stream-started, stream-stopped, stream-error.
    Use this to detect WebSocket connection failures and mark calls as failed.
    """
    form = await request.form() if request.method == "POST" else {}
    if not form:
        form = dict(request.query_params)
    stream_event = form.get("StreamEvent", "")
    stream_error = form.get("StreamError", "")
    stream_sid = form.get("StreamSid", "")
    logger.info(f"Stream status: call_id={call_id}, event={stream_event}, error={stream_error}, sid={stream_sid}")
    if stream_event == "stream-error" and call_id:
        # Log only: do not mark failed/completed here. Twilio may retry or the caller may still be on the line.
        logger.warning(
            "Stream error for call %s (not auto-failing): %s",
            call_id,
            stream_error or "unknown",
        )
    # Twilio expects 200+text/xml or 204 No Content; JSON causes error 15003
    return Response(status_code=204)


@router.api_route("/status", methods=["GET", "POST"])
async def status_callback(request: Request, call_id: str = Query("")):
    """
    Twilio sends status updates here as the call progresses.
    Events: initiated, ringing, answered, completed
    """
    if not await _validate_twilio_signature(request):
        raise HTTPException(status_code=403, detail="Invalid Twilio signature")
    form = await request.form() if request.method == "POST" else {}
    if not form:
        form = dict(request.query_params)
    call_status = form.get("CallStatus", "")
    call_duration = form.get("CallDuration", "0")
    twilio_call_sid = form.get("CallSid", "")
    answered_by = form.get("AnsweredBy", "")  # human, machine, etc.

    logger.info(f"Call {call_id} status: {call_status} (SID: {twilio_call_sid}, answered_by: {answered_by})")

    db = SessionLocal()
    try:
        call = db.query(Call).filter(Call.id == call_id).first()
        if not call:
            return {"status": "ok"}

        # Save Twilio SID
        if twilio_call_sid and not call.vapi_call_id:
            call.vapi_call_id = twilio_call_sid  # Reuse this column for Twilio SID

        # Map Twilio status to our status
        status_map = {
            "initiated": "initiated",
            "ringing": "ringing",
            "in-progress": "in_progress",
            "answered": "in_progress",
            "completed": "completed",
            "busy": "busy",
            "no-answer": "no_answer",
            "failed": "failed",
            "canceled": "failed",
        }
        new_status = status_map.get(call_status, call.status)

        if call_status == "answered" and not call.started_at:
            call.started_at = datetime.utcnow()

        if answered_by == "machine_start":
            new_status = "voicemail"
            call.status = "voicemail"
            logger.info(f"Call {call_id} went to voicemail")
        elif call_status in ("completed", "busy", "no-answer", "failed", "canceled"):
            from app.services.call_reconcile import apply_terminal_status_from_twilio
            from app.utils.voice_billing_rules import rules_for_call_direction

            dur = int(call_duration) if call_duration else None
            rules = rules_for_call_direction(db, call.direction or "outbound")
            apply_terminal_status_from_twilio(call, call_status, dur, voice_billing_rules=rules)
            new_status = call.status
        else:
            call.status = new_status
            new_status = call.status

        # Update lead on terminal call states
        if call_status in ("completed", "busy", "no-answer", "failed", "canceled") and call.lead_id:
            lead = db.query(Lead).filter(Lead.id == call.lead_id).first()
            if lead:
                lead.last_called_at = datetime.utcnow()
                if (lead.call_attempts or 0) < 1:
                    lead.call_attempts = 1
                if new_status == "voicemail":
                    lead.status = "no_answer"
                elif new_status in ("no_answer", "busy"):
                    lead.status = "no_answer"
                elif new_status == "failed":
                    lead.status = "failed"
                elif new_status == "completed":
                    # Only set to "contacted" if _finalize_call hasn't already
                    # set a more specific status (interested, meeting_scheduled, etc.)
                    if lead.status in ("calling", "queued", "new"):
                        lead.status = "contacted"

        db.commit()
    finally:
        db.close()

    # Twilio expects 200+text/xml or 204 No Content; JSON causes error 15003
    return Response(status_code=204)


@router.post("/recording")
async def recording_callback(request: Request, call_id: str = Query("")):
    """Twilio sends the recording URL here when recording is ready."""
    if not await _validate_twilio_signature(request):
        raise HTTPException(status_code=403, detail="Invalid Twilio signature")
    form = await request.form()
    recording_url = form.get("RecordingUrl", "")
    recording_sid = form.get("RecordingSid", "")

    if recording_url:
        # Twilio recording URLs need .mp3 appended
        full_url = f"{recording_url}.mp3"
        logger.info(f"Recording ready for call {call_id}: {full_url}")

        db = SessionLocal()
        try:
            call = db.query(Call).filter(Call.id == call_id).first()
            if call:
                call.recording_url = full_url
                db.commit()
        finally:
            db.close()

    # Twilio expects 200+text/xml or 204 No Content; JSON causes error 15003
    return Response(status_code=204)


def _normalize_phone(phone: str) -> str:
    """Strip a phone number to digits only (with leading +)."""
    if not phone:
        return ""
    digits = re.sub(r"[^\d+]", "", phone)
    return digits


def _find_tenant_by_number(db, called_number: str):
    """Look up the tenant that owns the called phone number."""
    norm = _normalize_phone(called_number)
    if not norm:
        return None
    tenant = db.query(Tenant).filter(Tenant.outbound_phone_number == norm).first()
    if tenant:
        return tenant
    pn = db.query(PhoneNumber).filter(PhoneNumber.phone_number == norm).first()
    if pn and pn.tenant_id:
        return db.query(Tenant).filter(Tenant.id == pn.tenant_id).first()
    return None


def _build_stream_twiml(call_id: str, tenant_id: str, call_type: str = "inbound", greeting: str = "") -> str:
    """Build TwiML that connects Twilio to our media stream WebSocket."""
    webhook_base = settings.WEBHOOK_BASE_URL.strip().rstrip("/")
    host = webhook_base.replace("https://", "wss://").replace("http://", "ws://")
    stream_url = f"{host}/api/voice/media-stream"
    status_cb = f"{webhook_base}/api/voice/stream-status?call_id={call_id}"
    status_cb_escaped = status_cb.replace("&", "&amp;")
    status_url = f"{webhook_base}/api/voice/status?call_id={call_id}"
    status_url_escaped = status_url.replace("&", "&amp;")

    say_block = ""
    if greeting:
        safe_greeting = greeting.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        say_block = f'    <Say voice="alice">{safe_greeting}</Say>\n    <Pause length="1"/>\n'

    return f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
{say_block}    <Connect>
        <Stream url="{stream_url}" statusCallback="{status_cb_escaped}">
            <Parameter name="call_id" value="{call_id}" />
            <Parameter name="tenant_id" value="{tenant_id}" />
            <Parameter name="call_type" value="{call_type}" />
        </Stream>
    </Connect>
</Response>"""


def _xml_response(twiml: str) -> Response:
    return Response(
        content=twiml,
        media_type="text/xml; charset=utf-8",
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.api_route("/inbound", methods=["GET", "POST"])
async def inbound_call(request: Request):
    """
    Handle inbound calls. Looks up the tenant by the called number,
    creates a Call record, matches caller to a lead, and routes to
    AI agent (straight or via IVR) based on tenant config.
    """
    form = await request.form() if request.method == "POST" else {}
    if not form:
        form = dict(request.query_params)

    called_number = form.get("To", "") or form.get("Called", "")
    caller_number = form.get("From", "") or form.get("Caller", "")
    twilio_call_sid = form.get("CallSid", "")

    logger.info(f"Inbound call: From={caller_number} To={called_number} SID={twilio_call_sid}")

    db = SessionLocal()
    try:
        tenant = _find_tenant_by_number(db, called_number)
        if not tenant:
            logger.warning(f"Inbound call to {called_number}: no tenant found")
            return _xml_response("""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Say>Sorry, this number is not configured to receive calls. Goodbye.</Say>
    <Hangup/>
</Response>""")

        if not tenant.is_active:
            return _xml_response("""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Say>This account is currently inactive. Please try again later. Goodbye.</Say>
    <Hangup/>
</Response>""")

        if not getattr(tenant, "inbound_enabled", False):
            return _xml_response("""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Say>Thank you for calling. This number is used for outbound calls only. Please contact us through our website. Goodbye.</Say>
    <Hangup/>
</Response>""")

        inbound_mode = getattr(tenant, "inbound_mode", "straight_ai") or "straight_ai"
        use_ivr = inbound_mode == "ivr" and bool(tenant.inbound_ivr_options)
        voice_feature = "ivr_mode" if use_ivr else "inbound_calling"
        from app.services.feature_usage_registry import FeatureUsageRegistry

        allowed, limit_msg, _, _ = FeatureUsageRegistry(db).check_allowed(tenant.id, voice_feature)
        if not allowed:
            logger.warning("inbound_call: limit reached tenant=%s feature=%s", tenant.id, voice_feature)
            return _xml_response("""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Say>We are unable to take your call at this time. Please try again later. Goodbye.</Say>
    <Hangup/>
</Response>""")

        # Match caller to existing lead
        lead = None
        norm_caller = _normalize_phone(caller_number)
        if norm_caller:
            lead = db.query(Lead).filter(
                Lead.tenant_id == tenant.id,
                Lead.phone == norm_caller,
            ).first()
            if not lead:
                for fmt in [norm_caller, norm_caller.lstrip("+"), norm_caller.lstrip("+1")]:
                    lead = db.query(Lead).filter(
                        Lead.tenant_id == tenant.id,
                        Lead.phone.contains(fmt[-10:]),
                    ).first()
                    if lead:
                        break

        # Create inbound Call record
        call = Call(
            tenant_id=tenant.id,
            direction="inbound",
            caller_number=caller_number,
            call_type="inbound",
            status="ringing",
            lead_id=lead.id if lead else None,
            vapi_call_id=twilio_call_sid or None,
            started_at=datetime.utcnow(),
        )
        db.add(call)
        db.commit()
        db.refresh(call)

        call_id = str(call.id)
        tenant_id = str(tenant.id)

        try:
            from app.services.usage_service import UsageService

            UsageService(db).increment_calls(
                tenant.id,
                direction="inbound",
                ivr=(inbound_mode == "ivr" and bool(tenant.inbound_ivr_options)),
            )
        except Exception as _ue:
            logger.warning("inbound_call: failed to increment call usage: %s", _ue)

        if inbound_mode == "ivr" and tenant.inbound_ivr_options:
            # Build IVR menu from tenant config
            ivr_options = tenant.inbound_ivr_options
            menu_text = tenant.inbound_greeting or f"Thank you for calling {tenant.name}."
            menu_text += " Please select from the following options: "
            for opt in ivr_options:
                if ivr_option_is_live_agent(opt):
                    menu_text += f"Press {opt['digit']} for {opt.get('label') or 'a live agent'}. "
                else:
                    menu_text += f"Press {opt['digit']} for {opt['label']}. "
            menu_text += "Or stay on the line to speak with our assistant."

            webhook_base = settings.WEBHOOK_BASE_URL.strip().rstrip("/")
            gather_url = f"{webhook_base}/api/voice/inbound-gather?call_id={call_id}&amp;tenant_id={tenant_id}"

            twiml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Gather numDigits="1" action="{gather_url}" method="POST" timeout="8">
        <Say voice="alice">{menu_text}</Say>
    </Gather>
    <Say voice="alice">We didn't receive a selection. Connecting you to our assistant now.</Say>
    <Pause length="1"/>
    <Connect>
        <Stream url="{settings.WEBHOOK_BASE_URL.strip().rstrip('/').replace('https://', 'wss://').replace('http://', 'ws://')}/api/voice/media-stream" statusCallback="{settings.WEBHOOK_BASE_URL.strip().rstrip('/')}/api/voice/stream-status?call_id={call_id}">
            <Parameter name="call_id" value="{call_id}" />
            <Parameter name="tenant_id" value="{tenant_id}" />
            <Parameter name="call_type" value="inbound" />
        </Stream>
    </Connect>
</Response>"""
            return _xml_response(twiml)
        else:
            # Straight to AI
            greeting = tenant.inbound_greeting or ""
            twiml = _build_stream_twiml(call_id, tenant_id, "inbound", greeting)
            return _xml_response(twiml)

    except Exception as e:
        logger.error(f"Inbound call error: {e}", exc_info=True)
        return _xml_response("""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Say>We're sorry, we are experiencing technical difficulties. Please try again later.</Say>
    <Hangup/>
</Response>""")
    finally:
        db.close()


@router.api_route("/inbound-gather", methods=["GET", "POST"])
async def inbound_gather(request: Request, call_id: str = Query(""), tenant_id: str = Query("")):
    """Handle IVR digit press from inbound call and route to the correct AI agent."""
    form = await request.form() if request.method == "POST" else {}
    if not form:
        form = dict(request.query_params)

    digits = form.get("Digits", "")
    logger.info(f"Inbound IVR gather: call_id={call_id}, digits={digits}")

    db = SessionLocal()
    try:
        tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first() if tenant_id else None
        call_type = "inbound"

        live_transfer_twiml = None
        if tenant and tenant.inbound_ivr_options:
            for opt in tenant.inbound_ivr_options:
                if str(opt.get("digit")) != str(digits):
                    continue
                if ivr_option_is_live_agent(opt):
                    ok, to_num = live_transfer_target(tenant)
                    if ok:
                        label = (getattr(tenant, "inbound_live_transfer_label", None) or opt.get("label") or "your representative").strip()
                        caller_id = (tenant.outbound_phone_number or "").strip()
                        live_transfer_twiml = build_live_transfer_twiml(
                            to_num,
                            caller_id=caller_id,
                            say_message=f"Connecting you with {label} now.",
                        )
                else:
                    call_type = f"inbound_{opt.get('prompt_type', 'general')}"
                break

        if call_id:
            call = db.query(Call).filter(Call.id == call_id).first()
            if call:
                if live_transfer_twiml:
                    ok, to_num = live_transfer_target(tenant) if tenant else (False, "")
                    if ok:
                        call.transfer_status = "completed"
                        call.transferred_to = to_num
                        call.ended_reason = "transferred"
                        call.status = "in_progress"
                else:
                    call.call_type = call_type
                db.commit()

        if live_transfer_twiml:
            return _xml_response(live_transfer_twiml)

        twiml = _build_stream_twiml(call_id, tenant_id, call_type)
        return _xml_response(twiml)
    except Exception as e:
        logger.error(f"Inbound gather error: {e}", exc_info=True)
        twiml = _build_stream_twiml(call_id, tenant_id, "inbound")
        return _xml_response(twiml)
    finally:
        db.close()


@router.websocket("/media-stream")
async def media_stream_websocket(
    websocket: WebSocket,
    call_id: str = Query(""),
    tenant_id: str = Query(""),
):
    """
    WebSocket endpoint that receives the Twilio Media Stream.
    Bridges audio between Twilio and OpenAI Realtime API.
    Twilio sends call_id and tenant_id in the 'start' message customParameters, not URL params.
    """
    logger.info("Media stream WebSocket ACCEPTING (call_id=%s, tenant_id=%s)", call_id or "?", tenant_id or "?")
    await websocket.accept()
    logger.info("Media stream WebSocket CONNECTED (call_id=%s, tenant_id=%s)", call_id or "from stream", tenant_id or "from stream")

    await handle_twilio_stream(websocket, call_id, tenant_id)
