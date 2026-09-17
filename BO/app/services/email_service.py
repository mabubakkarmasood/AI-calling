"""
Email service for sending verification codes.
Priority: SendGrid API > Gmail API > SMTP.
SendGrid and Gmail API use HTTPS (port 443), avoiding SMTP port blocking on cloud VMs.
"""
import logging
import smtplib
import random
import string
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime, timedelta
from typing import Optional
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.email_verification import EmailVerification

logger = logging.getLogger(__name__)
settings = get_settings()


def _send_via_gmail_api(to_email: str, subject: str, html_body: str, text_body: str, from_email: str) -> bool:
    """Send email via Gmail API (HTTPS). Returns True on success."""
    client_id = getattr(settings, 'GMAIL_CLIENT_ID', None) or ''
    client_secret = getattr(settings, 'GMAIL_CLIENT_SECRET', None) or ''
    refresh_token = getattr(settings, 'GMAIL_REFRESH_TOKEN', None) or ''
    if not all([client_id.strip(), client_secret.strip(), refresh_token.strip()]):
        return False
    try:
        import base64
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build

        creds = Credentials(
            token=None,
            refresh_token=refresh_token,
            token_uri='https://oauth2.googleapis.com/token',
            client_id=client_id,
            client_secret=client_secret,
            scopes=['https://www.googleapis.com/auth/gmail.send'],
        )
        service = build('gmail', 'v1', credentials=creds)

        msg = MIMEMultipart('alternative')
        msg['Subject'] = subject
        msg['From'] = from_email
        msg['To'] = to_email
        msg.attach(MIMEText(text_body, 'plain'))
        msg.attach(MIMEText(html_body, 'html'))

        raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
        service.users().messages().send(userId='me', body={'raw': raw}).execute()
        return True
    except Exception as e:
        logger.error(f"Gmail API error: {e}")
        raise


def _send_via_sendgrid(to_email: str, subject: str, html_body: str, text_body: str, from_email: str) -> bool:
    """Send email via SendGrid API (HTTPS). Returns True on success."""
    api_key = getattr(settings, 'SENDGRID_API_KEY', None) or ''
    if not api_key.strip():
        return False
    try:
        from sendgrid import SendGridAPIClient
        from sendgrid.helpers.mail import Mail
        message = Mail(
            from_email=from_email,
            to_emails=to_email,
            subject=subject,
            html_content=html_body,
            plain_text_content=text_body,
        )
        sg = SendGridAPIClient(api_key)
        sg.send(message)
        return True
    except Exception as e:
        logger.error(f"SendGrid error: {e}")
        raise


def send_notification_email(to_email: str, subject: str, html_body: str, text_body: str):
    """Send a notification email (no DB needed). Uses SendGrid or Gmail API if configured, else SMTP."""
    from_email = (
        getattr(settings, 'SENDGRID_FROM_EMAIL', None)
        or getattr(settings, 'GMAIL_FROM_EMAIL', None)
        or getattr(settings, 'SMTP_FROM', None)
        or getattr(settings, 'SMTP_USER', None)
        or 'noreply@aicalling.com'
    )

    # Try SendGrid first (HTTPS)
    if getattr(settings, 'SENDGRID_API_KEY', None):
        try:
            _send_via_sendgrid(to_email, subject, html_body, text_body, from_email)
            logger.info(f"Notification email sent to {to_email} via SendGrid: {subject}")
            return
        except Exception as e:
            logger.error(f"SendGrid failed: {e}")

    # Try Gmail API (HTTPS)
    if getattr(settings, 'GMAIL_CLIENT_ID', None) and getattr(settings, 'GMAIL_REFRESH_TOKEN', None):
        try:
            _send_via_gmail_api(to_email, subject, html_body, text_body, from_email)
            logger.info(f"Notification email sent to {to_email} via Gmail API: {subject}")
            return
        except Exception as e:
            logger.error(f"Gmail API failed: {e}")

    smtp_host = getattr(settings, 'SMTP_HOST', None)
    smtp_port = getattr(settings, 'SMTP_PORT', 587)
    smtp_user = getattr(settings, 'SMTP_USER', None)
    smtp_password = getattr(settings, 'SMTP_PASSWORD', None)

    if not smtp_host:
        logger.info(f"[DEV] Notification email to {to_email}: {subject}")
        logger.warning("No email provider configured (SendGrid, Gmail API, or SMTP) - notification not sent.")
        return

    msg = MIMEMultipart('alternative')
    msg['Subject'] = subject
    msg['From'] = from_email
    msg['To'] = to_email
    msg.attach(MIMEText(text_body, 'plain'))
    msg.attach(MIMEText(html_body, 'html'))

    try:
        with smtplib.SMTP(smtp_host, smtp_port) as server:
            server.starttls()
            if smtp_user and smtp_password:
                server.login(smtp_user, smtp_password)
            server.send_message(msg)
        logger.info(f"Notification email sent to {to_email}: {subject}")
    except Exception as e:
        logger.error(f"Failed to send notification email: {e}")


class EmailService:
    """Service for sending emails (verification codes, notifications, etc.)."""

    def __init__(self, db: Session):
        self.db = db

    def generate_verification_code(self) -> str:
        """Generate a 6-digit verification code."""
        return ''.join(random.choices(string.digits, k=6))

    def send_verification_code(self, email: str) -> tuple[str, datetime, bool]:
        """
        Generate and send verification code to email.
        Returns: (code, expires_at, email_sent)
        """
        email = (email or "").strip().lower()
        code = self.generate_verification_code()
        expires_at = datetime.utcnow() + timedelta(minutes=15)  # 15 minute expiry

        # Store verification code in database
        verification = EmailVerification(
            email=email,
            code=code,
            expires_at=expires_at,
            verified=False
        )
        self.db.add(verification)
        self.db.commit()

        email_sent = self._send_email(
            to_email=email,
            subject="Verify your email address",
            html_body=self._get_verification_email_html(code),
            text_body=f"Your verification code is: {code}\n\nThis code expires in 15 minutes.",
        )
        if email_sent:
            logger.info("Verification code sent to %s", email)
        else:
            logger.error("Verification code stored for %s but email was not delivered", email)

        return code, expires_at, email_sent

    def verify_code(self, email: str, code: str) -> bool:
        """
        Verify the code for an email.
        Returns: True if valid and not expired, False otherwise.
        """
        em = (email or "").strip().lower()
        verification = (
            self.db.query(EmailVerification)
            .filter(
                func.lower(EmailVerification.email) == em,
                EmailVerification.code == code,
                EmailVerification.verified == False,
            )
            .order_by(EmailVerification.created_at.desc())
            .first()
        )

        if not verification:
            return False

        if datetime.utcnow() > verification.expires_at:
            logger.warning(f"Verification code expired for {email}")
            return False

        # Mark as verified
        verification.verified = True
        verification.verified_at = datetime.utcnow()
        self.db.commit()

        return True

    def _send_email(self, to_email: str, subject: str, html_body: str, text_body: str) -> bool:
        """
        Send email via SendGrid API, Gmail API (HTTPS), or SMTP.
        Tries each configured provider in order; returns True when one succeeds.
        """
        from_email = (
            getattr(settings, 'SENDGRID_FROM_EMAIL', None)
            or getattr(settings, 'GMAIL_FROM_EMAIL', None)
            or getattr(settings, 'SMTP_FROM', None)
            or getattr(settings, 'SMTP_USER', None)
            or 'noreply@aicalling.com'
        )

        sendgrid_key = (getattr(settings, 'SENDGRID_API_KEY', None) or '').strip()
        if sendgrid_key:
            try:
                _send_via_sendgrid(to_email, subject, html_body, text_body, from_email)
                return True
            except Exception as e:
                logger.error("SendGrid failed for %s: %s", to_email, e)

        gmail_client = (getattr(settings, 'GMAIL_CLIENT_ID', None) or '').strip()
        gmail_refresh = (getattr(settings, 'GMAIL_REFRESH_TOKEN', None) or '').strip()
        if gmail_client and gmail_refresh:
            try:
                _send_via_gmail_api(to_email, subject, html_body, text_body, from_email)
                return True
            except Exception as e:
                logger.error("Gmail API failed for %s: %s", to_email, e)

        smtp_host = (getattr(settings, 'SMTP_HOST', None) or '').strip()
        smtp_port = getattr(settings, 'SMTP_PORT', 587)
        smtp_user = getattr(settings, 'SMTP_USER', None)
        smtp_password = getattr(settings, 'SMTP_PASSWORD', None)

        if smtp_host:
            msg = MIMEMultipart('alternative')
            msg['Subject'] = subject
            msg['From'] = from_email
            msg['To'] = to_email
            msg.attach(MIMEText(text_body, 'plain'))
            msg.attach(MIMEText(html_body, 'html'))
            try:
                with smtplib.SMTP(smtp_host, smtp_port) as server:
                    server.starttls()
                    if smtp_user and smtp_password:
                        server.login(smtp_user, smtp_password)
                    server.send_message(msg)
                return True
            except Exception as e:
                logger.error("SMTP failed for %s: %s", to_email, e)

        if settings.DEBUG:
            code_match = text_body.split("code is: ")[1].split("\n")[0] if "code is: " in text_body else "N/A"
            logger.info("[DEV] Verification code for %s: %s", to_email, code_match)
            logger.warning("No working email provider — code logged above (DEBUG mode only).")
            return True

        logger.warning(
            "No working email provider for %s (SendGrid, Gmail API, and SMTP unavailable or failed).",
            to_email,
        )
        return False

    def _get_verification_email_html(self, code: str) -> str:
        """Generate HTML email template for verification code."""
        return f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="utf-8">
            <style>
                body {{ font-family: Arial, sans-serif; line-height: 1.6; color: #333; }}
                .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
                .code-box {{ background: #f4f4f4; border: 2px dashed #007bff; padding: 20px; text-align: center; margin: 20px 0; }}
                .code {{ font-size: 32px; font-weight: bold; letter-spacing: 8px; color: #007bff; }}
                .footer {{ margin-top: 30px; font-size: 12px; color: #666; }}
            </style>
        </head>
        <body>
            <div class="container">
                <h2>Verify your email address</h2>
                <p>Please use the following code to verify your email address:</p>
                <div class="code-box">
                    <div class="code">{code}</div>
                </div>
                <p>This code will expire in 15 minutes.</p>
                <div class="footer">
                    <p>If you didn't request this code, please ignore this email.</p>
                </div>
            </div>
        </body>
        </html>
        """
