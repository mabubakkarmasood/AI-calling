"""
Gmail integration service.
Handles sending meeting confirmation emails and bulk email.
Uses the tenant's connected Google account from Integrations.
"""
import base64
import logging
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Optional
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from sqlalchemy.orm import Session

from app.models.tenant import Tenant
from app.models.call import Call
from app.models.lead import Lead
from app.utils.encryption import decrypt_data
from app.utils.prompts import MEETING_CONFIRMATION_EMAIL

logger = logging.getLogger(__name__)


class GmailService:
    def _get_credentials(self, tenant_id: str, db: Session) -> Optional[Credentials]:
        """Get Google credentials from the tenant's connected account (Integrations)."""
        tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
        if not tenant or not tenant.google_credentials_encrypted:
            return None

        creds_data = decrypt_data(tenant.google_credentials_encrypted)
        return Credentials(
            token=creds_data.get("token"),
            refresh_token=creds_data.get("refresh_token"),
            token_uri=creds_data.get("token_uri", "https://oauth2.googleapis.com/token"),
            client_id=creds_data.get("client_id"),
            client_secret=creds_data.get("client_secret"),
            scopes=creds_data.get("scopes"),
        )

    def _get_service(self, tenant_id: str, db: Session):
        """Get Gmail API service."""
        credentials = self._get_credentials(tenant_id, db)
        if not credentials:
            raise ValueError("Gmail not connected")
        return build("gmail", "v1", credentials=credentials)

    async def send_meeting_confirmation(self, call: Call, db: Session):
        """Send a meeting confirmation email to the lead."""
        if not call.meeting_time or not call.lead_id:
            return

        lead = db.query(Lead).filter(Lead.id == call.lead_id).first()
        if not lead or not lead.email:
            logger.warning(f"No email for lead {call.lead_id}, skipping confirmation")
            return

        tenant = db.query(Tenant).filter(Tenant.id == call.tenant_id).first()
        if not tenant:
            return

        # Format email
        email_body = MEETING_CONFIRMATION_EMAIL.format(
            company_name=tenant.name,
            lead_name=lead.name,
            meeting_date=call.meeting_time.strftime("%A, %B %d, %Y"),
            meeting_time=call.meeting_time.strftime("%I:%M %p"),
            meeting_notes=call.meeting_notes or "Details to be discussed",
        )

        # Create email message
        message = MIMEMultipart()
        message["to"] = lead.email
        message["subject"] = f"Meeting Confirmation - {tenant.name}"
        message.attach(MIMEText(email_body, "plain"))

        # Encode message
        raw = base64.urlsafe_b64encode(message.as_bytes()).decode()

        service = self._get_service(str(call.tenant_id), db)
        sent = service.users().messages().send(
            userId="me",
            body={"raw": raw},
        ).execute()

        logger.info(f"Sent meeting confirmation email to {lead.email} (message id: {sent.get('id')})")
        return sent

    async def send_custom_email(
        self,
        tenant_id: str,
        to_email: str,
        subject: str,
        body: str,
        db: Session,
        from_email: Optional[str] = None,
    ):
        """Send a custom email via Gmail. from_email: address to send from (must match connected Gmail or alias)."""
        message = MIMEMultipart()
        if from_email:
            message["From"] = from_email
        message["to"] = to_email
        message["subject"] = subject
        message.attach(MIMEText(body, "plain"))

        raw = base64.urlsafe_b64encode(message.as_bytes()).decode()

        service = self._get_service(tenant_id, db)
        sent = service.users().messages().send(
            userId="me",
            body={"raw": raw},
        ).execute()

        return sent
