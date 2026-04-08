"""
Salesforce CRM integration service.
Uses OAuth2 (Web Server flow) and the REST API to sync leads and log call outcomes.
"""
import logging
from datetime import datetime
from typing import Optional

import httpx

from app.config import get_settings
from app.utils.encryption import encrypt_data, decrypt_data

logger = logging.getLogger(__name__)
settings = get_settings()

SF_AUTH_URL = "https://login.salesforce.com/services/oauth2/authorize"
SF_TOKEN_URL = "https://login.salesforce.com/services/oauth2/token"


class SalesforceCRMService:
    """Service for interacting with Salesforce REST API."""

    # ── OAuth helpers ────────────────────────────────────────────────

    @staticmethod
    def get_auth_url(tenant_id: str, client_id: Optional[str] = None) -> str:
        """Build the Salesforce OAuth2 authorization URL.
        
        Args:
            tenant_id: Tenant ID for state parameter
            client_id: Optional tenant-specific Client ID. If None, uses global from settings.
        """
        client_id_to_use = client_id or settings.SALESFORCE_CLIENT_ID
        if not client_id_to_use:
            raise ValueError("Salesforce Client ID not configured. Provide tenant-specific credentials or set SALESFORCE_CLIENT_ID in .env")
        
        params = {
            "response_type": "code",
            "client_id": client_id_to_use,
            "redirect_uri": settings.SALESFORCE_REDIRECT_URI,
            "state": tenant_id,
            "prompt": "consent",
        }
        qs = "&".join(f"{k}={v}" for k, v in params.items())
        return f"{SF_AUTH_URL}?{qs}"

    @staticmethod
    async def exchange_code(code: str, client_id: Optional[str] = None, client_secret: Optional[str] = None) -> dict:
        """Exchange authorization code for tokens.
        
        Args:
            code: Authorization code from OAuth callback
            client_id: Optional tenant-specific Client ID. If None, uses global from settings.
            client_secret: Optional tenant-specific Client Secret. If None, uses global from settings.
        """
        client_id_to_use = client_id or settings.SALESFORCE_CLIENT_ID
        client_secret_to_use = client_secret or settings.SALESFORCE_CLIENT_SECRET
        
        if not client_id_to_use or not client_secret_to_use:
            raise ValueError("Salesforce Client ID/Secret not configured. Provide tenant-specific credentials or set SALESFORCE_CLIENT_ID/SECRET in .env")
        
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                SF_TOKEN_URL,
                data={
                    "grant_type": "authorization_code",
                    "client_id": client_id_to_use,
                    "client_secret": client_secret_to_use,
                    "redirect_uri": settings.SALESFORCE_REDIRECT_URI,
                    "code": code,
                },
            )
            resp.raise_for_status()
            return resp.json()

    @staticmethod
    async def refresh_access_token(creds: dict) -> dict:
        """Refresh expired access token."""
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                SF_TOKEN_URL,
                data={
                    "grant_type": "refresh_token",
                    "client_id": settings.SALESFORCE_CLIENT_ID,
                    "client_secret": settings.SALESFORCE_CLIENT_SECRET,
                    "refresh_token": creds["refresh_token"],
                },
            )
            resp.raise_for_status()
            return resp.json()

    @staticmethod
    async def _get_valid_token_and_url(creds: dict) -> tuple[str, str]:
        """Return (access_token, instance_url), refreshing if needed."""
        try:
            data = await SalesforceCRMService.refresh_access_token(creds)
            return data["access_token"], data.get("instance_url", creds.get("instance_url", ""))
        except Exception:
            return creds.get("access_token", ""), creds.get("instance_url", "")

    # ── CRM operations ───────────────────────────────────────────────

    @staticmethod
    async def get_leads(creds_encrypted: str, limit: int = 50, offset: int = 0) -> dict:
        """Query leads from Salesforce using SOQL."""
        creds = decrypt_data(creds_encrypted)
        token, instance_url = await SalesforceCRMService._get_valid_token_and_url(creds)

        soql = (
            f"SELECT Id, Name, Phone, Email, Company, Title, Status, Description "
            f"FROM Lead ORDER BY CreatedDate DESC LIMIT {limit} OFFSET {offset}"
        )

        async with httpx.AsyncClient() as client:
            resp = await client.get(
                f"{instance_url}/services/data/v59.0/query",
                headers={"Authorization": f"Bearer {token}"},
                params={"q": soql},
            )
            resp.raise_for_status()
            return resp.json()

    @staticmethod
    async def push_lead(creds_encrypted: str, lead_data: dict) -> dict:
        """Create a Lead in Salesforce."""
        creds = decrypt_data(creds_encrypted)
        token, instance_url = await SalesforceCRMService._get_valid_token_and_url(creds)

        payload = {
            "LastName": lead_data.get("name", "Unknown"),
            "Phone": lead_data.get("phone", ""),
            "Email": lead_data.get("email", ""),
            "Company": lead_data.get("company", "") or "Unknown",
            "Title": lead_data.get("title", ""),
            "Description": lead_data.get("notes", ""),
        }

        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{instance_url}/services/data/v59.0/sobjects/Lead",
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
        lead_sf_id: str,
        call_data: dict,
    ) -> dict:
        """Create a Task (call log) linked to a Lead in Salesforce."""
        creds = decrypt_data(creds_encrypted)
        token, instance_url = await SalesforceCRMService._get_valid_token_and_url(creds)

        description = (
            f"AI Call Outcome\n"
            f"Status: {call_data.get('status', 'unknown')}\n"
            f"Duration: {call_data.get('duration', 0)}s\n"
            f"Interest Level: {call_data.get('interest_level', 'N/A')}\n"
            f"Summary: {call_data.get('summary', '')}\n"
            f"Meeting Time: {call_data.get('meeting_time', 'None')}"
        )

        payload = {
            "Subject": "AI Calling Agent - Call Summary",
            "Description": description,
            "WhoId": lead_sf_id,
            "Status": "Completed",
            "Priority": "Normal",
            "TaskSubtype": "Call",
            "CallDurationInSeconds": call_data.get("duration", 0),
            "ActivityDate": datetime.utcnow().strftime("%Y-%m-%d"),
        }

        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{instance_url}/services/data/v59.0/sobjects/Task",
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
            result = await SalesforceCRMService.get_leads(creds_encrypted, limit=1)
            return "records" in result
        except Exception as e:
            logger.warning(f"Salesforce connection test failed: {e}")
            return False
