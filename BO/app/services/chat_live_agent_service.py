"""Live agent handoff: contact form (email + phone) then staff email; queue when available."""
from __future__ import annotations

import logging
import re
from typing import Any, Optional
from uuid import UUID

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.chat_conversation import ChatConversation
from app.models.chat_project import ChatProject
from app.models.tenant import Tenant
from app.services.support_chat_service import SupportChatReply
from app.services.tenant_email_service import is_email_configured, send_tenant_email

logger = logging.getLogger(__name__)
settings = get_settings()

_FLOW_KEY = "live_agent_contact_flow"

_FORM_INTRO = (
    "To connect you with our team, please enter your email and phone number in the form below."
)

_FORM_INTRO_WHATSAPP = (
    "To connect you with our team, please reply with your email address and phone number "
    "(you can send both in one message, or one after the other)."
)

_FORM_REMINDER = "Please use the form to send both your email and phone so we can reach you."

_FORM_REMINDER_WHATSAPP = (
    "Please reply with your email and phone number (with country code) so we can connect you with our team."
)

_WHATSAPP_NEED_EMAIL = "Got your phone number. Please reply with your email address."

_WHATSAPP_NEED_PHONE = "Got your email. Please reply with your phone number (include country code, e.g. +1 555 123 4567)."

_THANKS = (
    "Thank you. We have notified our team with your email and phone. Someone will contact you as soon as possible."
)

_THANKS_WITH_QUEUE = (
    "Thank you. We have notified our team and queued you for live chat. "
    "Please stay on this chat - a team member will join shortly."
)

_NO_EMAIL_CONFIG = (
    "We saved your request but could not email our team automatically. "
    "Please contact the business directly if you can."
)

_HANDOFF_WAIT = (
    "A team member will join this chat shortly. Please stay on this page."
)

LIVE_AGENT_BUSY_CUSTOMER_MESSAGE = _FORM_REMINDER

_EMAIL_FIND = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
_PHONE_FIND = re.compile(r"^\+?[\d\s\-().]{7,24}$")


def live_agent_available(project: ChatProject) -> bool:
    return bool(getattr(project, "live_agent_available", True))


def _get_flow(conv: ChatConversation) -> dict[str, Any]:
    raw = conv.shopping_context if isinstance(conv.shopping_context, dict) else {}
    flow = raw.get(_FLOW_KEY)
    return dict(flow) if isinstance(flow, dict) else {}


def _set_flow(db: Session, conv: ChatConversation, flow: dict[str, Any] | None) -> None:
    raw = dict(conv.shopping_context) if isinstance(conv.shopping_context, dict) else {}
    if flow:
        raw[_FLOW_KEY] = flow
    else:
        raw.pop(_FLOW_KEY, None)
    conv.shopping_context = raw or None
    db.add(conv)
    db.commit()
    db.refresh(conv)


def contact_form_pending(conv: ChatConversation) -> bool:
    flow = _get_flow(conv)
    return bool(flow.get("active") and flow.get("needs_contact"))


def _validate_email(raw: str) -> str | None:
    text = (raw or "").strip().lower()
    if not text or not _EMAIL_FIND.match(text):
        return None
    return text[:255]


def _extract_email_from_text(text: str) -> str | None:
    if not (text or "").strip():
        return None
    match = re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", text)
    if not match:
        return None
    return _validate_email(match.group(0))


def _extract_phone_from_text(text: str) -> str | None:
    if not (text or "").strip():
        return None
    direct = _validate_phone(text.strip())
    if direct:
        return direct
    for match in re.finditer(r"\+?[\d\s\-().]{7,28}", text):
        validated = _validate_phone(match.group(0))
        if validated:
            return validated
    return None


def _validate_phone(raw: str) -> str | None:
    text = (raw or "").strip()
    if not text:
        return None
    digits = re.sub(r"\D", "", text)
    if len(digits) < 7:
        return None
    if _PHONE_FIND.match(text) or len(digits) >= 7:
        normalized = re.sub(r"[^\d+]", "", text)
        if not normalized.startswith("+"):
            normalized = f"+{digits}" if digits else normalized
        return normalized[:32]
    return None


def build_contact_form_url(
    tenant_id: UUID,
    project_id: UUID,
    conversation_id: UUID,
) -> str:
    base = settings.FRONTEND_URL.rstrip("/")
    if "/app" in base:
        base = base.split("/app")[0]
    q = (
        f"tenant_id={tenant_id}&project_id={project_id}"
        f"&conversation_id={conversation_id}"
    )
    return f"{base}/embed/live-agent-contact?{q}"


def _staff_records_url(project_id: UUID, conversation_id: UUID) -> str:
    base = settings.FRONTEND_URL.rstrip("/")
    if "/app" in base:
        base = base.split("/app")[0]
    return f"{base}/app/chat-projects/{project_id}/records?conversation={conversation_id}"


def begin_live_agent_contact_flow(
    db: Session,
    conv: ChatConversation,
    *,
    trigger_message: str,
    channel: str,
    queue_available: bool,
) -> None:
    _set_flow(
        db,
        conv,
        {
            "active": True,
            "needs_contact": True,
            "trigger_message": (trigger_message or "")[:500],
            "channel": channel,
            "queue_available": bool(queue_available),
        },
    )


def reply_prompting_contact_form(
    conv: ChatConversation,
    tenant: Tenant,
    project: ChatProject,
    *,
    channel: str,
) -> SupportChatReply:
    if channel == "whatsapp":
        return SupportChatReply(
            text=_FORM_INTRO_WHATSAPP,
            live_agent_form_required=False,
        )
    return SupportChatReply(
        text=_FORM_INTRO,
        live_agent_form_required=True,
    )


async def _finalize_live_agent_contact(
    db: Session,
    tenant: Tenant,
    project: ChatProject,
    conv: ChatConversation,
    *,
    contact_email: str,
    contact_phone: str,
    flow: dict[str, Any],
) -> tuple[SupportChatReply, bool]:
    trigger = str(flow.get("trigger_message") or "")
    channel = str(flow.get("channel") or conv.channel or "embed")
    queue_available = bool(flow.get("queue_available"))

    sent = await _notify_staff_waiting(
        db,
        tenant,
        project,
        conv,
        contact_email=contact_email,
        contact_phone=contact_phone,
        customer_message=trigger,
        channel=channel,
    )

    raw_ctx = dict(conv.shopping_context) if isinstance(conv.shopping_context, dict) else {}
    raw_ctx.pop(_FLOW_KEY, None)
    raw_ctx["live_agent_contact_email"] = contact_email
    raw_ctx["live_agent_contact_phone"] = contact_phone
    conv.shopping_context = raw_ctx
    db.add(conv)
    db.commit()

    handoff_active = False

    if queue_available:
        from app.services.chat_conversation_service import request_handoff

        request_handoff(db, conv, trigger or "Live agent contact")
        db.refresh(conv)
        handoff_active = True
        conv.staff_unread_count = (conv.staff_unread_count or 0) + 1
        db.add(conv)
        db.commit()
        if sent:
            return SupportChatReply(text=f"{_THANKS_WITH_QUEUE} {_HANDOFF_WAIT}"), True
        return SupportChatReply(text=f"{_NO_EMAIL_CONFIG} {_HANDOFF_WAIT}"), True

    conv.staff_unread_count = (conv.staff_unread_count or 0) + 1
    db.add(conv)
    db.commit()
    if sent:
        return SupportChatReply(text=_THANKS), False
    return SupportChatReply(text=_NO_EMAIL_CONFIG), False


async def handle_live_agent_contact_pending_message(
    db: Session,
    conv: ChatConversation,
    *,
    channel: str,
    tenant: Tenant,
    project: ChatProject,
    message: str = "",
) -> Optional[tuple[SupportChatReply, bool]]:
    """While waiting for contact details: embed uses form; WhatsApp collects via chat messages."""
    if not contact_form_pending(conv):
        return None
    if channel != "whatsapp":
        return SupportChatReply(text=_FORM_REMINDER, live_agent_form_required=True), False

    flow = _get_flow(conv)
    partial_email = flow.get("partial_email")
    partial_phone = flow.get("partial_phone")

    found_email = _extract_email_from_text(message) if message else None
    found_phone = _extract_phone_from_text(message) if message else None

    if found_email and not partial_email:
        partial_email = found_email
    if found_phone and not partial_phone:
        partial_phone = found_phone

    contact_email = partial_email
    contact_phone = partial_phone

    if contact_email and contact_phone:
        return await _finalize_live_agent_contact(
            db,
            tenant,
            project,
            conv,
            contact_email=contact_email,
            contact_phone=contact_phone,
            flow=flow,
        )

    updated_flow = {
        **flow,
        "active": True,
        "needs_contact": True,
        "partial_email": contact_email,
        "partial_phone": contact_phone,
    }
    _set_flow(db, conv, updated_flow)

    if contact_email and not contact_phone:
        return SupportChatReply(text=_WHATSAPP_NEED_PHONE, live_agent_form_required=False), False
    if contact_phone and not contact_email:
        return SupportChatReply(text=_WHATSAPP_NEED_EMAIL, live_agent_form_required=False), False
    return SupportChatReply(text=_FORM_REMINDER_WHATSAPP, live_agent_form_required=False), False


async def _notify_staff_waiting(
    db: Session,
    tenant: Tenant,
    project: ChatProject,
    conv: ChatConversation,
    *,
    contact_email: str,
    contact_phone: str,
    customer_message: str,
    channel: str,
) -> bool:
    to_addr = (tenant.sending_email or "").strip()
    if not to_addr or not is_email_configured(tenant):
        logger.warning("Live agent contact: email not configured for tenant %s", tenant.id)
        return False

    label = conv.customer_label or conv.customer_phone or "Website visitor"
    lines = [
        "A customer requested a live agent and submitted contact details.",
        "",
        f"Project: {project.company_name}",
        f"Channel: {channel}",
        f"Visitor: {label}",
        f"Contact email: {contact_email}",
        f"Contact phone: {contact_phone}",
    ]
    if conv.customer_phone and conv.customer_phone != contact_phone:
        lines.append(f"WhatsApp on file: {conv.customer_phone}")
    if customer_message:
        lines.append("")
        lines.append(f"Their message: {customer_message[:800]}")
    lines.append("")
    lines.append(f"Open chat records: {_staff_records_url(project.id, conv.id)}")

    subject = f"Live chat callback - {project.company_name}"
    body = "\n".join(lines)
    await send_tenant_email(tenant, to_addr, subject, body, db)
    return True


async def submit_live_agent_contact(
    db: Session,
    tenant: Tenant,
    project: ChatProject,
    conv: ChatConversation,
    *,
    email: str,
    phone: str,
) -> tuple[SupportChatReply, bool]:
    """Validate form, email staff, optional handoff queue. Returns (reply, handoff_active)."""
    flow = _get_flow(conv)
    if not flow.get("active") or not flow.get("needs_contact"):
        return SupportChatReply(text="No live agent request is pending for this chat."), False

    contact_email = _validate_email(email)
    contact_phone = _validate_phone(phone)
    if not contact_email or not contact_phone:
        return (
            SupportChatReply(
                text="Please enter a valid email and phone number (with country code).",
                live_agent_form_required=True,
            ),
            False,
        )

    return await _finalize_live_agent_contact(
        db,
        tenant,
        project,
        conv,
        contact_email=contact_email,
        contact_phone=contact_phone,
        flow=flow,
    )


# Back-compat names used by older imports
def start_live_agent_callback_flow(
    db: Session,
    conv: ChatConversation,
    *,
    trigger_message: str,
    channel: str,
) -> None:
    begin_live_agent_contact_flow(
        db,
        conv,
        trigger_message=trigger_message,
        channel=channel,
        queue_available=False,
    )


def offer_live_agent_busy(
    db: Session,
    conv: ChatConversation,
    *,
    trigger_message: str,
    channel: str,
) -> SupportChatReply:
    begin_live_agent_contact_flow(
        db,
        conv,
        trigger_message=trigger_message,
        channel=channel,
        queue_available=False,
    )
    return SupportChatReply(text=_FORM_INTRO, live_agent_form_required=True)
