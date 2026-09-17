"""Per-agent token budget tracking and enforcement (Phase 4)."""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models.agent_profile import AgentProfile
from app.models.agent_usage_log import AgentUsageLog

logger = logging.getLogger(__name__)

_BUDGET_EXCEEDED_REPLY = (
    "This AI agent has reached its monthly usage limit. "
    "Please contact the business directly for assistance."
)


@dataclass
class AgentBudgetStatus:
    allowed: bool
    budget: int | None
    used: int
    remaining: int | None
    period_month: str


def _current_period() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m")


def _resolve_budget(profile: AgentProfile | None) -> int | None:
    if profile is None:
        return None
    budget = getattr(profile, "monthly_token_budget", None)
    if budget is None or budget <= 0:
        return None
    return int(budget)


def get_agent_budget_status(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    agent_preset_id: str,
    channel: str,
    profile: AgentProfile | None,
) -> AgentBudgetStatus:
    period = _current_period()
    budget = _resolve_budget(profile)
    row = (
        db.query(AgentUsageLog)
        .filter(
            AgentUsageLog.tenant_id == tenant_id,
            AgentUsageLog.agent_preset_id == agent_preset_id,
            AgentUsageLog.channel == channel,
            AgentUsageLog.period_month == period,
        )
        .first()
    )
    used = int(row.tokens_used if row else 0)
    if budget is None:
        return AgentBudgetStatus(
            allowed=True,
            budget=None,
            used=used,
            remaining=None,
            period_month=period,
        )
    remaining = max(0, budget - used)
    return AgentBudgetStatus(
        allowed=remaining > 0,
        budget=budget,
        used=used,
        remaining=remaining,
        period_month=period,
    )


def check_agent_budget_allowed(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    agent_preset_id: str,
    channel: str,
    profile: AgentProfile | None,
) -> bool:
    return get_agent_budget_status(
        db,
        tenant_id=tenant_id,
        agent_preset_id=agent_preset_id,
        channel=channel,
        profile=profile,
    ).allowed


def record_agent_token_usage(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    agent_preset_id: str,
    channel: str,
    tokens_used: int,
    profile: AgentProfile | None = None,
) -> None:
    if tokens_used <= 0:
        return
    period = _current_period()
    row = (
        db.query(AgentUsageLog)
        .filter(
            AgentUsageLog.tenant_id == tenant_id,
            AgentUsageLog.agent_preset_id == agent_preset_id,
            AgentUsageLog.channel == channel,
            AgentUsageLog.period_month == period,
        )
        .first()
    )
    if row:
        row.tokens_used = int(row.tokens_used or 0) + tokens_used
        row.message_count = int(row.message_count or 0) + 1
        row.updated_at = datetime.utcnow()
        if profile and row.agent_profile_id is None:
            row.agent_profile_id = profile.id
    else:
        db.add(
            AgentUsageLog(
                id=uuid.uuid4(),
                tenant_id=tenant_id,
                agent_profile_id=profile.id if profile else None,
                agent_preset_id=agent_preset_id,
                channel=channel,
                period_month=period,
                tokens_used=tokens_used,
                message_count=1,
            )
        )
    try:
        db.commit()
    except Exception:
        logger.debug("agent usage log failed", exc_info=True)
        db.rollback()


def budget_exceeded_reply() -> str:
    return _BUDGET_EXCEEDED_REPLY
