"""Rule-based intent router for embed + WhatsApp chat (Phase 1)."""
from __future__ import annotations

import re
from typing import TYPE_CHECKING

from app.services.chat_orchestrator.channel_constants import VOICE_ONLY_PRESETS
from app.services.chat_orchestrator.models import (
    ChatAgentId,
    ChatIntent,
    ChatRoutingDecision,
)

if TYPE_CHECKING:
    from app.models.chat_project import ChatProject
    from app.models.tenant import Tenant
    from sqlalchemy.orm import Session

# Expanded support markers (payment, orders, account - not in legacy policy regex).
_SUPPORT_MARKER_RE = re.compile(
    r"\b("
    r"payment|payments|pay(?:ment)?\s+failed|billing|charged?|charge|invoice|refund|"
    r"money\s+back|return\s+policy|returns?|exchange|warranty|shipping|delivery|"
    r"track(?:ing)?\s+(?:my\s+)?order|order\s+status|where\s+is\s+my\s+order|"
    r"cancel(?:lation)?|damaged|wrong\s+item|missing\s+item|not\s+received|"
    r"login|log\s+in|sign\s+in|password|account|help|support|complaint|"
    r"problem|issue|not\s+working|broken|defective|contact\s+(?:us|support)|"
    r"customer\s+service|live\s+agent|human|speak\s+to|talk\s+to\s+(?:someone|a\s+person)|"
    r"store\s+hours|opening\s+hours|hours\s+of\s+operation|when\s+(?:are\s+you|do\s+you)\s+open"
    r")\b",
    re.I,
)

_SHOP_MARKER_RE = re.compile(
    r"\b("
    r"show\s+me|looking\s+for|do\s+you\s+(?:have|sell|carry)|you\s+sell|any\s+\w+\s+for|"
    r"want\s+to\s+buy|need\s+(?:a|an|some)|how\s+much|price\s+of|in\s+stock|"
    r"available\s+in|what\s+do\s+you\s+sell|add\s+to\s+cart|buy\s+now|"
    r"show\s+more|more\s+options|different\s+options|other\s+options|see\s+more|"
    r"catalog|catalogue|products?|browse|shop|menu|inventory"
    r")\b",
    re.I,
)

_SMALLTALK_RE = re.compile(
    r"^(?:"
    r"hi|hello|hey|hiya|good\s+(?:morning|afternoon|evening)|"
    r"thanks?|thank\s+you|thx|ok(?:ay)?|cool|great|nice|"
    r"bye|goodbye|see\s+you|take\s+care"
    r")[\s!.?]*$",
    re.I,
)

_QUESTION_RE = re.compile(
    r"(?:\?|\b(?:how|what|when|where|why|who|can|could|would|should|is|are|do|does|did|will)\b)",
    re.I,
)

_SHOW_MORE_RE = re.compile(
    r"\b(show\s+more|more\s+options|different\s+options|other\s+options|"
    r"see\s+more|anything\s+else|other\s+choices|more\s+products)\b",
    re.I,
)

_SEARCH_STOPWORDS = frozenset({
    "a", "an", "the", "and", "or", "for", "to", "in", "on", "at", "my", "me", "i",
    "is", "it", "of", "do", "you", "we", "us", "am", "are", "was", "be", "have",
    "has", "had", "this", "that", "with", "from", "about", "please", "need", "want",
})


def _has_support_signal(text: str) -> bool:
    return bool(_SUPPORT_MARKER_RE.search(text))


def _has_shop_signal(text: str) -> bool:
    return bool(_SHOP_MARKER_RE.search(text))


def _looks_like_bare_product_query(text: str) -> bool:
    """Short product-like utterance without question framing."""
    if "?" in text:
        return False
    words = re.findall(r"[a-z0-9]+", text.lower())
    if not words or len(words) > 5:
        return False
    if words[0] in {"how", "what", "when", "where", "why", "who", "can", "could", "is", "are", "do", "does"}:
        return False
    if _has_support_signal(text):
        return False
    return any(
        w not in _SEARCH_STOPWORDS and len(w) >= 3 for w in words
    )


def _is_smalltalk(text: str) -> bool:
    return bool(_SMALLTALK_RE.match(text.strip()))


def has_support_signal(text: str) -> bool:
    """Whether a message carries support / account / order-issue wording."""
    return _has_support_signal((text or "").strip())


def message_suggests_catalog_search(text: str, *, catalog_linked: bool = True) -> bool:
    """Whether plain text should trigger catalog search (chat router + WhatsApp vision)."""
    if not catalog_linked:
        return False
    normalized = (text or "").strip()
    if not normalized or _is_smalltalk(normalized):
        return False
    support = _has_support_signal(normalized)
    shop = _has_shop_signal(normalized)
    bare_product = _looks_like_bare_product_query(normalized)
    explicit_product_ask = bool(
        re.search(
            r"\b(do\s+you\s+(?:have|sell|carry)|you\s+sell|show\s+me|looking\s+for|want\s+to\s+buy)\b",
            normalized,
            re.I,
        )
    )
    if support and not explicit_product_ask and not bare_product:
        return False
    if shop or bare_product or explicit_product_ask:
        return True
    return False


def _resolve_entitled_agents(tenant: Tenant, db: Session) -> list[str]:
    from app.services.agent_entitlements import allowed_preset_ids_for_tenant

    return allowed_preset_ids_for_tenant(tenant, db)


def route_chat_message(
    message: str,
    *,
    tenant: Tenant,
    project: ChatProject,
    db: Session,
    channel: str = "embed",
) -> ChatRoutingDecision:
    """Classify intent and pick specialist agent for embed / WhatsApp chat."""
    text = (message or "").strip()
    catalog_linked = bool(project.use_products_enabled and project.product_project_id)
    entitled = _resolve_entitled_agents(tenant, db)

    # Phase 3: voice-only presets never apply on chat channels.
    project_preset = (getattr(project, "agent_voice_preset", None) or "").strip()
    if project_preset in VOICE_ONLY_PRESETS:
        project_preset = ""

    shop_entitled = (
        "ecommerce_order_taker" in entitled
        or "customer_support" in entitled
        or not entitled  # legacy / full access tenants
    )

    if _is_smalltalk(text):
        return ChatRoutingDecision(
            intent=ChatIntent.SMALLTALK,
            agent_id=ChatAgentId.CUSTOMER_SUPPORT,
            confidence=0.95,
            reason="smalltalk_pattern",
            catalog_allowed=False,
            kb_allowed=False,
            entitled_agents=entitled,
        )

    support = _has_support_signal(text)
    shop = _has_shop_signal(text) or _looks_like_bare_product_query(text)
    if _SHOW_MORE_RE.search(text) and catalog_linked:
        shop = True

    if support and shop:
        intent = ChatIntent.MIXED
        agent = ChatAgentId.CUSTOMER_SUPPORT
        reason = "support_and_shop_signals"
        confidence = 0.88
    elif support:
        intent = ChatIntent.SUPPORT
        agent = ChatAgentId.CUSTOMER_SUPPORT
        reason = "support_signal"
        confidence = 0.92
    elif shop and catalog_linked and shop_entitled:
        intent = ChatIntent.SHOP
        agent = ChatAgentId.ECOMMERCE_ORDER_TAKER
        reason = "shop_signal"
        confidence = 0.9
    elif shop and not catalog_linked:
        intent = ChatIntent.SUPPORT
        agent = ChatAgentId.CUSTOMER_SUPPORT
        reason = "shop_intent_no_catalog"
        confidence = 0.75
    elif _QUESTION_RE.search(text):
        intent = ChatIntent.SUPPORT
        agent = ChatAgentId.CUSTOMER_SUPPORT
        reason = "question_framing_default_support"
        confidence = 0.7
    elif catalog_linked and _looks_like_bare_product_query(text):
        intent = ChatIntent.SHOP
        agent = ChatAgentId.ECOMMERCE_ORDER_TAKER
        reason = "bare_product_query"
        confidence = 0.85
    else:
        intent = ChatIntent.SUPPORT
        agent = ChatAgentId.CUSTOMER_SUPPORT
        reason = "default_support"
        confidence = 0.6

    catalog_allowed = catalog_linked and intent in (ChatIntent.SHOP, ChatIntent.MIXED)
    kb_allowed = intent in (ChatIntent.SUPPORT, ChatIntent.MIXED, ChatIntent.CLARIFY)

    return ChatRoutingDecision(
        intent=intent,
        agent_id=agent,
        confidence=confidence,
        reason=reason,
        catalog_allowed=catalog_allowed,
        kb_allowed=kb_allowed,
        entitled_agents=entitled,
    )
