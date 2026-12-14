"""
HubSpot CRM integration service.
Uses OAuth2 and the HubSpot v3 API to sync contacts/leads and log call outcomes.
"""
import logging
from datetime import datetime
from typing import AsyncIterator, Optional

import httpx

from app.config import get_settings
from app.utils.encryption import encrypt_data, decrypt_data

logger = logging.getLogger(__name__)
settings = get_settings()

HUBSPOT_AUTH_URL = "https://app.hubspot.com/oauth/authorize"
HUBSPOT_TOKEN_URL = "https://api.hubapi.com/oauth/v1/token"
HUBSPOT_API_BASE = "https://api.hubapi.com"


class HubSpotCRMService:
    """Service for interacting with HubSpot CRM API v3."""

    # ── OAuth helpers ────────────────────────────────────────────────

    @staticmethod
    def get_auth_url(tenant_id: str, client_id: Optional[str] = None) -> str:
        """Build the HubSpot OAuth2 authorization URL.
        
        Args:
            tenant_id: Tenant ID for state parameter
            client_id: Optional tenant-specific Client ID. If None, uses global from settings.
        """
        # Required scopes for HubSpot CRM integration:
        # - contacts.read/write: sync contacts/leads and create notes
        # - deals.read/write: create deals
        # Note: We use notes (via contacts.write) instead of calls.write for logging call outcomes
        scopes = "crm.objects.contacts.read crm.objects.contacts.write crm.objects.deals.read crm.objects.deals.write"
        client_id_to_use = client_id or settings.HUBSPOT_CLIENT_ID
        if not client_id_to_use:
            raise ValueError("HubSpot Client ID not configured. Provide tenant-specific credentials or set HUBSPOT_CLIENT_ID in .env")
        
        params = {
            "client_id": client_id_to_use,
            "redirect_uri": settings.HUBSPOT_REDIRECT_URI,
            "scope": scopes,
            "state": tenant_id,
        }
        qs = "&".join(f"{k}={v}" for k, v in params.items())
        return f"{HUBSPOT_AUTH_URL}?{qs}"

    @staticmethod
    async def exchange_code(code: str, client_id: Optional[str] = None, client_secret: Optional[str] = None) -> dict:
        """Exchange authorization code for tokens.
        
        Args:
            code: Authorization code from OAuth callback
            client_id: Optional tenant-specific Client ID. If None, uses global from settings.
            client_secret: Optional tenant-specific Client Secret. If None, uses global from settings.
        """
        client_id_to_use = client_id or settings.HUBSPOT_CLIENT_ID
        client_secret_to_use = client_secret or settings.HUBSPOT_CLIENT_SECRET
        
        if not client_id_to_use or not client_secret_to_use:
            raise ValueError("HubSpot Client ID/Secret not configured. Provide tenant-specific credentials or set HUBSPOT_CLIENT_ID/SECRET in .env")
        
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                HUBSPOT_TOKEN_URL,
                data={
                    "grant_type": "authorization_code",
                    "client_id": client_id_to_use,
                    "client_secret": client_secret_to_use,
                    "redirect_uri": settings.HUBSPOT_REDIRECT_URI,
                    "code": code,
                },
            )
            resp.raise_for_status()
            return resp.json()

    @staticmethod
    async def refresh_access_token(refresh_token: str) -> dict:
        """Refresh expired access token."""
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                HUBSPOT_TOKEN_URL,
                data={
                    "grant_type": "refresh_token",
                    "client_id": settings.HUBSPOT_CLIENT_ID,
                    "client_secret": settings.HUBSPOT_CLIENT_SECRET,
                    "refresh_token": refresh_token,
                },
            )
            resp.raise_for_status()
            return resp.json()

    @staticmethod
    async def _get_valid_token(creds: dict) -> str:
        """Return a valid access token, refreshing if needed."""
        try:
            data = await HubSpotCRMService.refresh_access_token(creds["refresh_token"])
            return data["access_token"]
        except Exception:
            return creds.get("access_token", "")

    # ── CRM operations ───────────────────────────────────────────────

    @staticmethod
    async def get_contacts(creds_encrypted: str, limit: int = 50, after: str = "") -> dict:
        """Fetch contacts from HubSpot."""
        creds = decrypt_data(creds_encrypted)
        token = await HubSpotCRMService._get_valid_token(creds)

        params = {
            "limit": limit,
            "properties": "firstname,lastname,phone,email,company,jobtitle,hs_lead_status",
        }
        if after:
            params["after"] = after

        async with httpx.AsyncClient() as client:
            resp = await client.get(
                f"{HUBSPOT_API_BASE}/crm/v3/objects/contacts",
                headers={"Authorization": f"Bearer {token}"},
                params=params,
            )
            resp.raise_for_status()
            return resp.json()

    @staticmethod
    async def iter_contacts(
        creds_encrypted: str, page_size: int = 100
    ) -> AsyncIterator[dict]:
        """Yield all HubSpot contacts, following paging cursors."""
        after = ""
        while True:
            page = await HubSpotCRMService.get_contacts(
                creds_encrypted, limit=page_size, after=after
            )
            results = page.get("results") or []
            for contact in results:
                yield contact
            after = (page.get("paging") or {}).get("next", {}).get("after") or ""
            if not after or not results:
                break

    @staticmethod
    async def search_contact_by_phone(creds_encrypted: str, phone: str) -> Optional[str]:
        """Return HubSpot contact id for an exact phone match, if any."""
        if not phone:
            return None
        creds = decrypt_data(creds_encrypted)
        token = await HubSpotCRMService._get_valid_token(creds)
        payload = {
            "filterGroups": [
                {
                    "filters": [
                        {
                            "propertyName": "phone",
                            "operator": "EQ",
                            "value": phone,
                        }
                    ]
                }
            ],
            "properties": ["phone", "firstname", "lastname"],
            "limit": 1,
        }
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{HUBSPOT_API_BASE}/crm/v3/objects/contacts/search",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
        results = data.get("results") or []
        if not results:
            return None
        return str(results[0].get("id"))

    @staticmethod
    async def patch_contact(creds_encrypted: str, contact_id: str, lead_data: dict) -> dict:
        """Update an existing HubSpot contact."""
        creds = decrypt_data(creds_encrypted)
        token = await HubSpotCRMService._get_valid_token(creds)

        parts = (lead_data.get("name") or "Unknown").split(" ", 1)
        first_name = parts[0]
        last_name = parts[1] if len(parts) > 1 else ""

        properties = {
            "firstname": first_name,
            "lastname": last_name,
            "phone": lead_data.get("phone", "") or "",
            "email": lead_data.get("email", "") or "",
            "company": lead_data.get("company", "") or "",
            "jobtitle": lead_data.get("title", "") or "",
        }
        if lead_data.get("status"):
            properties["hs_lead_status"] = str(lead_data["status"])

        async with httpx.AsyncClient() as client:
            resp = await client.patch(
                f"{HUBSPOT_API_BASE}/crm/v3/objects/contacts/{contact_id}",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                },
                json={"properties": properties},
            )
            resp.raise_for_status()
            return resp.json()

    @staticmethod
    async def push_contact(creds_encrypted: str, lead_data: dict) -> dict:
        """Create a contact in HubSpot."""
        creds = decrypt_data(creds_encrypted)
        token = await HubSpotCRMService._get_valid_token(creds)

        # Split name into first/last
        parts = (lead_data.get("name") or "Unknown").split(" ", 1)
        first_name = parts[0]
        last_name = parts[1] if len(parts) > 1 else ""

        payload = {
            "properties": {
                "firstname": first_name,
                "lastname": last_name,
                "phone": lead_data.get("phone", ""),
                "email": lead_data.get("email", ""),
                "company": lead_data.get("company", ""),
                "jobtitle": lead_data.get("title", ""),
            }
        }

        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{HUBSPOT_API_BASE}/crm/v3/objects/contacts",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
            resp.raise_for_status()
            return resp.json()

    @staticmethod
    async def push_call_outcome(
        creds_encrypted: str,
        contact_hubspot_id: str,
        call_data: dict,
    ) -> dict:
        """Log a call outcome as a Note on a HubSpot contact."""
        creds = decrypt_data(creds_encrypted)
        token = await HubSpotCRMService._get_valid_token(creds)

        meeting_time = call_data.get("meeting_time")
        meeting_line = f"Meeting Time: {meeting_time}\n" if meeting_time else ""
        note_body = (
            f"AI Call Outcome - {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}\n\n"
            f"Status: {call_data.get('status', 'unknown')}\n"
            f"Duration: {call_data.get('duration', 0)} seconds\n"
            f"Interest Level: {call_data.get('interest_level', 'N/A')}\n"
            f"{meeting_line}"
            f"Summary:\n{call_data.get('summary', 'No summary available')}\n"
            f"\n(Meeting details are stored as a note only; HubSpot meeting objects are not created.)"
        )

        # Create a note on the contact (uses contacts.write scope, no calls.write needed)
        payload = {
            "properties": {
                "hs_note_body": note_body,
                "hs_timestamp": datetime.utcnow().isoformat() + "Z",
            },
            "associations": [
                {
                    "to": {"id": contact_hubspot_id},
                    "types": [
                        {
                            "associationCategory": "HUBSPOT_DEFINED",
                            "associationTypeId": 214,  # note-to-contact
                        }
                    ],
                }
            ],
        }

        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{HUBSPOT_API_BASE}/crm/v3/objects/notes",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
            resp.raise_for_status()
            return resp.json()

    @staticmethod
    async def test_connection(creds_encrypted: str) -> bool:
        """Quick connectivity check."""
        try:
            result = await HubSpotCRMService.get_contacts(creds_encrypted, limit=1)
            return "results" in result
        except Exception as e:
            logger.warning(f"HubSpot connection test failed: {e}")
            return False
