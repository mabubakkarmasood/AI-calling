"""Chat appointment booking flow (embed + WhatsApp)."""
from __future__ import annotations

import asyncio
import logging
import re
import secrets
from datetime import datetime, timedelta
from typing import Any, Optional
from uuid import UUID

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.chat_appointment import ChatAppointment
from app.models.chat_conversation import ChatConversation
from app.models.chat_project import ChatProject
from app.models.tenant import Tenant
from app.services.appointment_providers.factory import get_appointment_provider
from app.services.support_chat_service import SupportChatReply
from app.services.tenant_email_service import is_email_configured, send_tenant_email
from app.utils.iana_timezone import business_now, business_today_iso, is_past_in_business_tz

logger = logging.getLogger(__name__)
settings = get_settings()

_APPT_INTENT = re.compile(
    r"\b(book|booking|schedule|appointment|meeting|demo|calendar|slot|reschedule|re-?schedule)\b",
    re.I,
)
_YES = re.compile(r"^\s*(yes|y|confirm|confirmed|ok)\s*[!.]?\s*$", re.I)
_CANCEL = re.compile(r"\b(cancel|stop|never mind|nevermind)\b", re.I)
_EMAIL = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
_PHONE = re.compile(r"^\+?[\d\s\-().]{7,20}$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TIME = re.compile(r"^\d{1,2}:\d{2}$")

_STEPS = ("name", "company", "phone", "email", "date", "time")

_STEP_PROMPTS = {
    "name": "Great, I can help you book an appointment. What is your full name?",
    "company": "Thanks. What company are you with? (Reply - to skip)",
    "phone": "What is the best phone number to reach you?",
    "email": "What email should we send the confirmation to?",
    "date": "Which date works for you? Please use YYYY-MM-DD (for example 2026-11-15).",
    "time": "What time on that date? Use 24-hour HH:MM (for example 14:30).",
}


def appointments_enabled(project: ChatProject) -> bool:
    return bool(project.appointment_enabled and (project.appointment_provider or "").strip())


def _flow_key() -> str:
    return "appointment_flow"


def _get_flow(conv: ChatConversation) -> dict[str, Any]:
    raw = conv.shopping_context if isinstance(conv.shopping_context, dict) else {}
    flow = raw.get(_flow_key())
    return dict(flow) if isinstance(flow, dict) else {}


def _set_flow(db: Session, conv: ChatConversation, flow: dict[str, Any] | None) -> None:
    raw = dict(conv.shopping_context) if isinstance(conv.shopping_context, dict) else {}
    if flow:
        raw[_flow_key()] = flow
    else:
        raw.pop(_flow_key(), None)
    conv.shopping_context = raw
    db.add(conv)
    db.commit()


def wants_appointment(message: str, flow: dict[str, Any]) -> bool:
    if flow.get("active"):
        return True
    return bool(_APPT_INTENT.search(message or ""))


def _parse_datetime(date_str: str, time_str: str) -> datetime | None:
    try:
        return datetime.strptime(f"{date_str} {time_str}", "%Y-%m-%d %H:%M")
    except ValueError:
        return None


def _date_prompt_with_business_context(project: ChatProject) -> str:
    tz = project.appointment_timezone or "UTC"
    try:
        now = business_now(tz)
        weekday = now.strftime("%A")
        today = now.date().isoformat()
        return (
            f"{_STEP_PROMPTS['date']} "
            f"For this business, today is {weekday}, {today} ({tz})."
        )
    except Exception:
        return _STEP_PROMPTS["date"]


def _confirm_url(token: str) -> str:
    """Public link: SPA route forwards to API (nginx try_files + /api proxy)."""
    api_base = (getattr(settings, "PUBLIC_API_URL", None) or "").strip()
    if api_base:
        api_base = api_base.rstrip("/")
        if not api_base.endswith("/api"):
            api_base = f"{api_base}/api"
        return f"{api_base}/public/appointments/confirm?token={token}"
    site = settings.FRONTEND_URL.rstrip("/")
    if "/app" in site:
        site = site.split("/app")[0]
    return f"{site}/public/appointments/confirm?token={token}"


async def _send_confirmation_email(
    db: Session,
    tenant: Tenant,
    project: ChatProject,
    appt: ChatAppointment,
) -> tuple[bool, str]:
    if not is_email_configured(tenant):
        return False, "Bulk email is not configured for your account. Ask an admin to set up SMTP in Bulk Email settings."
    if not appt.guest_email:
        return False, "Missing guest email."
    start = appt.start_at.strftime("%Y-%m-%d %H:%M") if appt.start_at else "TBD"
    url = _confirm_url(appt.confirmation_token or "")
    body = (
        f"Hello {appt.guest_name or 'there'},\n\n"
        f"Please confirm your appointment with {project.company_name}.\n\n"
        f"When: {start} ({appt.timezone})\n"
        f"Duration: {project.appointment_duration_minutes or 30} minutes\n\n"
        f"Confirm by opening this link (valid until "
        f"{appt.token_expires_at.strftime('%Y-%m-%d %H:%M UTC') if appt.token_expires_at else 'expiry'}):\n"
        f"{url}\n\n"
        f"You can also reply YES in the chat to confirm.\n\n"
        f"If you did not request this, ignore this email."
    )
    subject = f"Confirm your appointment with {project.company_name}"
    try:
        await send_tenant_email(tenant, appt.guest_email, subject, body, db)
        return True, ""
    except Exception as e:
        logger.error("Appointment confirmation email failed: %s", e)
        return False, str(e)


def confirm_appointment_by_token(db: Session, token: str) -> tuple[bool, str]:
    appt = (
        db.query(ChatAppointment)
        .filter(ChatAppointment.confirmation_token == token.strip())
        .first()
    )
    if not appt:
        return False, "Invalid or expired confirmation link."
    if appt.status == "confirmed":
        return True, "This appointment is already confirmed."
    if appt.status == "cancelled":
        return False, "This appointment was cancelled."
    if appt.token_expires_at and datetime.utcnow() > appt.token_expires_at:
        appt.status = "failed"
        appt.error_message = "Confirmation token expired"
        db.commit()
        return False, "This confirmation link has expired."
    project = db.query(ChatProject).filter(ChatProject.id == appt.chat_project_id).first()
    tenant = db.query(Tenant).filter(Tenant.id == appt.tenant_id).first()
    if not project or not tenant:
        return False, "Appointment not found."
    ok, msg = _finalize_confirmed(
        db, tenant, project, appt, trust_booked_slot=True
    )
    if ok:
        logger.info(
            "APPT_CONFIRM token ok appt=%s project=%s",
            appt.id,
            project.id,
        )
    else:
        logger.warning(
            "APPT_CONFIRM token failed appt=%s project=%s: %s",
            appt.id,
            project.id,
            msg,
        )
    return ok, msg


def confirm_appointment_in_chat(db: Session, appt: ChatAppointment) -> tuple[bool, str]:
    project = db.query(ChatProject).filter(ChatProject.id == appt.chat_project_id).first()
    tenant = db.query(Tenant).filter(Tenant.id == appt.tenant_id).first()
    if not project or not tenant:
        return False, "Appointment not found."
    if appt.token_expires_at and datetime.utcnow() > appt.token_expires_at:
        return False, "Your confirmation window expired. Please start a new booking."
    return _finalize_confirmed(
        db, tenant, project, appt, trust_booked_slot=True
    )


def _finalize_confirmed(
    db: Session,
    tenant: Tenant,
    project: ChatProject,
    appt: ChatAppointment,
    *,
    trust_booked_slot: bool = False,
) -> tuple[bool, str]:
    provider = get_appointment_provider(project.appointment_provider)
    if not provider:
        return False, "Calendar provider is not configured."
    if not appt.start_at or not appt.end_at:
        return False, "Appointment time is missing."
    if not trust_booked_slot:
        slot = provider.check_slot(
            tenant=tenant,
            project=project,
            db=db,
            start_at=appt.start_at,
            end_at=appt.end_at,
        )
        if not slot.ok:
            alts = ", ".join(slot.alternative_times) if slot.alternative_times else ""
            extra = f" Try: {alts}." if alts else ""
            return False, (slot.message or "That slot is no longer available.") + extra
    summary = f"Chat appointment: {appt.guest_name or 'Guest'}"
    desc = f"Booked via {appt.channel} chat for {project.company_name}"
    created = provider.create_event(
        tenant=tenant,
        project=project,
        db=db,
        start_at=appt.start_at,
        end_at=appt.end_at,
        guest_name=appt.guest_name or "",
        guest_email=appt.guest_email or "",
        guest_phone=appt.guest_phone or "",
        guest_company=appt.guest_company or "",
        summary=summary,
        description=desc,
    )
    if not created.ok:
        appt.status = "failed"
        appt.error_message = created.error
        db.commit()
        return False, created.error or "Could not create calendar event."
    appt.status = "confirmed"
    appt.confirmed_at = datetime.utcnow()
    appt.external_provider = project.appointment_provider
    appt.external_event_id = created.external_event_id
    db.commit()
    return True, "Your appointment is confirmed. We added it to the calendar and sent you a summary."


def create_manual_appointment(
    db: Session,
    tenant: Tenant,
    project: ChatProject,
    *,
    guest_name: str,
    guest_email: str,
    guest_phone: str,
    guest_company: str,
    date_str: str,
    time_str: str,
    confirm_immediately: bool = True,
    send_confirmation_email: bool = False,
) -> tuple[ChatAppointment | None, str]:
    """Staff-created appointment from the project Appointments tab."""
    provider = get_appointment_provider(project.appointment_provider)
    if not provider or not provider.is_configured(project, tenant, db):
        return None, "Configure and connect the active calendar provider first."

    start = _parse_datetime(date_str.strip(), time_str.strip())
    if not start:
        return None, "Invalid date or time. Use YYYY-MM-DD and HH:MM."

    tz = project.appointment_timezone or "UTC"
    try:
        if is_past_in_business_tz(start, tz):
            return None, (
                f"That time is in the past for business timezone {tz}. "
                f"Business date today is {business_today_iso(tz)}."
            )
    except ValueError:
        return None, f"Invalid business timezone configured: {tz}"

    duration = int(project.appointment_duration_minutes or 30)
    end = start + timedelta(minutes=duration)

    appt = ChatAppointment(
        tenant_id=tenant.id,
        chat_project_id=project.id,
        conversation_id=None,
        channel="manual",
        status="pending_confirmation",
        guest_name=guest_name.strip()[:255],
        guest_company=(guest_company or "").strip()[:255],
        guest_phone=guest_phone.strip()[:64],
        guest_email=guest_email.strip().lower()[:255],
        timezone=project.appointment_timezone or "UTC",
        start_at=start,
        end_at=end,
        confirmation_token=secrets.token_urlsafe(32),
        token_expires_at=datetime.utcnow() + timedelta(hours=48),
    )
    db.add(appt)
    db.commit()
    db.refresh(appt)

    if send_confirmation_email and not confirm_immediately:
        sent, err = asyncio.run(_send_confirmation_email(db, tenant, project, appt))
        if not sent:
            appt.error_message = err
            db.commit()
            return appt, f"Appointment saved but email failed: {err}"

    if confirm_immediately:
        ok, msg = _finalize_confirmed(db, tenant, project, appt)
        if not ok:
            return appt, msg
        return appt, "Appointment created and added to the calendar."

    if send_confirmation_email:
        return appt, "Appointment created. Confirmation email sent to the guest."

    return appt, "Appointment created (pending confirmation)."


async def handle_appointment_message(
    db: Session,
    tenant: Tenant,
    project: ChatProject,
    conv: ChatConversation,
    message: str,
    *,
    channel: str,
) -> Optional[SupportChatReply]:
    if not appointments_enabled(project):
        return None
    text = (message or "").strip()
    flow = _get_flow(conv)

    if _CANCEL.search(text) and flow.get("active"):
        _set_flow(db, conv, None)
        return SupportChatReply(
            text="Okay, I cancelled the booking. Let me know if you would like to schedule later."
        )

    pending = (
        db.query(ChatAppointment)
        .filter(
            ChatAppointment.conversation_id == conv.id,
            ChatAppointment.status == "pending_confirmation",
        )
        .order_by(ChatAppointment.created_at.desc())
        .first()
    )
    if pending and _YES.match(text):
        ok, msg = confirm_appointment_in_chat(db, pending)
        _set_flow(db, conv, None)
        return SupportChatReply(text=msg if ok else f"Sorry, we could not confirm: {msg}")

    if not wants_appointment(text, flow):
        return None

    provider = get_appointment_provider(project.appointment_provider)
    if not provider or not provider.is_configured(project, tenant, db):
        return SupportChatReply(
            text=(
                "Appointments are enabled for this project, but the calendar is not connected yet. "
                "Please contact our team directly."
            )
        )

    if not flow.get("active"):
        flow = {"active": True, "step": "name", "draft": {}}
        _set_flow(db, conv, flow)
        logger.info(
            "APPT_FLOW start project=%s conv=%s channel=%s",
            project.id,
            conv.id,
            channel,
        )
        return SupportChatReply(text=_STEP_PROMPTS["name"])

    step = str(flow.get("step") or "name")
    draft = dict(flow.get("draft") or {})

    if step == "name":
        if len(text) < 2:
            return SupportChatReply(text="Please enter your full name.")
        draft["name"] = text[:255]
        flow["step"] = "company"
        flow["draft"] = draft
        _set_flow(db, conv, flow)
        return SupportChatReply(text=_STEP_PROMPTS["company"])

    if step == "company":
        draft["company"] = "" if text == "-" else text[:255]
        flow["step"] = "phone"
        flow["draft"] = draft
        _set_flow(db, conv, flow)
        return SupportChatReply(text=_STEP_PROMPTS["phone"])

    if step == "phone":
        if not _PHONE.match(text):
            return SupportChatReply(text="Please enter a valid phone number (digits, optional + prefix).")
        draft["phone"] = text[:64]
        flow["step"] = "email"
        flow["draft"] = draft
        _set_flow(db, conv, flow)
        return SupportChatReply(text=_STEP_PROMPTS["email"])

    if step == "email":
        if not _EMAIL.match(text):
            return SupportChatReply(text="Please enter a valid email address.")
        draft["email"] = text[:255].lower()
        flow["step"] = "date"
        flow["draft"] = draft
        _set_flow(db, conv, flow)
        return SupportChatReply(text=_date_prompt_with_business_context(project))

    if step == "date":
        if not _DATE.match(text):
            return SupportChatReply(text="Use date format YYYY-MM-DD.")
        tz = project.appointment_timezone or "UTC"
        try:
            picked = datetime.strptime(text, "%Y-%m-%d").date()
            today = business_now(tz).date()
            if picked < today:
                return SupportChatReply(
                    text=(
                        f"That date is in the past. In {tz}, today is {today.isoformat()}. "
                        "Pick a future date (YYYY-MM-DD)."
                    )
                )
        except ValueError:
            return SupportChatReply(text=f"Invalid business timezone on this project: {tz}.")
        draft["date"] = text
        flow["step"] = "time"
        flow["draft"] = draft
        _set_flow(db, conv, flow)
        return SupportChatReply(text=_STEP_PROMPTS["time"])

    if step == "time":
        if not _TIME.match(text):
            return SupportChatReply(text="Use time format HH:MM (24-hour).")
        start = _parse_datetime(str(draft.get("date")), text)
        if not start:
            return SupportChatReply(text="That date and time could not be parsed. Please try again.")
        tz = project.appointment_timezone or "UTC"
        try:
            if is_past_in_business_tz(start, tz):
                return SupportChatReply(
                    text=(
                        f"That time is in the past for {tz}. Business today is {business_today_iso(tz)}. "
                        "Enter a future time (HH:MM)."
                    )
                )
        except ValueError:
            return SupportChatReply(text=f"Invalid business timezone on this project: {tz}.")
        duration = int(project.appointment_duration_minutes or 30)
        end = start + timedelta(minutes=duration)

        def _check_slot_sync() -> SlotCheckResult:
            return provider.check_slot(
                tenant=tenant,
                project=project,
                db=db,
                start_at=start,
                end_at=end,
            )

        from app.services.appointment_providers.base import SlotCheckResult

        try:
            slot = await asyncio.wait_for(asyncio.to_thread(_check_slot_sync), timeout=12.0)
        except asyncio.TimeoutError:
            logger.warning(
                "APPT slot check timed out project=%s conv=%s; continuing with booking",
                project.id,
                conv.id,
            )
            slot = SlotCheckResult(ok=True)
        except Exception as e:
            logger.warning("APPT slot check error: %s", e)
            slot = SlotCheckResult(ok=True)

        if not slot.ok:
            alts = slot.alternative_times
            if alts:
                return SupportChatReply(
                    text=f"{slot.message} Available times that day: {', '.join(alts)}. Pick another time (HH:MM)."
                )
            flow["step"] = "time"
            _set_flow(db, conv, flow)
            return SupportChatReply(text=slot.message or "That time is not available. Enter another time (HH:MM).")

        token = secrets.token_urlsafe(32)
        appt = ChatAppointment(
            tenant_id=tenant.id,
            chat_project_id=project.id,
            conversation_id=conv.id,
            channel=channel,
            status="pending_confirmation",
            guest_name=str(draft.get("name") or ""),
            guest_company=str(draft.get("company") or ""),
            guest_phone=str(draft.get("phone") or ""),
            guest_email=str(draft.get("email") or ""),
            timezone=project.appointment_timezone or "UTC",
            start_at=start,
            end_at=end,
            confirmation_token=token,
            token_expires_at=datetime.utcnow() + timedelta(hours=48),
        )
        db.add(appt)
        db.commit()
        db.refresh(appt)

        sent, err = await _send_confirmation_email(db, tenant, project, appt)
        _set_flow(db, conv, None)
        logger.info(
            "APPT_FLOW complete appt=%s email_sent=%s conv=%s",
            appt.id,
            sent,
            conv.id,
        )
        if not sent:
            appt.error_message = err
            db.commit()
            return SupportChatReply(
                text=(
                    "Your appointment time is saved. We could not send the confirmation email yet. "
                    f"{err} Reply YES here to confirm your booking."
                )
            )
        when = start.strftime("%Y-%m-%d %H:%M")
        return SupportChatReply(
            text=(
                f"Thanks. I sent a confirmation email to {appt.guest_email} for {when} "
                f"({project.appointment_timezone}). Open the link in that email or reply YES here to confirm."
            )
        )

    flow["step"] = "name"
    _set_flow(db, conv, flow)
    return SupportChatReply(text=_STEP_PROMPTS["name"])
