"""Routing models for chat orchestrator (Phase 1)."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class ChatIntent(str, Enum):
    SUPPORT = "support"
    SHOP = "shop"
    MIXED = "mixed"
    SMALLTALK = "smalltalk"
    CLARIFY = "clarify"


class ChatAgentId(str, Enum):
    CUSTOMER_SUPPORT = "customer_support"
    ECOMMERCE_ORDER_TAKER = "ecommerce_order_taker"


@dataclass
class ChatRoutingDecision:
    """Output of the intent router — drives tool access and reply policy."""

    intent: ChatIntent
    agent_id: ChatAgentId
    confidence: float
    reason: str
    catalog_allowed: bool = False
    kb_allowed: bool = True
    source: str = "rules"  # rules | entitlement
    entitled_agents: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "intent": self.intent.value,
            "agent_id": self.agent_id.value,
            "confidence": round(self.confidence, 3),
            "reason": self.reason,
            "catalog_allowed": self.catalog_allowed,
            "kb_allowed": self.kb_allowed,
            "source": self.source,
            "entitled_agents": list(self.entitled_agents),
        }

    @property
    def routing_intent(self) -> str:
        """Value passed into support_chat_service routing hooks."""
        return self.intent.value
