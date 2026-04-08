"""Admin email & notification monitoring."""
import logging
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.admin_user import AdminUser
from app.models.tenant import Tenant
from app.utils.admin_auth import require_permission

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/stats")
def email_stats(
    admin: AdminUser = Depends(require_permission("system")),
    db: Session = Depends(get_db),
):
    tenants = db.query(Tenant).filter(Tenant.is_active == True).order_by(Tenant.name).all()
    result = []
    for t in tenants:
        provider = t.email_provider or "none"
        configured = bool(t.email_provider and t.sending_email)
        result.append({
            "tenant_id": str(t.id),
            "tenant_name": t.name,
            "email_provider": provider,
            "sending_email": t.sending_email,
            "is_configured": configured,
            "has_gmail": bool(t.google_credentials_encrypted),
            "has_smtp": bool(t.smtp_host),
            "has_sendgrid": bool(t.sendgrid_api_key_encrypted),
            "has_brevo": bool(t.brevo_api_key_encrypted),
        })
    return result
