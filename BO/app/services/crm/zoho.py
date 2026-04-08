"""
Zoho CRM integration service.
Handles OAuth2 flow, lead sync (push/pull), and call outcome logging.
"""
import logging
from datetime import datetime
from typing import Optional

import httpx

from app.config import get_settings
from app.utils.encryption import encrypt_data, decrypt_data

logger = logging.getLogger(__name__)
settings = get_settings()

ZOHO_AUTH_URL = "https://accounts.zoho.com/oauth/v2/auth"
ZOHO_TOKEN_URL = "https://accounts.zoho.com/oauth/v2/token"
# Default API base - will be overridden by api_domain from stored credentials
ZOHO_API_BASE_DEFAULT = "https://www.zohoapis.com/crm/v5"


class ZohoCRMService:
    """Service for interacting with Zoho CRM API v5."""

    # ── OAuth helpers ────────────────────────────────────────────────

    @staticmethod
    def get_auth_url(tenant_id: str, client_id: Optional[str] = None) -> str:
        """Build the Zoho OAuth2 authorization URL.
        
        Args:
            tenant_id: Tenant ID for state parameter
            client_id: Optional tenant-specific Client ID. If None, uses global from settings.
        """
        scopes = "ZohoCRM.modules.leads.ALL,ZohoCRM.modules.contacts.ALL,ZohoCRM.modules.deals.ALL"
        client_id_to_use = client_id or settings.ZOHO_CLIENT_ID
        if not client_id_to_use:
            raise ValueError("Zoho Client ID not configured. Provide tenant-specific credentials or set ZOHO_CLIENT_ID in .env")
        
        params = {
            "scope": scopes,
            "client_id": client_id_to_use,
            "response_type": "code",
            "access_type": "offline",
            "redirect_uri": settings.ZOHO_REDIRECT_URI,
            "state": tenant_id,
            "prompt": "consent",
        }
        qs = "&".join(f"{k}={v}" for k, v in params.items())
        return f"{ZOHO_AUTH_URL}?{qs}"

    @staticmethod
    async def exchange_code(code: str) -> dict:
        """Exchange authorization code for access + refresh tokens."""
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                ZOHO_TOKEN_URL,
                data={
                    "grant_type": "authorization_code",
                    "client_id": settings.ZOHO_CLIENT_ID,
                    "client_secret": settings.ZOHO_CLIENT_SECRET,
                    "redirect_uri": settings.ZOHO_REDIRECT_URI,
                    "code": code,
                },
            )
            resp.raise_for_status()
            return resp.json()

    @staticmethod
    async def refresh_access_token(refresh_token: str, client_id: Optional[str] = None, client_secret: Optional[str] = None) -> dict:
        """Refresh expired access token.
        
        Args:
            refresh_token: Refresh token from stored credentials
            client_id: Optional tenant-specific Client ID. If None, uses global from settings.
            client_secret: Optional tenant-specific Client Secret. If None, uses global from settings.
        """
        client_id_to_use = client_id or settings.ZOHO_CLIENT_ID
        client_secret_to_use = client_secret or settings.ZOHO_CLIENT_SECRET
        
        if not client_id_to_use or not client_secret_to_use:
            raise ValueError("Zoho Client ID/Secret not configured for token refresh")
        
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                ZOHO_TOKEN_URL,
                data={
                    "grant_type": "refresh_token",
                    "client_id": client_id_to_use,
                    "client_secret": client_secret_to_use,
                    "refresh_token": refresh_token,
                },
            )
            
            if resp.status_code != 200:
                error_data = resp.text
                try:
                    error_json = resp.json()
                    error_msg = error_json.get("error_description", error_json.get("error", error_data))
                except:
                    error_msg = error_data
                logger.error(f"Zoho token refresh failed {resp.status_code}: {error_msg}")
                raise httpx.HTTPStatusError(
                    f"Token refresh failed: {error_msg}",
                    request=resp.request,
                    response=resp,
                )
            
            return resp.json()

    @staticmethod
    async def _get_valid_token(creds: dict) -> str:
        """Return a valid access token, refreshing if needed."""
        # Try to refresh the token first (Zoho tokens expire in 1 hour)
        refresh_token = creds.get("refresh_token")
        if refresh_token:
            try:
                data = await ZohoCRMService.refresh_access_token(refresh_token)
                new_token = data.get("access_token")
                if new_token:
                    # Update stored credentials with new token
                    creds["access_token"] = new_token
                    if "expires_in" in data:
                        creds["expires_in"] = data["expires_in"]
                    logger.info("Successfully refreshed Zoho access token")
                    return new_token
                else:
                    raise ValueError("Token refresh succeeded but no access_token in response")
            except httpx.HTTPStatusError as e:
                if e.response and e.response.status_code == 400:
                    error_msg = "Zoho token refresh failed - credentials may be invalid. Please reconnect Zoho."
                    logger.error(f"{error_msg} Error: {e}")
                    raise ValueError(error_msg)
                raise
            except Exception as e:
                logger.warning(f"Failed to refresh Zoho token: {e}")
                # Don't raise here - try existing token
        
        # Fallback to existing token if refresh fails
        existing_token = creds.get("access_token", "")
        if not existing_token:
            raise ValueError("No Zoho access token available. Please reconnect Zoho in the Integrations page.")
        
        logger.info("Using existing Zoho access token (refresh may have failed)")
        return existing_token

    # ── CRM operations ───────────────────────────────────────────────

    @staticmethod
    async def get_leads(creds_encrypted: str, page: int = 1, per_page: int = 50) -> dict:
        """Fetch leads from Zoho CRM."""
        creds = decrypt_data(creds_encrypted)
        token = await ZohoCRMService._get_valid_token(creds)

        if not token:
            raise ValueError("No valid Zoho access token available")

        # Use api_domain from stored credentials (supports different Zoho regions)
        api_domain = creds.get("api_domain", "https://www.zohoapis.com")
        api_base = f"{api_domain}/crm/v5"

        async with httpx.AsyncClient() as client:
            resp = await client.get(
                f"{api_base}/Leads",
                headers={
                    "Authorization": f"Zoho-oauthtoken {token}",
                },
                params={
                    "page": page,
                    "per_page": per_page,
                    "fields": "First_Name,Last_Name,Phone,Mobile,Email,Company,Designation,Title,Industry,Address",  # Required by Zoho API
                },
            )
            
            # 204 No Content = empty result (no leads in Zoho) - valid success
            if resp.status_code == 204:
                return {"data": []}
            # Check for errors in response
            if resp.status_code != 200:
                error_data = resp.text
                try:
                    error_json = resp.json()
                    error_msg = error_json.get("message", error_json.get("error", error_data))
                except:
                    error_msg = error_data
                logger.error(f"Zoho API error {resp.status_code}: {error_msg}")
                raise httpx.HTTPStatusError(
                    f"Zoho API returned {resp.status_code}: {error_msg}",
                    request=resp.request,
                    response=resp,
                )
            
            return resp.json()

    @staticmethod
    async def push_lead(creds_encrypted: str, lead_data: dict) -> dict:
        """Create or update a lead in Zoho CRM."""
        creds = decrypt_data(creds_encrypted)
        token = await ZohoCRMService._get_valid_token(creds)

        # Use api_domain from stored credentials
        api_domain = creds.get("api_domain", "https://www.zohoapis.com")
        api_base = f"{api_domain}/crm/v5"

        payload = {
            "data": [
                {
                    "Last_Name": lead_data.get("name", "Unknown"),
                    "Phone": lead_data.get("phone", ""),
                    "Email": lead_data.get("email", ""),
                    "Company": lead_data.get("company", ""),
                    "Title": lead_data.get("title", ""),
                    "Description": lead_data.get("notes", ""),
                }
            ]
        }

        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{api_base}/Leads",
                headers={
                    "Authorization": f"Zoho-oauthtoken {token}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
            resp.raise_for_status()
            return resp.json()

    @staticmethod
    async def push_call_outcome(
        creds_encrypted: str,
        lead_zoho_id: str,
        call_data: dict,
    ) -> dict:
        """Log a call outcome as a Note on the lead in Zoho CRM."""
        creds = decrypt_data(creds_encrypted)
        token = await ZohoCRMService._get_valid_token(creds)

        # Use api_domain from stored credentials
        api_domain = creds.get("api_domain", "https://www.zohoapis.com")
        api_base = f"{api_domain}/crm/v5"

        note_content = (
            f"AI Call Outcome\n"
            f"Status: {call_data.get('status', 'unknown')}\n"
            f"Duration: {call_data.get('duration', 0)}s\n"
            f"Interest Level: {call_data.get('interest_level', 'N/A')}\n"
            f"Summary: {call_data.get('summary', '')}\n"
            f"Meeting Time: {call_data.get('meeting_time', 'None')}\n"
            f"Date: {datetime.utcnow().isoformat()}"
        )

        payload = {
            "data": [
                {
                    "Note_Title": "AI Calling Agent - Call Summary",
                    "Note_Content": note_content,
                    "Parent_Id": lead_zoho_id,
                    "se_module": "Leads",
                }
            ]
        }

        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{api_base}/Notes",
                headers={
                    "Authorization": f"Zoho-oauthtoken {token}",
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
            result = await ZohoCRMService.get_leads(creds_encrypted, page=1, per_page=1)
            return "data" in result or "info" in result
        except Exception as e:
            logger.warning(f"Zoho connection test failed: {e}")
            return False
