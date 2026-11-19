"""
Google OAuth2 and integration configuration endpoints.
"""
import logging
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models.tenant import Tenant
from app.models.user import User
from app.utils.auth_utils import get_current_user
from app.utils.tenant_context import get_current_tenant_id
from app.utils.encryption import encrypt_data, decrypt_data

settings = get_settings()
logger = logging.getLogger(__name__)
router = APIRouter()
oauth_callback_router = APIRouter()


def _decode_jwt_payload(id_token: str) -> dict:
    import base64
    import json

    parts = id_token.split(".")
    if len(parts) < 2:
        return {}
    payload = parts[1]
    payload += "=" * (-len(payload) % 4)
    return json.loads(base64.urlsafe_b64decode(payload))


def _enrich_google_creds_identity(creds_data: dict, credentials) -> None:
    """Store connected Google display name + email inside encrypted creds blob."""
    email = None
    name = None
    id_token = getattr(credentials, "id_token", None)
    if id_token:
        try:
            payload = _decode_jwt_payload(id_token)
            email = payload.get("email")
            name = payload.get("name")
        except Exception as e:
            logger.debug("Could not decode Google id_token: %s", e)
    if not email and getattr(credentials, "token", None):
        try:
            import httpx

            resp = httpx.get(
                "https://www.googleapis.com/oauth2/v2/userinfo",
                headers={"Authorization": f"Bearer {credentials.token}"},
                timeout=10,
            )
            if resp.status_code == 200:
                data = resp.json()
                email = data.get("email")
                name = name or data.get("name")
        except Exception as e:
            logger.debug("Google userinfo lookup skipped: %s", e)
    if email:
        creds_data["connected_email"] = email
    if name:
        creds_data["connected_name"] = name


def _google_connected_account(tenant: Tenant | None, db: Session) -> tuple[str | None, str | None]:
    """Return (display_name, email) for the tenant's connected Google account."""
    if not tenant or not tenant.google_credentials_encrypted:
        return None, None

    creds_data = decrypt_data(tenant.google_credentials_encrypted)
    email = creds_data.get("connected_email")
    name = creds_data.get("connected_name")
    if email:
        return name, email

    return None, None


@router.get("/google/auth-url")
def get_google_auth_url(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get the Google OAuth2 authorization URL."""
    from google_auth_oauthlib.flow import Flow

    # Get tenant-specific OAuth credentials if available, otherwise use global platform credentials
    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    client_id = tenant.google_client_id if tenant and tenant.google_client_id else settings.GOOGLE_CLIENT_ID
    client_secret = (
        decrypt_data(tenant.google_client_secret_encrypted)
        if tenant and tenant.google_client_secret_encrypted
        else settings.GOOGLE_CLIENT_SECRET
    )

    if not client_id or not client_secret:
        raise HTTPException(
            status_code=400,
            detail="Google OAuth not configured. Please contact support to enable Google integration.",
        )

    scopes = [
        "openid",
        "https://www.googleapis.com/auth/userinfo.email",
        "https://www.googleapis.com/auth/userinfo.profile",
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/calendar",
        "https://www.googleapis.com/auth/gmail.send",
    ]

    flow = Flow.from_client_config(
        {
            "web": {
                "client_id": client_id,
                "client_secret": client_secret,
                "redirect_uris": [settings.GOOGLE_REDIRECT_URI],
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
            }
        },
        scopes=scopes,
    )
    flow.redirect_uri = settings.GOOGLE_REDIRECT_URI

    authorization_url, state = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        prompt="consent",
        state=str(current_user.tenant_id),
    )

    return {"auth_url": authorization_url}


@oauth_callback_router.get("/google/callback")
def google_oauth_callback(
    code: str = Query(...),
    state: str = Query(""),
    db: Session = Depends(get_db),
):
    """Handle Google OAuth2 callback."""
    from google_auth_oauthlib.flow import Flow

    # Get tenant-specific OAuth credentials if available, otherwise use global
    tenant_id = state
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    client_id = tenant.google_client_id if tenant.google_client_id else settings.GOOGLE_CLIENT_ID
    client_secret = (
        decrypt_data(tenant.google_client_secret_encrypted)
        if tenant.google_client_secret_encrypted
        else settings.GOOGLE_CLIENT_SECRET
    )

    if not client_id or not client_secret:
        raise HTTPException(
            status_code=400,
            detail="Google OAuth not configured. Please provide Client ID and Secret in Settings.",
        )

    scopes = [
        "openid",
        "https://www.googleapis.com/auth/userinfo.email",
        "https://www.googleapis.com/auth/userinfo.profile",
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/calendar",
        "https://www.googleapis.com/auth/gmail.send",
    ]

    flow = Flow.from_client_config(
        {
            "web": {
                "client_id": client_id,
                "client_secret": client_secret,
                "redirect_uris": [settings.GOOGLE_REDIRECT_URI],
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
            }
        },
        scopes=scopes,
    )
    flow.redirect_uri = settings.GOOGLE_REDIRECT_URI

    flow.fetch_token(code=code)
    credentials = flow.credentials

    # Store encrypted credentials
    creds_data = {
        "token": credentials.token,
        "refresh_token": credentials.refresh_token,
        "token_uri": credentials.token_uri,
        "client_id": credentials.client_id,
        "client_secret": credentials.client_secret,
        "scopes": list(credentials.scopes) if credentials.scopes else [],
    }
    _enrich_google_creds_identity(creds_data, credentials)
    tenant.google_credentials_encrypted = encrypt_data(creds_data)
    db.commit()

    # Redirect to frontend with success
    return RedirectResponse(url=f"{settings.FRONTEND_URL}/app/integrations?google=connected")


@router.get("/google/status")
def get_google_integration_status(
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Check if Google integration is configured."""
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    is_connected = tenant and tenant.google_credentials_encrypted is not None
    has_custom_oauth = tenant and tenant.google_client_id is not None
    account_name, account_email = _google_connected_account(tenant, db) if is_connected else (None, None)

    return {
        "connected": is_connected,
        "has_custom_oauth": has_custom_oauth,
        "sheet_id": tenant.google_sheet_id if tenant else None,
        "sheet_name": tenant.google_sheet_name if tenant else None,
        "account_name": account_name,
        "account_email": account_email,
    }


@router.post("/google/disconnect")
def disconnect_google(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Disconnect Google integration."""
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Only admins can manage integrations")

    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    if tenant:
        tenant.google_credentials_encrypted = None
        db.commit()

    return {"message": "Google integration disconnected"}


@router.post("/google/sync-sheet", response_model=dict)
async def sync_leads_from_google_sheet(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Sync/import leads from Google Sheets into the system."""
    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    if not tenant or not tenant.google_credentials_encrypted:
        raise HTTPException(status_code=400, detail="Google Sheets is not connected")
    
    if not tenant.google_sheet_id:
        raise HTTPException(status_code=400, detail="Google Sheet ID not configured. Please set it in Settings.")
    
    try:
        from app.services.google_sheets import GoogleSheetsService
        service = GoogleSheetsService()
        imported_count = await service.sync_leads_from_sheet(str(tenant.id), db)

        if imported_count > 0:
            try:
                from app.services.usage_service import UsageService
                UsageService(db).increment_feature_usage_json(current_user.tenant_id, "google_sheets", imported_count)
            except Exception as _ue:
                logger.warning("google_sheets sync: failed to increment usage: %s", _ue)

        return {
            "message": f"Successfully imported {imported_count} leads from Google Sheets",
            "imported": imported_count,
        }
    except Exception as e:
        logger.error(f"Failed to sync from Google Sheets: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to sync from Google Sheets: {str(e)}")
