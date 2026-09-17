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
        host = webhook_base.replace("https://", "wss://").replace("http://", "ws://")
        stream_url = f"{host}/api/voice/media-stream"
        status_cb = f"{webhook_base}/api/voice/stream-status?call_id={call_id}"
        status_cb_escaped = status_cb.replace("&", "&amp;")
        twiml = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Response>'
            '<Connect>'
            f'<Stream url="{stream_url}" statusCallback="{status_cb_escaped}">'
            f'<Parameter name="call_id" value="{call_id}"/>'
            f'<Parameter name="tenant_id" value="{tenant_id}"/>'
            "</Stream></Connect></Response>"
        )
        logger.info(f"Call {call_id}: stream_url={stream_url}")

        twilio = self._client_for_tenant(tenant)
        from app.utils.phone import normalize_phone_e164
        lead_phone_e164 = normalize_phone_e164(lead_phone)
        if not lead_phone_e164:
            raise ValueError(f"Invalid phone number: {lead_phone}")
        try:
            twilio_call = twilio.calls.create(
                to=lead_phone_e164,
                from_=tenant.outbound_phone_number,
                twiml=twiml,
                status_callback=status_url,
                status_callback_event=["initiated", "ringing", "answered", "completed"],
                status_callback_method="POST",
                record=True,
                recording_status_callback=f"{webhook_base}/api/voice/recording?call_id={call_id}",
            )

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

    # ────────────────────────────────────────────
    # Phone Number Management (Twilio direct)
    # ────────────────────────────────────────────

    def list_available_numbers(self, area_code: str = "415", country: str = "US") -> list:
        """Search for available phone numbers to buy."""
        numbers = self.twilio.available_phone_numbers(country).local.list(
            area_code=area_code,
            voice_enabled=True,
            limit=10,
        )
        return [
            {
                "phone_number": n.phone_number,
                "friendly_name": n.friendly_name,
                "locality": n.locality,
                "region": n.region,
            }
            for n in numbers
        ]

    def buy_phone_number(self, phone_number: str, tenant_id: str, db: Session) -> dict:
        """Buy a phone number from Twilio and assign it to a tenant (manual purchase, clears auto-provisioned)."""
        incoming = self.twilio.incoming_phone_numbers.create(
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
            db.commit()

        logger.info(f"Bought number {incoming.phone_number} (SID: {incoming.sid}) for tenant {tenant_id}")

        return {
            "sid": incoming.sid,
            "phone_number": incoming.phone_number,
        }

    def list_owned_numbers(self) -> list:
        """List phone numbers already owned in this Twilio account."""
        numbers = self.twilio.incoming_phone_numbers.list(limit=50)
        return [
            {
                "sid": n.sid,
                "phone_number": n.phone_number,
                "friendly_name": n.friendly_name,
            }
            for n in numbers
        ]

    def set_phone_number(self, phone_number_sid: str, tenant_id: str, db: Session) -> dict:
        """Assign an existing Twilio number to a tenant (manual assignment, clears auto-provisioned)."""
        number = self.twilio.incoming_phone_numbers(phone_number_sid).fetch()

        tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
        if tenant:
            # Clear auto-provisioned number if exists (user is manually setting a number)
            if tenant.auto_provisioned_phone_number_id:
                tenant.auto_provisioned_phone_number_id = None
                tenant.phone_number_status = None
            
            tenant.twilio_phone_number_sid = number.sid
            tenant.outbound_phone_number = number.phone_number
            db.commit()

        return {
            "sid": number.sid,
            "phone_number": number.phone_number,
        }
