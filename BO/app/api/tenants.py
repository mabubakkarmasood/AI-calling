import logging
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.tenant import Tenant
from app.models.user import User
from app.schemas.tenant import TenantResponse, TenantUpdate
from app.utils.auth_utils import get_current_user
from app.utils.tenant_context import get_current_tenant_id
from app.utils.encryption import encrypt_data

logger = logging.getLogger(__name__)
router = APIRouter()


def _tenant_to_response(tenant: Tenant) -> TenantResponse:
    base = TenantResponse.model_validate(tenant)
    return base.model_copy(
        update={
            "smtp_password_configured": bool(tenant.smtp_password_encrypted),
            "sendgrid_api_key_configured": bool(tenant.sendgrid_api_key_encrypted),
        }
    )


@router.get("/current", response_model=TenantResponse)
def get_current_tenant(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get the current tenant details."""
    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    return _tenant_to_response(tenant)


@router.put("/current", response_model=TenantResponse)
def update_current_tenant(
    update_data: TenantUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Update the current tenant."""
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Only admins can update tenant settings")

    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    update_dict = update_data.model_dump(exclude_unset=True)
    
    # Handle OAuth credentials and email secrets separately (encrypt)
    oauth_secrets = {
        "google_client_secret": "google_client_secret_encrypted",
        "zoho_client_secret": "zoho_client_secret_encrypted",
        "salesforce_client_secret": "salesforce_client_secret_encrypted",
        "hubspot_client_secret": "hubspot_client_secret_encrypted",
        "smtp_password": "smtp_password_encrypted",
        "sendgrid_api_key": "sendgrid_api_key_encrypted",
    }
    
    for secret_key, encrypted_field in oauth_secrets.items():
        if secret_key in update_dict:
            if update_dict[secret_key]:
                # Store as dict for decrypt compatibility
                val = update_dict[secret_key]
                enc_val = encrypt_data({"password": val} if secret_key == "smtp_password" else {"api_key": val})
                setattr(tenant, encrypted_field, enc_val)
            else:
                setattr(tenant, encrypted_field, None)
            del update_dict[secret_key]
    
    if "agent_voice_preset" in update_dict and update_dict["agent_voice_preset"] is not None:
        from app.services.agent_entitlements import tenant_may_use_preset

        preset = str(update_dict["agent_voice_preset"]).strip()
        if preset and not tenant_may_use_preset(tenant, preset, db):
            raise HTTPException(
                status_code=402,
                detail={
                    "error": "This AI agent voice is not included in your package.",
                    "feature": "agent_voice_preset",
                    "preset": preset,
                    "upgrade_url": "/billing",
                },
            )

    for key, value in update_dict.items():
        setattr(tenant, key, value)

    # Explicitly ensure company_description is persisted (fixes disappear-on-refresh)
    if "company_description" in update_dict:
        tenant.company_description = update_dict["company_description"]
        logger.debug(f"Tenant {tenant.id}: persisting company_description (len={len(str(update_dict['company_description'] or ''))})")

    db.commit()
    db.refresh(tenant)
    return _tenant_to_response(tenant)
