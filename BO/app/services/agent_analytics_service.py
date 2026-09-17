"""Mixed-channel agent analytics (Phase 4)."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.agent_escalation_log import AgentEscalationLog
from app.models.agent_usage_log import AgentUsageLog
from app.models.conversation_routing_log import ConversationRoutingLog
from app.models.tool_invocation_log import ToolInvocationLog
from app.models.voice_routing_log import VoiceRoutingLog
from app.services.agent_feature_keys import AGENT_MODULE_CATALOG


def _since_days(days: int) -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=days)


def agent_usage_summary(
    db: Session,
    *,
    tenant_id: uuid.UUID | None = None,
    days: int = 30,
) -> dict[str, Any]:
    """Aggregate routing, voice, tool, and escalation counts per agent preset."""
    since = _since_days(days)
    period = datetime.now(timezone.utc).strftime("%Y-%m")

    chat_q = db.query(
        ConversationRoutingLog.agent_preset_id,
        func.count(ConversationRoutingLog.id),
    ).filter(ConversationRoutingLog.created_at >= since)
    if tenant_id:
        chat_q = chat_q.filter(ConversationRoutingLog.tenant_id == tenant_id)
    chat_counts = dict(chat_q.group_by(ConversationRoutingLog.agent_preset_id).all())

    voice_q = db.query(
        VoiceRoutingLog.agent_preset_id,
        func.count(VoiceRoutingLog.id),
    ).filter(VoiceRoutingLog.created_at >= since)
    if tenant_id:
        voice_q = voice_q.filter(VoiceRoutingLog.tenant_id == tenant_id)
    voice_counts = dict(voice_q.group_by(VoiceRoutingLog.agent_preset_id).all())

    tool_q = (
        db.query(
            ToolInvocationLog.agent_preset_id,
            ToolInvocationLog.tool_name,
            func.count(ToolInvocationLog.id),
        )
        .filter(ToolInvocationLog.created_at >= since)
    )
    if tenant_id:
        tool_q = tool_q.filter(ToolInvocationLog.tenant_id == tenant_id)
    tool_rows = tool_q.group_by(ToolInvocationLog.agent_preset_id, ToolInvocationLog.tool_name).all()

    fail_q = (
        db.query(
            ToolInvocationLog.agent_preset_id,
            func.count(ToolInvocationLog.id),
        )
        .filter(ToolInvocationLog.created_at >= since, ToolInvocationLog.success.is_(False))
    )
    if tenant_id:
        fail_q = fail_q.filter(ToolInvocationLog.tenant_id == tenant_id)
    tool_failures = dict(fail_q.group_by(ToolInvocationLog.agent_preset_id).all())

    esc_q = db.query(
        AgentEscalationLog.to_agent_preset_id,
        func.count(AgentEscalationLog.id),
    ).filter(AgentEscalationLog.created_at >= since)
    if tenant_id:
        esc_q = esc_q.filter(AgentEscalationLog.tenant_id == tenant_id)
    escalation_counts = dict(esc_q.group_by(AgentEscalationLog.to_agent_preset_id).all())

    usage_q = db.query(AgentUsageLog).filter(AgentUsageLog.period_month == period)
    if tenant_id:
        usage_q = usage_q.filter(AgentUsageLog.tenant_id == tenant_id)
    token_usage = {
        r.agent_preset_id: {"tokens_used": r.tokens_used, "message_count": r.message_count}
        for r in usage_q.all()
    }

    tool_by_agent: dict[str, dict[str, int]] = {}
    for preset_id, tool_name, count in tool_rows:
        pid = preset_id or "unknown"
        tool_by_agent.setdefault(pid, {})[tool_name] = int(count or 0)

    agents: list[dict[str, Any]] = []
    for _fk, label, _desc, preset_id in AGENT_MODULE_CATALOG:
        agents.append(
            {
                "preset_id": preset_id,
                "name": label,
                "chat_routes": int(chat_counts.get(preset_id, 0)),
                "voice_routes": int(voice_counts.get(preset_id, 0)),
                "escalations_received": int(escalation_counts.get(preset_id, 0)),
                "tools": tool_by_agent.get(preset_id, {}),
                "tool_failures": int(tool_failures.get(preset_id, 0)),
                "tokens_used_month": token_usage.get(preset_id, {}).get("tokens_used", 0),
                "messages_month": token_usage.get(preset_id, {}).get("message_count", 0),
            }
        )

    return {
        "period_days": days,
        "period_month": period,
        "tenant_id": str(tenant_id) if tenant_id else None,
        "agents": agents,
        "totals": {
            "chat_routes": sum(chat_counts.values()),
            "voice_routes": sum(voice_counts.values()),
            "escalations": sum(escalation_counts.values()),
            "tool_invocations": sum(sum(t.values()) for t in tool_by_agent.values()),
        },
    }


def intent_distribution(
    db: Session,
    *,
    tenant_id: uuid.UUID | None = None,
    chat_project_id: uuid.UUID | None = None,
    days: int = 30,
) -> dict[str, Any]:
    since = _since_days(days)
    q = db.query(
        ConversationRoutingLog.intent,
        func.count(ConversationRoutingLog.id),
    ).filter(ConversationRoutingLog.created_at >= since)
    if chat_project_id:
        q = q.filter(ConversationRoutingLog.chat_project_id == chat_project_id)
    elif tenant_id:
        q = q.filter(ConversationRoutingLog.tenant_id == tenant_id)
    rows = q.group_by(ConversationRoutingLog.intent).all()
    return {
        "period_days": days,
        "intents": {intent: int(count) for intent, count in rows},
        "total": sum(int(c) for _, c in rows),
    }
