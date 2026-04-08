"""
Brevo (formerly Sendinblue) integration service.
Uses API key authentication. Syncs contacts and logs call outcomes via Brevo API v3.
"""
import logging
from datetime import datetime
from typing import Optional

import httpx

from app.utils.encryption import encrypt_data, decrypt_data

logger = logging.getLogger(__name__)

BREVO_API_BASE = "https://api.brevo.com/v3"


class BrevoCRMService:
    """Service for interacting with Brevo API v3."""

    # ── Key helpers ──────────────────────────────────────────────────

    @staticmethod
    def _get_api_key(encrypted_key: str) -> str:
        """Decrypt and return the stored API key."""
        data = decrypt_data(encrypted_key)
        return data.get("api_key", "")

    @staticmethod
    def _headers(api_key: str) -> dict:
        return {
            "api-key": api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    # ── Contact operations ───────────────────────────────────────────

    @staticmethod
    async def get_contacts(encrypted_key: str, limit: int = 50, offset: int = 0) -> dict:
        """Fetch contacts from Brevo."""
        api_key = BrevoCRMService._get_api_key(encrypted_key)

        async with httpx.AsyncClient() as client:
            resp = await client.get(
                f"{BREVO_API_BASE}/contacts",
                headers=BrevoCRMService._headers(api_key),
                params={"limit": limit, "offset": offset},
            )
            resp.raise_for_status()
            return resp.json()

    @staticmethod
    async def push_contact(encrypted_key: str, lead_data: dict) -> dict:
        """Create or update a contact in Brevo."""
        api_key = BrevoCRMService._get_api_key(encrypted_key)

        payload = {
            "email": lead_data.get("email", ""),
            "attributes": {
                "FIRSTNAME": (lead_data.get("name") or "").split(" ")[0],
                "LASTNAME": " ".join((lead_data.get("name") or "").split(" ")[1:]),
                "SMS": lead_data.get("phone", ""),
                "COMPANY": lead_data.get("company", ""),
                "JOBTITLE": lead_data.get("title", ""),
            },
            "updateEnabled": True,
        }

        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{BREVO_API_BASE}/contacts",
                headers=BrevoCRMService._headers(api_key),
                json=payload,
            )
            resp.raise_for_status()
            return resp.json()

    @staticmethod
    async def push_call_outcome(
        encrypted_key: str,
        contact_email: str,
        call_data: dict,
    ) -> dict:
        """
        Log a call outcome by sending a transactional event to Brevo.
        This creates an event on the contact's timeline.
        """
        api_key = BrevoCRMService._get_api_key(encrypted_key)

        event_data = {
            "call_status": call_data.get("status", "unknown"),
            "duration_seconds": call_data.get("duration", 0),
            "interest_level": call_data.get("interest_level", "N/A"),
            "summary": (call_data.get("summary", "") or "")[:500],
            "meeting_time": call_data.get("meeting_time", "None"),
            "date": datetime.utcnow().isoformat(),
        }

        # Use Brevo's track event API
        payload = {
            "email": contact_email,
            "event": "ai_call_completed",
            "eventdata": {"data": event_data},
        }

        async with httpx.AsyncClient() as client:
            resp = await client.post(
                "https://in-automate.brevo.com/api/v2/trackEvent",
                headers={
                    "ma-key": api_key,
                    "Content-Type": "application/json",
                },
                json=payload,
            )
            # Track event returns 204 on success
            if resp.status_code in (200, 204):
                return {"success": True}
            resp.raise_for_status()
            return resp.json()

    @staticmethod
    async def get_lists(encrypted_key: str) -> dict:
        """Fetch contact lists (folders) from Brevo."""
        api_key = BrevoCRMService._get_api_key(encrypted_key)

        async with httpx.AsyncClient() as client:
            resp = await client.get(
                f"{BREVO_API_BASE}/contacts/lists",
                headers=BrevoCRMService._headers(api_key),
                params={"limit": 50, "offset": 0},
            )
            resp.raise_for_status()
            return resp.json()

    @staticmethod
    async def test_connection(encrypted_key: str) -> bool:
        """Quick connectivity check using the account info endpoint."""
        try:
            api_key = BrevoCRMService._get_api_key(encrypted_key)
            async with httpx.AsyncClient() as client:
                resp = await client.get(
                    f"{BREVO_API_BASE}/account",
                    headers=BrevoCRMService._headers(api_key),
                )
                return resp.status_code == 200
        except Exception as e:
            logger.warning(f"Brevo connection test failed: {e}")
            return False
