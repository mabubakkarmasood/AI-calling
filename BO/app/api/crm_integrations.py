"""
API endpoints for CRM integrations: Zoho, Salesforce, HubSpot, Brevo, Apollo.
Each CRM has: auth-url / callback / status / disconnect / sync-leads / push-lead.
Also includes integration analytics endpoints.
"""
import logging
from uuid import UUID

logger = logging.getLogger(__name__)


def _inc(db, tenant_id, key: str, delta: int = 1) -> None:
    """Silently increment a JSON usage counter; never raises."""
    try:
        from app.services.usage_service import UsageService
        UsageService(db).increment_feature_usage_json(tenant_id, key, delta)
    except Exception as _e:
        logger.warning("crm usage increment (%s): %s", key, _e)
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy import func, case, cast, Date, or_
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models.tenant import Tenant
from app.models.user import User
from app.models.lead import Lead
from app.models.call import Call
from app.models.integration_activity import IntegrationActivity
from app.utils.auth_utils import get_current_user
from app.utils.tenant_context import get_current_tenant_id
from app.utils.encryption import encrypt_data, decrypt_data

from app.services.crm.zoho import ZohoCRMService
from app.services.crm.salesforce import SalesforceCRMService
from app.services.crm.hubspot import HubSpotCRMService
from app.services.crm.brevo import BrevoCRMService
from app.services.crm.apollo import ApolloCRMService

settings = get_settings()
router = APIRouter()
# OAuth provider redirects here without a Bearer token — must not use require_main_app_access.
oauth_callback_router = APIRouter()


# ── Pydantic models ──────────────────────────────────────────────────

class ApiKeyConnectRequest(BaseModel):
    api_key: str


class PushLeadRequest(BaseModel):
    name: str
    phone: str = ""
    email: str = ""
    company: str = ""
    title: str = ""
    notes: str = ""


# ══════════════════════════════════════════════════════════════════════
#  ZOHO CRM
# ══════════════════════════════════════════════════════════════════════

@router.get("/zoho/auth-url")
def zoho_auth_url(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get the Zoho CRM OAuth2 authorization URL."""
    # Get tenant-specific OAuth credentials if available, otherwise use global
    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    client_id = tenant.zoho_client_id if tenant and tenant.zoho_client_id else settings.ZOHO_CLIENT_ID
    
    if not client_id:
        raise HTTPException(
            status_code=400,
            detail="Zoho CRM is not configured. Please contact support to enable Zoho integration.",
        )
    
    url = ZohoCRMService.get_auth_url(str(current_user.tenant_id), client_id=client_id)
    return {"auth_url": url}


@oauth_callback_router.get("/zoho/callback")
async def zoho_callback(
    code: str = Query(...),
    state: str = Query(""),
    db: Session = Depends(get_db),
):
    """Handle Zoho OAuth2 callback."""
    token_data = await ZohoCRMService.exchange_code(code)
    tenant = db.query(Tenant).filter(Tenant.id == state).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    creds = {
        "access_token": token_data.get("access_token"),
        "refresh_token": token_data.get("refresh_token"),
        "api_domain": token_data.get("api_domain", "https://www.zohoapis.com"),
        "token_type": token_data.get("token_type", "Zoho-oauthtoken"),
    }
    tenant.zoho_credentials_encrypted = encrypt_data(creds)
    db.commit()
    return RedirectResponse(url=f"{settings.FRONTEND_URL}/app/integrations?zoho=connected")


@router.get("/zoho/status")
def zoho_status(
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    is_connected = tenant is not None and tenant.zoho_credentials_encrypted is not None
    has_custom_oauth = tenant is not None and tenant.zoho_client_id is not None
    return {
        "connected": is_connected,
        "has_custom_oauth": has_custom_oauth,
    }


@router.post("/zoho/disconnect")
def zoho_disconnect(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Only admins can manage integrations")
    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    if tenant:
        tenant.zoho_credentials_encrypted = None
        db.commit()
    return {"message": "Zoho CRM disconnected"}


@router.get("/zoho/leads")
async def zoho_get_leads(
    page: int = 1,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant or not tenant.zoho_credentials_encrypted:
        raise HTTPException(status_code=400, detail="Zoho CRM not connected")
    try:
        return await ZohoCRMService.get_leads(tenant.zoho_credentials_encrypted, page=page)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Zoho API error: {str(e)}")


@router.post("/zoho/push-lead")
async def zoho_push_lead(
    data: PushLeadRequest,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant or not tenant.zoho_credentials_encrypted:
        raise HTTPException(status_code=400, detail="Zoho CRM not connected")
    try:
        result = await ZohoCRMService.push_lead(tenant.zoho_credentials_encrypted, data.model_dump())
        _inc(db, tenant_id, "crm_zoho")
        return result
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Zoho API error: {str(e)}")


# ══════════════════════════════════════════════════════════════════════
#  SALESFORCE
# ══════════════════════════════════════════════════════════════════════

@router.get("/salesforce/auth-url")
def salesforce_auth_url(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get the Salesforce OAuth2 authorization URL."""
    # Get tenant-specific OAuth credentials if available, otherwise use global
    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    client_id = tenant.salesforce_client_id if tenant and tenant.salesforce_client_id else settings.SALESFORCE_CLIENT_ID
    
    if not client_id:
        raise HTTPException(
            status_code=400,
            detail="Salesforce is not configured. Please provide Client ID and Secret in Settings, or contact support.",
        )
    
    url = SalesforceCRMService.get_auth_url(str(current_user.tenant_id), client_id=client_id)
    return {"auth_url": url}


@oauth_callback_router.get("/salesforce/callback")
async def salesforce_callback(
    code: str = Query(...),
    state: str = Query(""),
    db: Session = Depends(get_db),
):
    """Handle Salesforce OAuth2 callback."""
    tenant = db.query(Tenant).filter(Tenant.id == state).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    
    # Get tenant-specific OAuth credentials if available, otherwise use global
    client_id = tenant.salesforce_client_id if tenant.salesforce_client_id else settings.SALESFORCE_CLIENT_ID
    client_secret = (
        decrypt_data(tenant.salesforce_client_secret_encrypted)
        if tenant.salesforce_client_secret_encrypted
        else settings.SALESFORCE_CLIENT_SECRET
    )
    
    if not client_id or not client_secret:
        raise HTTPException(
            status_code=400,
            detail="Salesforce is not configured. Please provide Client ID and Secret in Settings.",
        )
    
    token_data = await SalesforceCRMService.exchange_code(code, client_id=client_id, client_secret=client_secret)

    creds = {
        "access_token": token_data.get("access_token"),
        "refresh_token": token_data.get("refresh_token"),
        "instance_url": token_data.get("instance_url"),
        "id": token_data.get("id"),
        "token_type": token_data.get("token_type", "Bearer"),
    }
    tenant.salesforce_credentials_encrypted = encrypt_data(creds)
    db.commit()
    return RedirectResponse(url=f"{settings.FRONTEND_URL}/app/integrations?salesforce=connected")


@router.get("/salesforce/status")
def salesforce_status(
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    is_connected = tenant is not None and tenant.salesforce_credentials_encrypted is not None
    has_custom_oauth = tenant is not None and tenant.salesforce_client_id is not None
    return {
        "connected": is_connected,
        "has_custom_oauth": has_custom_oauth,
    }


@router.post("/salesforce/disconnect")
def salesforce_disconnect(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Only admins can manage integrations")
    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    if tenant:
        tenant.salesforce_credentials_encrypted = None
        db.commit()
    return {"message": "Salesforce disconnected"}


@router.get("/salesforce/leads")
async def salesforce_get_leads(
    limit: int = 50,
    offset: int = 0,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant or not tenant.salesforce_credentials_encrypted:
        raise HTTPException(status_code=400, detail="Salesforce not connected")
    try:
        return await SalesforceCRMService.get_leads(tenant.salesforce_credentials_encrypted, limit, offset)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Salesforce API error: {str(e)}")


@router.post("/salesforce/push-lead")
async def salesforce_push_lead(
    data: PushLeadRequest,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant or not tenant.salesforce_credentials_encrypted:
        raise HTTPException(status_code=400, detail="Salesforce not connected")
    try:
        result = await SalesforceCRMService.push_lead(tenant.salesforce_credentials_encrypted, data.model_dump())
        _inc(db, tenant_id, "crm_salesforce")
        return result
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Salesforce API error: {str(e)}")


# ══════════════════════════════════════════════════════════════════════
#  HUBSPOT
# ══════════════════════════════════════════════════════════════════════

@router.get("/hubspot/auth-url")
def hubspot_auth_url(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get the HubSpot OAuth2 authorization URL."""
    # Get tenant-specific OAuth credentials if available, otherwise use global
    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    client_id = tenant.hubspot_client_id if tenant and tenant.hubspot_client_id else settings.HUBSPOT_CLIENT_ID
    
    if not client_id:
        raise HTTPException(
            status_code=400,
            detail="HubSpot is not configured. Please contact support to enable HubSpot integration.",
        )
    
    url = HubSpotCRMService.get_auth_url(str(current_user.tenant_id), client_id=client_id)
    return {"auth_url": url}


@oauth_callback_router.get("/hubspot/callback")
async def hubspot_callback(
    code: str = Query(...),
    state: str = Query(""),
    db: Session = Depends(get_db),
):
    """Handle HubSpot OAuth2 callback."""
    tenant = db.query(Tenant).filter(Tenant.id == state).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    
    # Get tenant-specific OAuth credentials if available, otherwise use global
    client_id = tenant.hubspot_client_id if tenant.hubspot_client_id else settings.HUBSPOT_CLIENT_ID
    client_secret = (
        decrypt_data(tenant.hubspot_client_secret_encrypted)
        if tenant.hubspot_client_secret_encrypted
        else settings.HUBSPOT_CLIENT_SECRET
    )
    
    if not client_id or not client_secret:
        raise HTTPException(
            status_code=400,
            detail="HubSpot is not configured. Please provide Client ID and Secret in Settings.",
        )
    
    token_data = await HubSpotCRMService.exchange_code(code, client_id=client_id, client_secret=client_secret)

    creds = {
        "access_token": token_data.get("access_token"),
        "refresh_token": token_data.get("refresh_token"),
        "expires_in": token_data.get("expires_in"),
        "token_type": token_data.get("token_type", "bearer"),
    }
    tenant.hubspot_credentials_encrypted = encrypt_data(creds)
    db.commit()
    return RedirectResponse(url=f"{settings.FRONTEND_URL}/app/integrations?hubspot=connected")


@router.get("/hubspot/status")
def hubspot_status(
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    is_connected = tenant is not None and tenant.hubspot_credentials_encrypted is not None
    has_custom_oauth = tenant is not None and tenant.hubspot_client_id is not None
    return {
        "connected": is_connected,
        "has_custom_oauth": has_custom_oauth,
    }


@router.post("/hubspot/disconnect")
def hubspot_disconnect(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Only admins can manage integrations")
    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    if tenant:
        tenant.hubspot_credentials_encrypted = None
        db.commit()
    return {"message": "HubSpot disconnected"}


@router.get("/hubspot/contacts")
async def hubspot_get_contacts(
    limit: int = 50,
    after: str = "",
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant or not tenant.hubspot_credentials_encrypted:
        raise HTTPException(status_code=400, detail="HubSpot not connected")
    try:
        return await HubSpotCRMService.get_contacts(tenant.hubspot_credentials_encrypted, limit, after)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"HubSpot API error: {str(e)}")


@router.post("/hubspot/push-contact")
async def hubspot_push_contact(
    data: PushLeadRequest,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant or not tenant.hubspot_credentials_encrypted:
        raise HTTPException(status_code=400, detail="HubSpot not connected")
    try:
        result = await HubSpotCRMService.push_contact(tenant.hubspot_credentials_encrypted, data.model_dump())
        _inc(db, tenant_id, "crm_hubspot")
        return result
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"HubSpot API error: {str(e)}")


# ══════════════════════════════════════════════════════════════════════
#  BREVO (API Key, no OAuth)
# ══════════════════════════════════════════════════════════════════════

@router.post("/brevo/connect")
def brevo_connect(
    data: ApiKeyConnectRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Store the Brevo API key (encrypted) for this tenant."""
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Only admins can manage integrations")
    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    tenant.brevo_api_key_encrypted = encrypt_data({"api_key": data.api_key})
    db.commit()
    return {"message": "Brevo connected successfully"}


@router.get("/brevo/status")
def brevo_status(
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    return {"connected": tenant is not None and tenant.brevo_api_key_encrypted is not None}


@router.post("/brevo/disconnect")
def brevo_disconnect(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Only admins can manage integrations")
    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    if tenant:
        tenant.brevo_api_key_encrypted = None
        db.commit()
    return {"message": "Brevo disconnected"}


@router.post("/brevo/test")
async def brevo_test_connection(
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Test the stored Brevo API key."""
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant or not tenant.brevo_api_key_encrypted:
        raise HTTPException(status_code=400, detail="Brevo not connected")
    ok = await BrevoCRMService.test_connection(tenant.brevo_api_key_encrypted)
    return {"connected": ok}


@router.get("/brevo/contacts")
async def brevo_get_contacts(
    limit: int = 50,
    offset: int = 0,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant or not tenant.brevo_api_key_encrypted:
        raise HTTPException(status_code=400, detail="Brevo not connected")
    try:
        return await BrevoCRMService.get_contacts(tenant.brevo_api_key_encrypted, limit, offset)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Brevo API error: {str(e)}")


@router.post("/brevo/push-contact")
async def brevo_push_contact(
    data: PushLeadRequest,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant or not tenant.brevo_api_key_encrypted:
        raise HTTPException(status_code=400, detail="Brevo not connected")
    try:
        result = await BrevoCRMService.push_contact(tenant.brevo_api_key_encrypted, data.model_dump())
        _inc(db, tenant_id, "crm_brevo")
        return result
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Brevo API error: {str(e)}")


# ══════════════════════════════════════════════════════════════════════
#  APOLLO.IO (API Key, no OAuth)
# ══════════════════════════════════════════════════════════════════════

@router.post("/apollo/connect")
def apollo_connect(
    data: ApiKeyConnectRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Store the Apollo.io API key (encrypted) for this tenant."""
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Only admins can manage integrations")
    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    tenant.apollo_api_key_encrypted = encrypt_data({"api_key": data.api_key})
    db.commit()
    return {"message": "Apollo.io connected successfully"}


@router.get("/apollo/status")
def apollo_status(
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    return {"connected": tenant is not None and tenant.apollo_api_key_encrypted is not None}


@router.post("/apollo/disconnect")
def apollo_disconnect(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Only admins can manage integrations")
    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    if tenant:
        tenant.apollo_api_key_encrypted = None
        db.commit()
    return {"message": "Apollo.io disconnected"}


@router.post("/apollo/test")
async def apollo_test_connection(
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Test the stored Apollo.io API key."""
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant or not tenant.apollo_api_key_encrypted:
        raise HTTPException(status_code=400, detail="Apollo.io not connected")
    ok = await ApolloCRMService.test_connection(tenant.apollo_api_key_encrypted)
    return {"connected": ok}


@router.get("/apollo/contacts")
async def apollo_get_contacts(
    page: int = 1,
    per_page: int = 50,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant or not tenant.apollo_api_key_encrypted:
        raise HTTPException(status_code=400, detail="Apollo.io not connected")
    try:
        return await ApolloCRMService.get_contacts(tenant.apollo_api_key_encrypted, page, per_page)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Apollo API error: {str(e)}")


@router.post("/apollo/push-contact")
async def apollo_push_contact(
    data: PushLeadRequest,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant or not tenant.apollo_api_key_encrypted:
        raise HTTPException(status_code=400, detail="Apollo.io not connected")
    try:
        result = await ApolloCRMService.push_contact(tenant.apollo_api_key_encrypted, data.model_dump())
        _inc(db, tenant_id, "crm_apollo")
        return result
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Apollo API error: {str(e)}")


@router.post("/apollo/enrich")
async def apollo_enrich_person(
    email: str = Query(...),
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Enrich a person's data using Apollo's enrichment API."""
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant or not tenant.apollo_api_key_encrypted:
        raise HTTPException(status_code=400, detail="Apollo.io not connected")
    try:
        result = await ApolloCRMService.enrich_person(tenant.apollo_api_key_encrypted, email)
        _inc(db, tenant_id, "crm_apollo")
        return result
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Apollo API error: {str(e)}")


# ══════════════════════════════════════════════════════════════════════
#  UNIFIED STATUS (all CRMs at once)
# ══════════════════════════════════════════════════════════════════════

@router.get("/status")
def all_crm_status(
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Return connection status for every CRM integration."""
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    return {
        "zoho": {"connected": tenant.zoho_credentials_encrypted is not None},
        "salesforce": {"connected": tenant.salesforce_credentials_encrypted is not None},
        "hubspot": {"connected": tenant.hubspot_credentials_encrypted is not None},
        "brevo": {"connected": tenant.brevo_api_key_encrypted is not None},
        "apollo": {"connected": tenant.apollo_api_key_encrypted is not None},
    }


# ══════════════════════════════════════════════════════════════════════
#  INTEGRATION ANALYTICS
# ══════════════════════════════════════════════════════════════════════

@router.get("/analytics/summary")
def integration_analytics_summary(
    days: int = Query(30, ge=1, le=365),
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """
    Return integration analytics: total events, records processed,
    success/fail counts -- grouped by integration.
    """
    since = datetime.utcnow() - timedelta(days=days)

    rows = (
        db.query(
            IntegrationActivity.integration,
            func.count(IntegrationActivity.id).label("total_events"),
            func.sum(IntegrationActivity.record_count).label("total_records"),
            func.sum(case((IntegrationActivity.status == "success", 1), else_=0)).label("success_count"),
            func.sum(case((IntegrationActivity.status == "failed", 1), else_=0)).label("failed_count"),
        )
        .filter(
            IntegrationActivity.tenant_id == tenant_id,
            IntegrationActivity.created_at >= since,
        )
        .group_by(IntegrationActivity.integration)
        .all()
    )

    result = {}
    for row in rows:
        result[row.integration] = {
            "total_events": row.total_events or 0,
            "total_records": int(row.total_records or 0),
            "success_count": int(row.success_count or 0),
            "failed_count": int(row.failed_count or 0),
        }

    # Fallback: when no IntegrationActivity, derive from leads.integration_source
    if not result:
        lead_rows = (
            db.query(Lead.integration_source, func.count(Lead.id).label("total_records"))
            .filter(
                Lead.tenant_id == tenant_id,
                Lead.integration_source.isnot(None),
                Lead.integration_source != "",
            )
            .group_by(Lead.integration_source)
            .all()
        )
        for row in lead_rows:
            src = row.integration_source or "manual"
            result[src] = {
                "total_events": int(row.total_records or 0),
                "total_records": int(row.total_records or 0),
                "success_count": int(row.total_records or 0),
                "failed_count": 0,
            }
        # Include manual leads (no integration_source)
        manual_count = db.query(func.count(Lead.id)).filter(
            Lead.tenant_id == tenant_id,
            or_(Lead.integration_source.is_(None), Lead.integration_source == ""),
        ).scalar() or 0
        if manual_count > 0:
            result["manual"] = {
                "total_events": manual_count,
                "total_records": manual_count,
                "success_count": manual_count,
                "failed_count": 0,
            }

    return result


@router.get("/analytics/daily")
def integration_analytics_daily(
    days: int = Query(14, ge=1, le=90),
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """
    Return daily event counts per integration for the last N days.
    Used for the time-series chart on the dashboard.
    """
    since = datetime.utcnow() - timedelta(days=days)

    rows = (
        db.query(
            cast(IntegrationActivity.created_at, Date).label("day"),
            IntegrationActivity.integration,
            func.sum(IntegrationActivity.record_count).label("records"),
        )
        .filter(
            IntegrationActivity.tenant_id == tenant_id,
            IntegrationActivity.created_at >= since,
        )
        .group_by("day", IntegrationActivity.integration)
        .order_by("day")
        .all()
    )

    # Build a dict: { "2026-02-01": { "zoho": 5, "salesforce": 3, ... }, ... }
    daily: dict[str, dict[str, int]] = {}
    for row in rows:
        day_str = row.day.isoformat() if row.day else ""
        if day_str not in daily:
            daily[day_str] = {}
        daily[day_str][row.integration] = int(row.records or 0)

    # Fallback: derive from leads by created_at and integration_source
    if not daily:
        lead_rows = (
            db.query(cast(Lead.created_at, Date).label("day"), Lead.integration_source, func.count(Lead.id).label("records"))
            .filter(
                Lead.tenant_id == tenant_id,
                Lead.created_at >= since,
            )
            .group_by(cast(Lead.created_at, Date), Lead.integration_source)
            .order_by("day")
            .all()
        )
        for row in lead_rows:
            day_str = row.day.isoformat() if row.day else ""
            if day_str not in daily:
                daily[day_str] = {}
            src = row.integration_source or "manual"
            daily[day_str][src] = daily[day_str].get(src, 0) + int(row.records or 0)

    return daily


@router.get("/analytics/by-action")
def integration_analytics_by_action(
    days: int = Query(30, ge=1, le=365),
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """
    Return event counts grouped by action type (lead_pushed, call_logged, etc.).
    Used for the action-breakdown pie/donut chart.
    """
    since = datetime.utcnow() - timedelta(days=days)

    rows = (
        db.query(
            IntegrationActivity.action,
            func.count(IntegrationActivity.id).label("count"),
            func.sum(IntegrationActivity.record_count).label("records"),
        )
        .filter(
            IntegrationActivity.tenant_id == tenant_id,
            IntegrationActivity.created_at >= since,
        )
        .group_by(IntegrationActivity.action)
        .all()
    )

    actions_result = [
        {"action": row.action, "count": row.count or 0, "records": int(row.records or 0)}
        for row in rows
    ]

    # Fallback: when no IntegrationActivity, derive from calls and leads
    if not actions_result:
        call_count = db.query(func.count(Call.id)).filter(
            Call.tenant_id == tenant_id,
            Call.created_at >= since,
        ).scalar() or 0
        lead_count = db.query(func.count(Lead.id)).filter(
            Lead.tenant_id == tenant_id,
            Lead.created_at >= since,
        ).scalar() or 0
        if call_count > 0:
            actions_result.append({"action": "call_logged", "count": call_count, "records": call_count})
        if lead_count > 0:
            actions_result.append({"action": "lead_synced", "count": lead_count, "records": lead_count})

    return actions_result
