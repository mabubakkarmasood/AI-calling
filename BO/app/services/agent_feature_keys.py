"""Map AI voice presets to billable agent feature module keys."""
from __future__ import annotations

from typing import Dict, FrozenSet, List, Optional, Sequence, Tuple

# preset id (tenant.agent_voice_preset) -> package feature key
PRESET_TO_AGENT_FEATURE: Dict[str, str] = {
    "marketing_pro": "agent_marketing_pro",
    "cold_caller": "agent_cold_caller",
    "warm_outreach": "agent_warm_outreach",
    "consultant": "agent_consultant",
    "sales_ace": "agent_sales_ace",
    "executive": "agent_executive",
    "customer_support": "agent_customer_support",
    "ecommerce_order_taker": "agent_ecommerce_order_taker",
}

AGENT_FEATURE_KEYS: Tuple[str, ...] = tuple(PRESET_TO_AGENT_FEATURE.values())

AGENT_FEATURE_KEY_SET: FrozenSet[str] = frozenset(AGENT_FEATURE_KEYS)

# (feature_key, label, description, preset_id) - mirrors agent_voices.py personas
AGENT_MODULE_CATALOG: Tuple[Tuple[str, str, str, str], ...] = (
    (
        "agent_marketing_pro",
        "Marketing Pro Agent",
        "Fast, intelligent B2B marketing voice agent (OpenAI voice: shimmer)",
        "marketing_pro",
    ),
    (
        "agent_cold_caller",
        "Cold Caller Agent",
        "Confident, direct cold-calling voice agent (OpenAI voice: echo)",
        "cold_caller",
    ),
    (
        "agent_warm_outreach",
        "Warm Outreach Agent",
        "Friendly follow-up and warm-lead voice agent (OpenAI voice: coral)",
        "warm_outreach",
    ),
    (
        "agent_consultant",
        "Consultant Agent",
        "Authoritative consultant voice for complex sales (OpenAI voice: echo)",
        "consultant",
    ),
    (
        "agent_sales_ace",
        "Sales Ace Agent",
        "Energetic, persuasive top-performer voice agent (OpenAI voice: coral)",
        "sales_ace",
    ),
    (
        "agent_executive",
        "Executive Brief Agent",
        "Polished C-level briefing voice agent (OpenAI voice: sage)",
        "executive",
    ),
    (
        "agent_customer_support",
        "Customer Support Agent",
        "Patient support voice agent for chat and inbound (OpenAI voice: coral)",
        "customer_support",
    ),
    (
        "agent_ecommerce_order_taker",
        "Ecommerce Order Taker Agent",
        "Product-focused order-taking voice agent (OpenAI voice: shimmer)",
        "ecommerce_order_taker",
    ),
)

LEGACY_ALL_AGENTS_FEATURE = "custom_voice_preset"


def is_agent_feature_key(feature_key: str) -> bool:
    return feature_key in AGENT_FEATURE_KEY_SET


def feature_key_for_preset(preset_id: Optional[str]) -> Optional[str]:
    if not preset_id:
        return None
    return PRESET_TO_AGENT_FEATURE.get(str(preset_id).strip())


def preset_id_for_feature_key(feature_key: str) -> Optional[str]:
    for pid, fk in PRESET_TO_AGENT_FEATURE.items():
        if fk == feature_key:
            return pid
    return None


def resolve_allowed_agent_feature_keys(plan_features: Optional[Sequence[str]]) -> FrozenSet[str]:
    """Feature keys for agent presets entitled on a plan (legacy bundle grants all)."""
    feats = set(plan_features or [])
    if LEGACY_ALL_AGENTS_FEATURE in feats:
        return AGENT_FEATURE_KEY_SET
    return frozenset(f for f in feats if f in AGENT_FEATURE_KEY_SET)


def tenant_allowed_preset_ids(plan_features: Optional[Sequence[str]]) -> List[str]:
    allowed = resolve_allowed_agent_feature_keys(plan_features)
    return [pid for pid, fk in PRESET_TO_AGENT_FEATURE.items() if fk in allowed]


def validate_preset_entitled(preset_id: Optional[str], plan_features: Optional[Sequence[str]]) -> bool:
    fk = feature_key_for_preset(preset_id)
    if not fk:
        return False
    return fk in resolve_allowed_agent_feature_keys(plan_features)
