"""
Calling service using Twilio for telephony + OpenAI Realtime API for voice AI.

Flow:
  1. Backend calls Twilio REST API to place an outbound call
  2. Twilio dials the lead's phone from the company number
  3. When lead picks up, Twilio streams audio to our WebSocket endpoint
  4. Our WebSocket handler bridges Twilio audio <-> OpenAI Realtime API
  5. OpenAI handles speech-to-text, thinking, and text-to-speech in real-time
  6. After the call, we process transcript/summary/meeting data
"""
import logging
import asyncio
from twilio.rest import Client as TwilioClient
from twilio.base.exceptions import TwilioRestException
from sqlalchemy.orm import Session
from typing import Optional
from uuid import UUID

from app.config import get_settings
from app.models.tenant import Tenant
from app.utils.api_rate_limiter import twilio_limiter
from app.utils.live_call_capacity import reject_new_dial_if_full
from app.utils.encryption import decrypt_data

logger = logging.getLogger(__name__)
settings = get_settings()


def _twilio_client(tenant: Tenant):
    """Use tenant Twilio account if configured, else global (enterprise multi-account)."""
    if tenant.twilio_account_sid and tenant.twilio_auth_token_encrypted:
        try:
            data = decrypt_data(tenant.twilio_auth_token_encrypted)
            token = data.get("auth_token") or data.get("token")
            if token:
                return TwilioClient(tenant.twilio_account_sid, token)
        except Exception as e:
            logger.warning(f"Tenant Twilio decrypt failed, using global: {e}")
    return TwilioClient(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN)


class CallingService:
    def __init__(self, tenant: Optional[Tenant] = None):
        self._tenant = tenant
        if tenant:
            self.twilio = self._client_for_tenant(tenant)
        else:
            self.twilio = TwilioClient(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN)

    def _client_for_tenant(self, tenant: Tenant):
        return _twilio_client(tenant)

    async def create_outbound_call(
        self,
        tenant_id: str,
        lead_phone: str,
        lead_name: str,
        call_id: str,
        db: Session,
    ) -> dict:
        """
        Initiate an outbound call via Twilio with rate limiting.
        Twilio calls the lead, and when they answer, audio streams to our WebSocket
        where we bridge it to OpenAI Realtime API.
        """
        reject_new_dial_if_full(tenant_id)

        # Wait for rate limit before making API call
        await twilio_limiter.wait_if_needed(tenant_id=tenant_id)
        
        # Check if we can make the call (rate limit check)
        if not await twilio_limiter.acquire(tenant_id=tenant_id):
            raise ValueError(
                "Rate limit exceeded for Twilio API. Please wait before making another call."
            )

        tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
        if not tenant:
            raise ValueError("Tenant not found")

        # Use auto-provisioned number if available, otherwise fall back to manual
        phone_number = tenant.outbound_phone_number
        if not phone_number:
            # Check if tenant has auto-provisioned number
            if tenant.auto_provisioned_phone_number_id:
                from app.models.phone_number import PhoneNumber
                auto_number = db.query(PhoneNumber).filter(
                    PhoneNumber.id == tenant.auto_provisioned_phone_number_id
                ).first()
                if auto_number:
                    phone_number = auto_number.phone_number
                    tenant.outbound_phone_number = phone_number  # Cache it
                    db.commit()

        if not phone_number:
            raise ValueError(
                "No outbound phone number configured. "
                "If you have a subscription, a number should be auto-provisioned. "
                "Contact support or go to Settings > Phone Number."
            )

        webhook_base = settings.WEBHOOK_BASE_URL.strip().rstrip("/")
        if "localhost" in webhook_base.lower() or "127.0.0.1" in webhook_base:
            logger.warning(
                "WEBHOOK_BASE_URL is localhost - Twilio's servers cannot open a WebSocket to your machine. "
                "The call may ring then drop when answered. Use a public tunnel URL (ngrok, Cloudflare Tunnel) "
                "or a deployed HTTPS base URL for voice."
            )
        status_url = f"{webhook_base}/api/voice/status?call_id={call_id}"
        from app.services.outbound_twiml import build_outbound_media_stream_twiml

        use_amd = bool(getattr(settings, "TWILIO_OUTBOUND_AMD_ENABLED", True))
        twilio = self._client_for_tenant(tenant)
        from app.utils.phone import normalize_phone_e164
        lead_phone_e164 = normalize_phone_e164(lead_phone)
        if not lead_phone_e164:
            raise ValueError(f"Invalid phone number: {lead_phone}")
        try:
            create_kwargs: dict = {
                "to": lead_phone_e164,
                "from_": tenant.outbound_phone_number,
                "status_callback": status_url,
                "status_callback_event": ["initiated", "ringing", "answered", "completed"],
                "status_callback_method": "POST",
                "record": True,
                "recording_status_callback": f"{webhook_base}/api/voice/recording?call_id={call_id}",
            }
            if use_amd:
                answer_url = (
                    f"{webhook_base}/api/voice/outbound-answer"
                    f"?call_id={call_id}&tenant_id={tenant_id}"
                )
                amd_url = (
                    f"{webhook_base}/api/voice/amd-callback"
                    f"?call_id={call_id}&tenant_id={tenant_id}"
                )
                gate = bool(getattr(settings, "TWILIO_OUTBOUND_AMD_GATE_STREAM", False))
                create_kwargs.update(
                    {
                        "url": answer_url,
                        "method": "POST",
                        "machine_detection": "Enable",
                        "async_amd": "true",
                        "async_amd_status_callback": amd_url,
                        "async_amd_status_callback_method": "POST",
                        "machine_detection_timeout": 25,
                        "machine_detection_speech_threshold": 1800 if not gate else 2400,
                        "machine_detection_speech_end_threshold": 1000 if not gate else 1200,
                        "machine_detection_silence_timeout": 4000 if not gate else 5000,
                    }
                )
                logger.info(
                    "Call %s: outbound AMD enabled gate_stream=%s answer_url=%s",
                    call_id,
                    gate,
                    answer_url,
                )
            else:
                twiml = build_outbound_media_stream_twiml(call_id, tenant_id, webhook_base)
                create_kwargs["twiml"] = twiml
                logger.info("Call %s: direct media stream (AMD disabled)", call_id)

            twilio_call = twilio.calls.create(**create_kwargs)

            try:
                from app.services.realtime_bridge import schedule_outbound_openai_prewarm

                schedule_outbound_openai_prewarm(call_id, tenant_id)
            except Exception:
                pass

            logger.info(
                f"Outbound call created: SID={twilio_call.sid} "
                f"to={lead_phone_e164} from={tenant.outbound_phone_number}"
            )

            return {
                "id": twilio_call.sid,
                "status": twilio_call.status,
                "phone_number": lead_phone_e164,
            }
        except TwilioRestException as e:
            logger.error(f"Twilio API error: {e}")
            if e.code == 20429:  # Rate limit exceeded
                raise ValueError("Twilio rate limit exceeded. Please try again later.")
            if e.code == 21219:  # Unverified number (trial account)
                raise ValueError(
                    "Trial account: You can only call verified numbers. "
                    "Add this number in Twilio Console -> Phone Numbers -> Manage -> Verified Caller IDs, "
                    "or upgrade to a paid account at twilio.com to call any number."
                )
            raise

    def end_call(self, twilio_call_sid: str, tenant: Tenant) -> None:
        """End/hang up an active Twilio call."""
        twilio = self._client_for_tenant(tenant)
        call_resource = twilio.calls(twilio_call_sid)
        call_resource.update(status="completed")
        logger.info(f"Hung up call {twilio_call_sid}")

    def connect_outbound_ai_stream(
        self,
        twilio_call_sid: str,
        tenant: Tenant,
        call_id: str,
        tenant_id: str,
    ) -> None:
        """After AMD detects a human, attach the Media Stream TwiML to start the AI."""
        from app.services.outbound_twiml import build_outbound_media_stream_twiml

        webhook_base = settings.WEBHOOK_BASE_URL.strip().rstrip("/")
        twiml = build_outbound_media_stream_twiml(call_id, tenant_id, webhook_base)
        self._client_for_tenant(tenant).calls(twilio_call_sid).update(twiml=twiml)
        logger.info("Call %s: AMD human - connected media stream (SID %s)", call_id, twilio_call_sid)

    def redirect_call_to_live_agent(
        self,
        twilio_call_sid: str,
        tenant: Tenant,
        to_number: str,
        *,
        say_message: str | None = None,
    ) -> None:
        """Replace in-progress call TwiML with Dial to a live agent (ends Media Stream)."""
        from app.services.voice_transfer import build_live_transfer_twiml

        twilio = self._client_for_tenant(tenant)
        caller_id = (tenant.outbound_phone_number or "").strip()
        label = (getattr(tenant, "inbound_live_transfer_label", None) or "a team member").strip()
        default_say = say_message or f"Please hold while we connect you with {label}."
        twiml = build_live_transfer_twiml(
            to_number,
            caller_id=caller_id,
            say_message=default_say,
        )
        twilio.calls(twilio_call_sid).update(twiml=twiml)
        logger.info("Redirected Twilio call %s to live agent %s", twilio_call_sid, to_number[:6] + "...")

    # ────────────────────────────────────────────
    # Phone Number Management (Twilio direct)
    # ────────────────────────────────────────────

    def list_available_numbers(self, area_code: str = "415", country: str = "US", limit: int = 15) -> list:
        """Search for available phone numbers to buy (local, toll-free, mobile fallbacks)."""
        area_code = (area_code or "").strip()
        avail = self.twilio.available_phone_numbers(country)
        seen: set[str] = set()
        out: list[dict] = []

        def _append(batch) -> None:
            for n in batch or []:
                pn = getattr(n, "phone_number", None)
                if not pn or pn in seen:
                    continue
                seen.add(pn)
                out.append(
                    {
                        "phone_number": pn,
                        "friendly_name": getattr(n, "friendly_name", None),
                        "locality": getattr(n, "locality", None),
                        "region": getattr(n, "region", None),
                    }
                )

        strategies: list = []
        if area_code:
            strategies.extend(
                [
                    lambda: avail.local.list(area_code=area_code, voice_enabled=True, limit=limit),
                    lambda: avail.local.list(area_code=area_code, limit=limit),
                    lambda: avail.toll_free.list(voice_enabled=True, limit=limit),
                    lambda: avail.mobile.list(area_code=area_code, voice_enabled=True, limit=limit),
                ]
            )
        else:
            strategies.extend(
                [
                    lambda: avail.local.list(voice_enabled=True, limit=limit),
                    lambda: avail.toll_free.list(voice_enabled=True, limit=limit),
                ]
            )

        for fetch in strategies:
            if len(out) >= limit:
                break
            try:
                _append(fetch())
            except TwilioRestException as e:
                logger.debug("Twilio available-numbers search skipped: %s", e)

        return out[:limit]

    def claim_phone_number(
        self,
        tenant_id: str,
        db: Session,
        *,
        phone_number: str,
        phone_number_sid: str | None = None,
    ) -> dict:
        """Assign a number already in the telephony account or shared pool to this tenant."""
        from uuid import UUID
        from app.models.phone_number import PhoneNumber, PhoneNumberStatus
        from app.services.phone_number_claim import PhoneNumberTakenError, assert_phone_available_for_tenant
        from app.services.phone_number_inventory import PhoneNumberInventoryService

        tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
        if not tenant:
            raise ValueError("Tenant not found")

        norm = assert_phone_available_for_tenant(db, phone_number, UUID(tenant_id))

        inv = db.query(PhoneNumber).filter(PhoneNumber.phone_number == norm).first()
        if inv and inv.status == PhoneNumberStatus.AVAILABLE:
            assigned = PhoneNumberInventoryService(db).assign_to_tenant(
                tenant.id, phone_number_id=inv.id
            )
            return {
                "sid": assigned.provider_sid,
                "phone_number": assigned.phone_number,
            }

        client = self._client_for_tenant(tenant)
        sid = phone_number_sid
        if not sid:
            for n in client.incoming_phone_numbers.list(phone_number=norm, limit=1):
                sid = n.sid
                break
        if not sid:
            raise ValueError("Number not found in your account. Search and purchase it instead.")

        return self.set_phone_number(sid, tenant_id, db)

    def buy_phone_number(self, phone_number: str, tenant_id: str, db: Session) -> dict:
        """Buy a phone number from Twilio and assign it to a tenant (manual purchase, clears auto-provisioned)."""
        from uuid import UUID
        from app.services.phone_number_claim import PhoneNumberTakenError, assert_phone_available_for_tenant

        tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
        try:
            norm = assert_phone_available_for_tenant(db, phone_number, UUID(tenant_id))
        except PhoneNumberTakenError:
            raise

        client = self._client_for_tenant(tenant) if tenant else self.twilio
        # Already on account (e.g. after detach) — claim instead of purchasing again
        existing = client.incoming_phone_numbers.list(phone_number=norm, limit=1)
        if existing:
            return self.claim_phone_number(
                tenant_id, db, phone_number=norm, phone_number_sid=existing[0].sid
            )

        incoming = client.incoming_phone_numbers.create(
            phone_number=phone_number,
            voice_url=f"{settings.WEBHOOK_BASE_URL}/api/voice/inbound",
            voice_method="POST",
            friendly_name=f"AI Caller - {tenant_id[:8]}",
        )

        # Save to tenant
        tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
        if tenant:
            # Clear auto-provisioned number if exists (user is manually buying a number)
            if tenant.auto_provisioned_phone_number_id:
                tenant.auto_provisioned_phone_number_id = None
                tenant.phone_number_status = None
            
            tenant.twilio_phone_number_sid = incoming.sid
            tenant.outbound_phone_number = incoming.phone_number
            tenant.inbound_enabled = True
            db.commit()

        logger.info(f"Bought number {incoming.phone_number} (SID: {incoming.sid}) for tenant {tenant_id}")

        return {
            "sid": incoming.sid,
            "phone_number": incoming.phone_number,
        }

    def list_owned_numbers(self) -> list:
        """List phone numbers already owned in this Twilio account (no tenant filter)."""
        numbers = self.twilio.incoming_phone_numbers.list(limit=50)
        return [
            {
                "sid": n.sid,
                "phone_number": n.phone_number,
                "friendly_name": n.friendly_name,
            }
            for n in numbers
        ]

    def list_owned_numbers_for_tenant(self, tenant: Tenant, db: Session) -> list:
        """List numbers visible to this tenant (dedicated subaccount or shared-inventory rules)."""
        from app.models.phone_number import PhoneNumber, PhoneNumberStatus

        client = self._client_for_tenant(tenant)
        numbers = client.incoming_phone_numbers.list(limit=100)
        dedicated = bool(tenant.twilio_account_sid and tenant.twilio_auth_token_encrypted)
        current_phone = (tenant.outbound_phone_number or "").strip()

        def _assignment(phone: str, sid: str) -> str:
            if current_phone and phone == current_phone:
                return "current"
            inv = db.query(PhoneNumber).filter(PhoneNumber.phone_number == phone).first()
            if inv and inv.status == PhoneNumberStatus.ASSIGNED and inv.tenant_id and inv.tenant_id != tenant.id:
                return "taken"
            other = (
                db.query(Tenant)
                .filter(Tenant.id != tenant.id, Tenant.outbound_phone_number == phone)
                .first()
            )
            if other:
                return "taken"
            if tenant.twilio_phone_number_sid and sid == tenant.twilio_phone_number_sid and not current_phone:
                return "available"
            return "available"

        if dedicated:
            return [
                {
                    "sid": n.sid,
                    "phone_number": n.phone_number,
                    "friendly_name": n.friendly_name,
                    "assignment": _assignment(n.phone_number, n.sid),
                }
                for n in numbers
            ]

        tid_short = str(tenant.id)[:8]
        other_tenants = db.query(Tenant).filter(Tenant.id != tenant.id).all()
        other_sids = {t.twilio_phone_number_sid for t in other_tenants if t.twilio_phone_number_sid}
        other_phones = {t.outbound_phone_number for t in other_tenants if t.outbound_phone_number}
        inventory_by_phone: dict[str, UUID] = {}
        for row in db.query(PhoneNumber).filter(PhoneNumber.tenant_id.isnot(None)).all():
            if row.phone_number:
                inventory_by_phone[row.phone_number] = row.tenant_id

        visible: list[dict] = []
        for n in numbers:
            fn = (n.friendly_name or "") or ""
            belongs_current = (
                (tenant.twilio_phone_number_sid and n.sid == tenant.twilio_phone_number_sid)
                or (tenant.outbound_phone_number and n.phone_number == tenant.outbound_phone_number)
                or f"AI Caller - {tid_short}" in fn
            )
            if belongs_current:
                assignment = _assignment(n.phone_number, n.sid)
                visible.append(
                    {
                        "sid": n.sid,
                        "phone_number": n.phone_number,
                        "friendly_name": n.friendly_name,
                        "assignment": assignment,
                    }
                )
                continue
            if fn.startswith("AI Caller -") and tid_short not in fn:
                continue
            if n.sid in other_sids or n.phone_number in other_phones:
                continue
            inv_owner = inventory_by_phone.get(n.phone_number)
            if inv_owner and inv_owner != tenant.id:
                continue
            visible.append(
                {
                    "sid": n.sid,
                    "phone_number": n.phone_number,
                    "friendly_name": n.friendly_name,
                    "assignment": _assignment(n.phone_number, n.sid),
                }
            )
        return visible

    def set_phone_number(self, phone_number_sid: str, tenant_id: str, db: Session) -> dict:
        """Assign an existing Twilio number to a tenant (manual assignment, clears auto-provisioned)."""
        from uuid import UUID
        from app.services.phone_number_claim import PhoneNumberTakenError, assert_phone_available_for_tenant

        tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
        client = self._client_for_tenant(tenant) if tenant else self.twilio
        number = client.incoming_phone_numbers(phone_number_sid).fetch()
        assert_phone_available_for_tenant(db, number.phone_number, UUID(tenant_id))

        tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
        if tenant:
            # Clear auto-provisioned number if exists (user is manually setting a number)
            if tenant.auto_provisioned_phone_number_id:
                tenant.auto_provisioned_phone_number_id = None
                tenant.phone_number_status = None
            
            tenant.twilio_phone_number_sid = number.sid
            tenant.outbound_phone_number = number.phone_number
            tenant.inbound_enabled = True
            db.commit()

        return {
            "sid": number.sid,
            "phone_number": number.phone_number,
        }
