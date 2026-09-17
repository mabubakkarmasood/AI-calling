"""Cross-agent escalation: shop → support handoff (Phase 4)."""
from __future__ import annotations

import logging
import uuid
from typing import TYPE_CHECKING

from sqlalchemy.orm import Session

from app.models.agent_escalation_log import AgentEscalationLog
from app.models.conversation_routing_log import ConversationRoutingLog
from app.services.chat_orchestrator.intent_router import _has_support_signal
from app.services.chat_orchestrator.models import ChatAgentId, ChatIntent, ChatRoutingDecision

if TYPE_CHECKING:
    from uuid import UUID

logger = logging.getLogger(__name__)

_ESCALATION_TARGETS = {
    "ecommerce_order_taker": "customer_support",
}


def _last_routing_for_conversation(db: Session, conversation_id: UUID) -> ConversationRoutingLog | None:
    return (
        db.query(ConversationRoutingLog)
        .filter(ConversationRoutingLog.conversation_id == conversation_id)
        .order_by(ConversationRoutingLog.created_at.desc())
        .first()
    )


def maybe_escalate_routing(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    chat_project_id: uuid.UUID,
    conversation_id: uuid.UUID,
    channel: str,
    message: str,
    routing: ChatRoutingDecision,
) -> ChatRoutingDecision:
    """Re-route shop thread to support when customer raises a support issue."""
    if routing.intent in (ChatIntent.SUPPORT, ChatIntent.MIXED, ChatIntent.SMALLTALK):
        return routing

    text = (message or "").strip()
    if not _has_support_signal(text):
        return routing

    last = _last_routing_for_conversation(db, conversation_id)
    from_agent = routing.agent_id.value
    if last and last.agent_preset_id:
        from_agent = last.agent_preset_id

    to_agent = _ESCALATION_TARGETS.get(from_agent)
    if not to_agent:
        return routing

    escalated = ChatRoutingDecision(
        intent=ChatIntent.SUPPORT,
        agent_id=ChatAgentId.CUSTOMER_SUPPORT,
        confidence=max(routing.confidence, 0.9),
        reason="shop_to_support_escalation",
        catalog_allowed=False,
        kb_allowed=True,
        source="escalation",
        entitled_agents=list(routing.entitled_agents),
    )

    try:
        db.add(
            AgentEscalationLog(
                id=uuid.uuid4(),
                tenant_id=tenant_id,
                chat_project_id=chat_project_id,
                conversation_id=conversation_id,
                channel=channel,
                from_agent_preset_id=from_agent,
                to_agent_preset_id=to_agent,
                trigger_message=text[:500],
                reason="shop_to_support_escalation",
                metadata_json={"prior_intent": routing.intent.value},
            )
        )
        db.commit()
    except Exception:
        logger.debug("agent escalation log failed", exc_info=True)
        db.rollback()

    logger.info(
        "AGENT_ESCALATE from=%s to=%s conversation=%s reason=shop_to_support",
        from_agent,
        to_agent,
        conversation_id,
    )
    return escalated


def list_escalation_logs(
    db: Session,
    *,
    tenant_id: uuid.UUID | None = None,
    conversation_id: uuid.UUID | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[dict]:
    q = db.query(AgentEscalationLog).order_by(AgentEscalationLog.created_at.desc())
    if conversation_id:
        q = q.filter(AgentEscalationLog.conversation_id == conversation_id)
    elif tenant_id:
        q = q.filter(AgentEscalationLog.tenant_id == tenant_id)
    rows = q.offset(offset).limit(min(limit, 200)).all()
    return [
        {
            "id": str(r.id),
            "tenant_id": str(r.tenant_id),
            "conversation_id": str(r.conversation_id) if r.conversation_id else None,
            "channel": r.channel,
            "from_agent": r.from_agent_preset_id,
            "to_agent": r.to_agent_preset_id,
            "reason": r.reason,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]
