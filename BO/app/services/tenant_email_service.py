"""
Unified email sender for bulk/campaign emails.
Supports: Gmail (OAuth), SMTP, SendGrid, Brevo.
Enterprises use their own SMTP/SendGrid/Brevo to send from their domain.
"""
import asyncio
import logging
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Optional

from sqlalchemy.orm import Session

from app.models.tenant import Tenant
from app.utils.encryption import decrypt_data

logger = logging.getLogger(__name__)


def _send_via_smtp(
    to_email: str,
    subject: str,
    body: str,
    from_email: str,
    host: str,
    port: int,
    user: str,
    password: str,
) -> None:
    """Send via SMTP (Microsoft 365, Exchange, custom server)."""
    msg = MIMEMultipart()
    msg["From"] = from_email
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.attach(MIMEText(body, "plain"))

    with smtplib.SMTP(host, port) as server:
        server.starttls()
        if user and password:
            server.login(user, password)
        server.send_message(msg)


def _send_via_sendgrid(
    to_email: str,
    subject: str,
    body: str,
    from_email: str,
    api_key: str,
) -> None:
    """Send via SendGrid API."""
    from sendgrid import SendGridAPIClient
    from sendgrid.helpers.mail import Mail

    message = Mail(
        from_email=from_email,
        to_emails=to_email,
        subject=subject,
        plain_text_content=body,
    )
    sg = SendGridAPIClient(api_key)
    sg.send(message)


def _send_via_brevo(
    to_email: str,
    subject: str,
    body: str,
    from_email: str,
    api_key: str,
) -> None:
    """Send via Brevo transactional email API."""
    import httpx

    payload = {
        "sender": {"email": from_email, "name": from_email.split("@")[0]},
        "to": [{"email": to_email}],
        "subject": subject,
        "textContent": body,
    }
    resp = httpx.post(
        "https://api.brevo.com/v3/smtp/email",
        headers={"api-key": api_key, "Content-Type": "application/json"},
        json=payload,
        timeout=30,
    )
    resp.raise_for_status()


async def send_tenant_email(
    tenant: Tenant,
    to_email: str,
    subject: str,
    body: str,
    db: Session,
) -> None:
    """
    Send email using tenant's configured provider.
    Raises ValueError if no provider configured.
    """
    from_email = tenant.sending_email
    if not from_email:
        raise ValueError("Configure 'Send from' email in Bulk Email settings")

    provider = (tenant.email_provider or "gmail").lower()

    if provider == "gmail":
        if not tenant.google_credentials_encrypted:
            raise ValueError("Gmail not connected. Go to Integrations and connect Google.")
        from app.services.gmail_service import GmailService
        gmail = GmailService()
        await gmail.send_custom_email(
            tenant_id=str(tenant.id),
            to_email=to_email,
            subject=subject,
            body=body,
            db=db,
            from_email=from_email,
        )
        return

    if provider == "smtp":
        if not tenant.smtp_host or not tenant.smtp_user:
            raise ValueError("Configure SMTP settings (host, user, password) in Bulk Email")
        password = ""
        if tenant.smtp_password_encrypted:
            data = decrypt_data(tenant.smtp_password_encrypted)
            password = data.get("password", "")
        await asyncio.to_thread(
            _send_via_smtp,
            to_email=to_email,
            subject=subject,
            body=body,
            from_email=from_email,
            host=tenant.smtp_host,
            port=tenant.smtp_port or 587,
            user=tenant.smtp_user,
            password=password,
        )
        return

    if provider == "sendgrid":
        if not tenant.sendgrid_api_key_encrypted:
            raise ValueError("Configure SendGrid API key in Bulk Email settings")
        data = decrypt_data(tenant.sendgrid_api_key_encrypted)
        api_key = data.get("api_key", "")
        if not api_key:
            raise ValueError("SendGrid API key not found")
        await asyncio.to_thread(_send_via_sendgrid, to_email, subject, body, from_email, api_key)
        return

    if provider == "brevo":
        if not tenant.brevo_api_key_encrypted:
            raise ValueError("Connect Brevo in Integrations first, then use Brevo for email")
        data = decrypt_data(tenant.brevo_api_key_encrypted)
        api_key = data.get("api_key", "")
        if not api_key:
            raise ValueError("Brevo API key not found")
        await asyncio.to_thread(_send_via_brevo, to_email, subject, body, from_email, api_key)
        return

    raise ValueError(f"Unknown email provider: {provider}. Use gmail, smtp, sendgrid, or brevo.")


def is_email_configured(tenant: Tenant) -> bool:
    """Check if tenant has at least one email sending method configured."""
    if not tenant.sending_email:
        return False
    provider = (tenant.email_provider or "gmail").lower()  # Default gmail for backward compat
    if provider == "gmail":
        return bool(tenant.google_credentials_encrypted)
    if provider == "smtp":
        return bool(tenant.smtp_host and tenant.smtp_user and tenant.smtp_password_encrypted)
    if provider == "sendgrid":
        return bool(tenant.sendgrid_api_key_encrypted)
    if provider == "brevo":
        return bool(tenant.brevo_api_key_encrypted)
    return False
