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

SMTP_TIMEOUT_SEC = 20
SMTP_SEND_TIMEOUT_SEC = 35

VALID_SMTP_SECURITY = frozenset({"auto", "ssl", "starttls", "none"})


def _resolve_smtp_security(security: Optional[str], port: int) -> str:
    mode = (security or "auto").strip().lower()
    if mode not in VALID_SMTP_SECURITY:
        mode = "auto"
    if mode == "auto":
        if port == 465:
            return "ssl"
        return "starttls"
    return mode


def _friendly_email_error(exc: Exception) -> str:
    msg = str(exc).strip() or exc.__class__.__name__
    low = msg.lower()
    if "unexpectedly closed" in low or "connection reset" in low:
        return (
            "SMTP connection failed (server closed the connection). "
            "Check host and port match your provider: port 465 usually needs Security=SSL/TLS; "
            "port 587 usually needs STARTTLS. Username and Send from should match your mailbox."
        )
    if "authentication" in low or "535" in msg or "534" in msg or "authenticationfailed" in low:
        return "SMTP login failed. Check username, password, and that SMTP auth is enabled on your mail server."
    if "timed out" in low or "timeout" in low:
        return "SMTP timed out. Verify host, port, firewall, and that this server can reach your mail host."
    if "starttls" in low:
        return "STARTTLS failed. Try Security=SSL/TLS with port 465, or SSL/TLS with port 587 per your host docs."
    return msg


def _send_via_smtp(
    to_email: str,
    subject: str,
    body: str,
    from_email: str,
    host: str,
    port: int,
    user: str,
    password: str,
    security: str = "auto",
) -> None:
    """Send via any SMTP server (cPanel, M365, Google Workspace relay, etc.)."""
    msg = MIMEMultipart()
    msg["From"] = from_email
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.attach(MIMEText(body, "plain"))

    port = int(port or 587)
    mode = _resolve_smtp_security(security, port)

    try:
        if mode == "ssl":
            with smtplib.SMTP_SSL(host, port, timeout=SMTP_TIMEOUT_SEC) as server:
                server.ehlo()
                if user and password:
                    server.login(user, password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=SMTP_TIMEOUT_SEC) as server:
                server.ehlo()
                if mode == "starttls":
                    if not server.has_extn("STARTTLS"):
                        raise RuntimeError("Server does not support STARTTLS on this port.")
                    server.starttls()
                    server.ehlo()
                if user and password:
                    server.login(user, password)
                server.send_message(msg)
    except Exception as e:
        raise RuntimeError(_friendly_email_error(e)) from e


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
        try:
            await asyncio.wait_for(
                asyncio.to_thread(
                    _send_via_smtp,
                    to_email=to_email,
                    subject=subject,
                    body=body,
                    from_email=from_email,
                    host=tenant.smtp_host,
                    port=tenant.smtp_port or 587,
                    user=tenant.smtp_user,
                    password=password,
                    security=getattr(tenant, "smtp_security", None) or "auto",
                ),
                timeout=SMTP_SEND_TIMEOUT_SEC,
            )
        except asyncio.TimeoutError:
            raise ValueError(
                f"SMTP timed out after {SMTP_SEND_TIMEOUT_SEC}s. "
                "Check Bulk Email host, port, and that outbound SMTP is allowed from the server."
            ) from None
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


async def send_meeting_confirmation_email(call, db: Session) -> None:
    """Send meeting confirmation to lead (or meeting_invite_email) via tenant email provider."""
    from app.models.lead import Lead
    from app.utils.prompts import MEETING_CONFIRMATION_EMAIL

    if not call.meeting_time:
        return

    lead = db.query(Lead).filter(Lead.id == call.lead_id).first() if call.lead_id else None
    meta = dict(call.call_data or {})
    invite_email = (meta.get("meeting_invite_email") or "").strip()
    recipient = (lead.email if lead and lead.email else None) or invite_email
    if not recipient:
        raise ValueError("No recipient email for meeting confirmation")

    tenant = db.query(Tenant).filter(Tenant.id == call.tenant_id).first()
    if not tenant:
        raise ValueError("Tenant not found")

    lead_name = (lead.name if lead else None) or "there"
    email_body = MEETING_CONFIRMATION_EMAIL.format(
        company_name=tenant.name,
        lead_name=lead_name,
        meeting_date=call.meeting_time.strftime("%A, %B %d, %Y"),
        meeting_time=call.meeting_time.strftime("%I:%M %p"),
        meeting_notes=call.meeting_notes or "Details to be discussed",
    )
    subject = f"Meeting Confirmation - {tenant.name}"
    await send_tenant_email(tenant, recipient, subject, email_body, db)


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
