"""Load Google OAuth credentials for a tenant and persist refreshed access tokens."""
from __future__ import annotations

import logging
from typing import Optional

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from sqlalchemy.orm import Session

from app.models.tenant import Tenant
from app.utils.encryption import decrypt_data, encrypt_data

logger = logging.getLogger(__name__)


def get_google_credentials(tenant: Tenant, db: Session) -> Optional[Credentials]:
    if not tenant or not tenant.google_credentials_encrypted:
        return None

    creds_data = decrypt_data(tenant.google_credentials_encrypted)
    creds = Credentials(
        token=creds_data.get("token"),
        refresh_token=creds_data.get("refresh_token"),
        token_uri=creds_data.get("token_uri", "https://oauth2.googleapis.com/token"),
        client_id=creds_data.get("client_id"),
        client_secret=creds_data.get("client_secret"),
        scopes=creds_data.get("scopes"),
    )

    if creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
            creds_data["token"] = creds.token
            if creds.refresh_token:
                creds_data["refresh_token"] = creds.refresh_token
            tenant.google_credentials_encrypted = encrypt_data(creds_data)
            db.commit()
            logger.info("Refreshed Google OAuth token for tenant %s", tenant.id)
        except Exception as e:
            logger.error("Google token refresh failed for tenant %s: %s", tenant.id, e)
            raise

    return creds


def get_google_credentials_by_tenant_id(tenant_id: str, db: Session) -> Optional[Credentials]:
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        return None
    return get_google_credentials(tenant, db)
