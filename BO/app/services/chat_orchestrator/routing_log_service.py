"""Persist orchestrator routing decisions."""
from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.models.conversation_routing_log import ConversationRoutingLog
from app.services.chat_orchestrator.models import ChatRoutingDecision


def log_routing_decision(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    chat_project_id: uuid.UUID,
    channel: str,
    message: str,
    routing: ChatRoutingDecision,
    conversation_id: uuid.UUID | None = None,
    customer_message_id: uuid.UUID | None = None,
    agent_profile_id: uuid.UUID | None = None,
    routing_payload_override: dict[str, Any] | None = None,
) -> ConversationRoutingLog:
    row = ConversationRoutingLog(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        chat_project_id=chat_project_id,
        conversation_id=conversation_id,
        customer_message_id=customer_message_id,
        channel=channel,
        message_preview=(message or "")[:500],
        intent=routing.intent.value,
        agent_preset_id=routing.agent_id.value,
        agent_profile_id=agent_profile_id,
        confidence=routing.confidence,
        reason=routing.reason[:120] if routing.reason else None,
        routing_payload=routing_payload_override or routing.to_dict(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def list_routing_logs(
    db: Session,
    *,
    chat_project_id: uuid.UUID | None = None,
    tenant_id: uuid.UUID | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[dict[str, Any]]:
    q = db.query(ConversationRoutingLog).order_by(ConversationRoutingLog.created_at.desc())
    if chat_project_id:
        q = q.filter(ConversationRoutingLog.chat_project_id == chat_project_id)
    elif tenant_id:
        q = q.filter(ConversationRoutingLog.tenant_id == tenant_id)
    rows = q.offset(offset).limit(min(limit, 200)).all()
    return [
        {
            "id": str(r.id),
            "tenant_id": str(r.tenant_id),
            "chat_project_id": str(r.chat_project_id),
            "conversation_id": str(r.conversation_id) if r.conversation_id else None,
            "channel": r.channel,
            "message_preview": r.message_preview,
            "intent": r.intent,
            "agent_preset_id": r.agent_preset_id,
            "agent_profile_id": str(r.agent_profile_id) if r.agent_profile_id else None,
            "confidence": r.confidence,
            "reason": r.reason,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


def list_tool_invocation_logs(
    db: Session,
    *,
    chat_project_id: uuid.UUID | None = None,
    tenant_id: uuid.UUID | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[dict[str, Any]]:
    from app.models.tool_invocation_log import ToolInvocationLog

    q = db.query(ToolInvocationLog).order_by(ToolInvocationLog.created_at.desc())
    if chat_project_id:
        q = q.filter(ToolInvocationLog.chat_project_id == chat_project_id)
    elif tenant_id:
        q = q.filter(ToolInvocationLog.tenant_id == tenant_id)
    rows = q.offset(offset).limit(min(limit, 200)).all()
    return [
        {
            "id": str(r.id),
            "tool_name": r.tool_name,
            "source": r.source,
            "success": r.success,
            "latency_ms": r.latency_ms,
            "agent_preset_id": r.agent_preset_id,
            "error_message": r.error_message,
            "request_summary": r.request_summary,
            "response_summary": r.response_summary,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]
