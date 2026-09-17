"""Chat orchestrator entry point (Phase 1 + Phase 2 + Phase 4)."""
from __future__ import annotations

import logging
from typing import TYPE_CHECKING
from uuid import UUID

from app.services.agent_profile_service import (
    resolve_agent_profile,
    seed_platform_agent_templates,
)
from app.services.agent_escalation_service import maybe_escalate_routing
from app.services.agent_token_budget_service import (
    budget_exceeded_reply,
    check_agent_budget_allowed,
    record_agent_token_usage,
)
from app.services.chat_orchestrator.intent_router import (
    has_support_signal,
    route_chat_message,
)
from app.services.chat_orchestrator.models import ChatAgentId, ChatIntent, ChatRoutingDecision
from app.services.chat_orchestrator.routing_log_service import log_routing_decision
from app.services.support_chat_service import SupportChatReply, generate_support_reply

if TYPE_CHECKING:
    from app.models.chat_project import ChatProject
    from app.models.tenant import Tenant
    from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)


def generate_orchestrated_reply(
    db: Session,
    tenant: Tenant,
    message: str,
    project: ChatProject | None = None,
    *,
    channel: str | None = None,
    conversation_id: UUID | None = None,
    customer_message_id: UUID | None = None,
    whatsapp_media_context: str | None = None,
    inbound_media_type: str | None = None,
    image_catalog_search: bool = False,
) -> SupportChatReply:
    """Route message to the right specialist, then generate reply."""
    routing: ChatRoutingDecision | None = None
    agent_profile_id: UUID | None = None
    profile = None

    if project is not None:
        seed_platform_agent_templates(db)
        ch = channel or "embed"
        routing = route_chat_message(
            message,
            tenant=tenant,
            project=project,
            db=db,
            channel=ch,
        )

        catalog_linked = bool(project.use_products_enabled and project.product_project_id)
        if image_catalog_search and catalog_linked:
            entitled = list(routing.entitled_agents or [])
            reason = (
                "whatsapp_audio_product_search"
                if inbound_media_type == "audio"
                else "whatsapp_image_product_search"
            )
            # The media turned out to be about a product, so catalog search is
            # switched on. If the text also carried a support signal we keep the
            # support half instead of discarding it: a photo of a damaged strap
            # with "do you have this one" is a complaint and a product question.
            # A plain vision description carries no such signal and goes to shop.
            keeps_support = has_support_signal(message) or has_support_signal(
                whatsapp_media_context or ""
            )
            routing = ChatRoutingDecision(
                intent=ChatIntent.MIXED if keeps_support else ChatIntent.SHOP,
                agent_id=(
                    ChatAgentId.CUSTOMER_SUPPORT
                    if keeps_support
                    else ChatAgentId.ECOMMERCE_ORDER_TAKER
                ),
                confidence=0.93,
                reason=reason,
                catalog_allowed=True,
                kb_allowed=keeps_support,
                entitled_agents=entitled,
            )

        profile = resolve_agent_profile(
            db,
            tenant=tenant,
            project=project,
            preset_id=routing.agent_id.value,
            channel=ch,
        )
        if profile:
            agent_profile_id = profile.id
            allowed = set(profile.allowed_tools or [])
            if allowed:
                routing.catalog_allowed = (
                    routing.catalog_allowed and "catalog_search" in allowed
                )
                routing.kb_allowed = routing.kb_allowed and bool(
                    allowed & {"kb_search", "faq_lookup"}
                )

        if conversation_id is not None:
            routing = maybe_escalate_routing(
                db,
                tenant_id=tenant.id,
                chat_project_id=project.id,
                conversation_id=conversation_id,
                channel=ch,
                message=message,
                routing=routing,
            )
            if routing.agent_id.value != (profile.preset_id if profile else routing.agent_id.value):
                profile = resolve_agent_profile(
                    db,
                    tenant=tenant,
                    project=project,
                    preset_id=routing.agent_id.value,
                    channel=ch,
                )
                if profile:
                    agent_profile_id = profile.id

        if profile and not check_agent_budget_allowed(
            db,
            tenant_id=tenant.id,
            agent_preset_id=routing.agent_id.value,
            channel=ch,
            profile=profile,
        ):
            logger.warning(
                "AGENT_BUDGET_EXCEEDED preset=%s tenant=%s project=%s",
                routing.agent_id.value,
                tenant.id,
                project.id,
            )
            return SupportChatReply(text=budget_exceeded_reply())

        logger.info(
            "CHAT_ROUTE intent=%s agent=%s profile=%s confidence=%.2f reason=%s project=%s",
            routing.intent.value,
            routing.agent_id.value,
            agent_profile_id,
            routing.confidence,
            routing.reason,
            project.id,
        )

        try:
            routing_payload = routing.to_dict()
            if inbound_media_type:
                routing_payload["inbound_media_type"] = inbound_media_type
            log_routing_decision(
                db,
                tenant_id=tenant.id,
                chat_project_id=project.id,
                channel=ch,
                message=message,
                routing=routing,
                conversation_id=conversation_id,
                customer_message_id=customer_message_id,
                agent_profile_id=agent_profile_id,
                routing_payload_override=routing_payload,
            )
        except Exception:
            logger.debug("routing log persist failed", exc_info=True)

    reply = generate_support_reply(
        db,
        tenant,
        message,
        project,
        channel=channel,
        conversation_id=conversation_id,
        routing=routing,
        whatsapp_media_context=whatsapp_media_context,
        inbound_media_type=inbound_media_type,
        image_catalog_search=image_catalog_search,
        customer_message_id=customer_message_id,
    )

    if routing and project is not None and reply.tokens_used > 0:
        try:
            record_agent_token_usage(
                db,
                tenant_id=tenant.id,
                agent_preset_id=routing.agent_id.value,
                channel=channel or "embed",
                tokens_used=reply.tokens_used,
                profile=profile if project is not None else None,
            )
        except Exception:
            logger.debug("agent token usage record failed", exc_info=True)

    if routing:
        snapshot = dict(reply.analysis_snapshot or {})
        snapshot["_routing"] = routing.to_dict()
        if agent_profile_id:
            snapshot["_routing"]["agent_profile_id"] = str(agent_profile_id)
        reply.analysis_snapshot = snapshot

    return reply
