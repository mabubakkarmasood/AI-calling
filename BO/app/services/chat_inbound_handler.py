"""Unified inbound chat handling for embed + WhatsApp."""
from __future__ import annotations

import asyncio
import logging

from sqlalchemy.orm import Session

from app.models.chat_analytics_rollup import AnalyticsNumberRollup
from app.models.chat_conversation import ChatConversation
from app.models.chat_project import ChatProject
from app.models.tenant import Tenant
from app.services.chat_conversation_service import (
    add_message,
    get_or_create_conversation,
    wants_handoff,
)
from app.services.chat_shopping_context import load_shopping_context
from app.services.chat_geo_service import lookup_ip_geo
from app.services.chat_analytics_service import hybrid_intent_score
from app.services.chat_rate_limit import check_chat_project_rate_limit, increment_chat_stats
from app.services.chat_token_service import ChatTokenService
from app.services.support_chat_service import SupportChatReply
from app.services.chat_orchestrator.orchestrator import generate_orchestrated_reply

logger = logging.getLogger(__name__)

_WAITING_REPLY = (
    "Your message was received. A team member will respond shortly - please stay on this chat."
)


def _load_live_agent():
    try:
        from app.services import chat_live_agent_service as mod

        return mod
    except ImportError:
        logger.error(
            "app.services.chat_live_agent_service is missing on this host; "
            "embed chat will continue without the live-agent contact form"
        )
        return None


def _resolve_geo(project: ChatProject, channel: str, client_ip: str | None) -> dict[str, str | None]:
    if channel != "embed" or not project.analytics_geo_enabled:
        return {}
    return lookup_ip_geo(client_ip)


def _apply_hybrid_lead_flag(db: Session, project: ChatProject, conv: ChatConversation) -> None:
    if not project.analytics_hybrid_enabled or project.analytics_force_rules_only:
        return
    phone = (conv.customer_phone or "").strip()
    if not phone:
        return
    rollup = (
        db.query(AnalyticsNumberRollup)
        .filter(
            AnalyticsNumberRollup.chat_project_id == project.id,
            AnalyticsNumberRollup.phone_e164 == phone,
        )
        .first()
    )
    if not rollup:
        return
    rule = rollup.intent_score_rule or 0.0
    ml = rollup.intent_score_ml
    conf = rollup.confidence or "low"
    score = hybrid_intent_score(rule, ml, conf)
    if score >= 70 and conf in ("high", "medium"):
        ctx = load_shopping_context(conv)
        ctx_dict = ctx.to_dict()
        ctx_dict["hot_lead"] = True
        ctx_dict["hot_lead_score"] = score
        conv.shopping_context = ctx_dict
        db.add(conv)
        db.commit()


async def process_inbound_chat_async(
    db: Session,
    tenant: Tenant,
    project: ChatProject,
    message: str,
    *,
    channel: str,
    customer_phone: str | None = None,
    session_id: str | None = None,
    customer_label: str | None = None,
    client_ip: str | None = None,
    whatsapp_media_context: str | None = None,
    inbound_media_type: str | None = None,
    image_catalog_search: bool = False,
    inbound_media_metadata: dict | None = None,
) -> tuple[SupportChatReply, ChatConversation, bool]:
    """Returns (reply, conversation, handoff_triggered)."""
    allowed, retry_after = check_chat_project_rate_limit(str(project.id))
    if not allowed:
        conv = get_or_create_conversation(
            db,
            tenant_id=tenant.id,
            chat_project_id=project.id,
            channel=channel,
            customer_phone=customer_phone,
            session_id=session_id,
            customer_label=customer_label,
        )
        return (
            SupportChatReply(
                text=f"Too many messages. Please wait {retry_after} seconds and try again."
            ),
            conv,
            False,
        )

    conv = get_or_create_conversation(
        db,
        tenant_id=tenant.id,
        chat_project_id=project.id,
        channel=channel,
        customer_phone=customer_phone,
        session_id=session_id,
        customer_label=customer_label,
    )

    text_in = message.strip()
    customer_msg = add_message(
        db,
        conv,
        sender_type="customer",
        body=text_in,
        media_metadata=inbound_media_metadata,
        increment_staff_unread=True,
    )
    db.refresh(conv)

    geo = _resolve_geo(project, channel, client_ip)

    live_agent = _load_live_agent()
    if live_agent is not None:
        pending = await live_agent.handle_live_agent_contact_pending_message(
            db,
            conv,
            channel=channel,
            tenant=tenant,
            project=project,
            message=text_in,
        )
        if pending is not None:
            pending_reply, handoff_active = pending
            add_message(db, conv, sender_type="ai", body=pending_reply.text)
            increment_chat_stats(str(project.id), cache_hit=True)
            return pending_reply, conv, handoff_active

        if wants_handoff(text_in):
            queue_on = live_agent.live_agent_available(project)
            live_agent.begin_live_agent_contact_flow(
                db,
                conv,
                trigger_message=text_in,
                channel=channel,
                queue_available=queue_on,
            )
            form_reply = live_agent.reply_prompting_contact_form(
                conv, tenant, project, channel=channel
            )
            add_message(db, conv, sender_type="ai", body=form_reply.text)
            increment_chat_stats(str(project.id), cache_hit=True)
            return form_reply, conv, False
    elif wants_handoff(text_in):
        from app.services.chat_conversation_service import request_handoff

        request_handoff(db, conv, text_in)
        add_message(db, conv, sender_type="ai", body=_WAITING_REPLY)
        increment_chat_stats(str(project.id), cache_hit=True)
        return SupportChatReply(text=_WAITING_REPLY), conv, True

    if conv.status == "human_active":
        increment_chat_stats(str(project.id))
        return SupportChatReply(text=_WAITING_REPLY), conv, False

    from app.services.chat_appointment_service import handle_appointment_message

    appt_reply = await handle_appointment_message(
        db, tenant, project, conv, text_in, channel=channel
    )
    if appt_reply is not None:
        add_message(db, conv, sender_type="ai", body=appt_reply.text)
        increment_chat_stats(str(project.id))
        return appt_reply, conv, False

    token_svc = ChatTokenService(db)
    if token_svc.project_is_stopped(project):
        stopped = SupportChatReply(text=token_svc.stopped_reply())
        add_message(db, conv, sender_type="ai", body=stopped.text)
        return stopped, conv, False

    reply = generate_orchestrated_reply(
        db,
        tenant,
        text_in,
        project,
        channel=channel,
        conversation_id=conv.id,
        customer_message_id=customer_msg.id,
        whatsapp_media_context=whatsapp_media_context,
        inbound_media_type=inbound_media_type,
        image_catalog_search=image_catalog_search,
    )

    if live_agent is not None and live_agent.contact_form_pending(conv) and conv.status == "active":
        reply = live_agent.reply_prompting_contact_form(conv, tenant, project, channel=channel)

    ai_msg = add_message(
        db,
        conv,
        sender_type="ai",
        body=reply.text,
        products=reply.products if reply.products else None,
    )
    from app.services.chat_analytics_service import record_analytics_after_ai_reply

    record_analytics_after_ai_reply(
        db,
        conv,
        ai_msg,
        channel=channel,
        cache_hit=reply.cache_hit,
        tokens_used=reply.tokens_used,
        geo=geo,
    )
    _apply_hybrid_lead_flag(db, project, conv)
    if reply.tokens_used > 0:
        token_svc.record_usage(
            tenant,
            project,
            input_tokens=reply.input_tokens,
            output_tokens=reply.output_tokens,
            cache_hit=reply.cache_hit,
            channel=channel,
        )
    increment_chat_stats(
        str(project.id),
        cache_hit=reply.cache_hit,
        tokens_used=reply.tokens_used,
    )
    return reply, conv, False


def process_inbound_chat(
    db: Session,
    tenant: Tenant,
    project: ChatProject,
    message: str,
    *,
    channel: str,
    customer_phone: str | None = None,
    session_id: str | None = None,
    customer_label: str | None = None,
    client_ip: str | None = None,
    whatsapp_media_context: str | None = None,
    inbound_media_type: str | None = None,
    image_catalog_search: bool = False,
    inbound_media_metadata: dict | None = None,
) -> tuple[SupportChatReply, ChatConversation, bool]:
    """Sync entry (embed/demo). WhatsApp must use process_inbound_chat_async."""
    return asyncio.run(
        process_inbound_chat_async(
            db,
            tenant,
            project,
            message,
            channel=channel,
            customer_phone=customer_phone,
            session_id=session_id,
            customer_label=customer_label,
            client_ip=client_ip,
            whatsapp_media_context=whatsapp_media_context,
            inbound_media_type=inbound_media_type,
            image_catalog_search=image_catalog_search,
            inbound_media_metadata=inbound_media_metadata,
        )
    )
