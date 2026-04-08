"""
Apollo.io integration service.
Uses API key authentication. Syncs leads/contacts and enriches data via Apollo API.
"""
import logging
from datetime import datetime
from typing import Optional

import httpx

from app.utils.encryption import encrypt_data, decrypt_data

logger = logging.getLogger(__name__)

APOLLO_API_BASE = "https://api.apollo.io/api/v1"


class ApolloCRMService:
    """Service for interacting with Apollo.io API."""

    # ── Key helpers ──────────────────────────────────────────────────

    @staticmethod
    def _get_api_key(encrypted_key: str) -> str:
        """Decrypt and return the stored API key."""
        data = decrypt_data(encrypted_key)
        return data.get("api_key", "")

    @staticmethod
    def _headers(api_key: str) -> dict:
        return {
            "Content-Type": "application/json",
            "Cache-Control": "no-cache",
            "x-api-key": api_key,
        }

    # ── Contact / Lead operations ────────────────────────────────────

    @staticmethod
    async def search_people(
        encrypted_key: str,
        query: str = "",
        page: int = 1,
        per_page: int = 25,
    ) -> dict:
        """Search people in Apollo.io."""
        api_key = ApolloCRMService._get_api_key(encrypted_key)

        payload = {
            "q_person_name": query,
            "page": page,
            "per_page": per_page,
        }

        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{APOLLO_API_BASE}/mixed_people/api_search",
                headers=ApolloCRMService._headers(api_key),
                json=payload,
            )
            resp.raise_for_status()
            return resp.json()

    @staticmethod
    async def get_contacts(encrypted_key: str, page: int = 1, per_page: int = 50) -> dict:
        """Fetch contacts from Apollo.io."""
        api_key = ApolloCRMService._get_api_key(encrypted_key)

        payload = {
            "page": page,
            "per_page": per_page,
            "sort_by_field": "contact_created_at",
            "sort_ascending": False,
        }

        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{APOLLO_API_BASE}/contacts/search",
                headers=ApolloCRMService._headers(api_key),
                json=payload,
            )
            if resp.status_code != 200:
                try:
                    err_body = resp.json()
                    err_msg = err_body.get("error", str(err_body))
                except Exception:
                    err_msg = resp.text or resp.reason_phrase
                logger.warning(f"Apollo contacts/search {resp.status_code}: {err_msg}")
                resp.raise_for_status()
            return resp.json()

    @staticmethod
    async def push_contact(encrypted_key: str, lead_data: dict) -> dict:
        """Create a contact in Apollo.io."""
        api_key = ApolloCRMService._get_api_key(encrypted_key)

        # Split name into first/last
        parts = (lead_data.get("name") or "Unknown").split(" ", 1)
        first_name = parts[0]
        last_name = parts[1] if len(parts) > 1 else ""

        payload = {
            "first_name": first_name,
            "last_name": last_name,
            "email": lead_data.get("email", ""),
            "organization_name": lead_data.get("company", ""),
            "title": lead_data.get("title", ""),
            "phone_numbers": [{"raw_number": lead_data.get("phone", "")}] if lead_data.get("phone") else [],
        }

        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{APOLLO_API_BASE}/contacts",
                headers=ApolloCRMService._headers(api_key),
                json=payload,
            )
            resp.raise_for_status()
            return resp.json()

    @staticmethod
    async def update_contact(encrypted_key: str, contact_id: str, update_data: dict) -> dict:
        """Update a contact in Apollo.io."""
        api_key = ApolloCRMService._get_api_key(encrypted_key)

        payload = {**update_data}

        async with httpx.AsyncClient() as client:
            resp = await client.put(
                f"{APOLLO_API_BASE}/contacts/{contact_id}",
                headers=ApolloCRMService._headers(api_key),
                json=payload,
            )
            resp.raise_for_status()
            return resp.json()

    @staticmethod
    async def push_call_outcome(
        encrypted_key: str,
        contact_id: str,
        call_data: dict,
    ) -> dict:
        """
        Log a call outcome by updating the contact's custom fields / notes in Apollo.
        Apollo doesn't have a native call-log API, so we update the contact with notes.
        """
        api_key = ApolloCRMService._get_api_key(encrypted_key)

        note = (
            f"AI Call Outcome - {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}\n"
            f"Status: {call_data.get('status', 'unknown')}\n"
            f"Duration: {call_data.get('duration', 0)}s\n"
            f"Interest Level: {call_data.get('interest_level', 'N/A')}\n"
            f"Summary: {call_data.get('summary', '')}\n"
            f"Meeting Time: {call_data.get('meeting_time', 'None')}"
        )

        # Create a note on the contact
        payload = {
            "body": note,
            "contact_id": contact_id,
        }

        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{APOLLO_API_BASE}/notes",
                headers=ApolloCRMService._headers(api_key),
                json=payload,
            )
            resp.raise_for_status()
            return resp.json()

    @staticmethod
    async def enrich_person(encrypted_key: str, email: str) -> dict:
        """Enrich a person's data using Apollo's enrichment API."""
        api_key = ApolloCRMService._get_api_key(encrypted_key)

        payload = {"email": email}

        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{APOLLO_API_BASE}/people/match",
                headers=ApolloCRMService._headers(api_key),
                json=payload,
            )
            resp.raise_for_status()
            return resp.json()

    @staticmethod
    async def test_connection(encrypted_key: str) -> bool:
        """Quick connectivity check using a simple search."""
        try:
            api_key = ApolloCRMService._get_api_key(encrypted_key)
            payload = {"page": 1, "per_page": 1}
            async with httpx.AsyncClient() as client:
                resp = await client.post(
                    f"{APOLLO_API_BASE}/contacts/search",
                    headers=ApolloCRMService._headers(api_key),
                    json=payload,
                )
                return resp.status_code == 200
        except Exception as e:
            logger.warning(f"Apollo connection test failed: {e}")
            return False
