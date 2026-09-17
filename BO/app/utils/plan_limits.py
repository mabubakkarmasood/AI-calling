"""
Resolve per-package call/document limits from builder_line_items + feature_limits.

Legacy columns max_calls_per_month / max_documents must stay in sync so billing UI
and admin cards match enforcement (usage_service).
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

# Features that must not receive inventory caps from builder data_limit (flat / unlimited usage).
_BUILDER_SKIP_DATA_LIMIT_KEYS = frozenset({"ecommerce_orders"})

# Default unit labels for feature_limits JSON (align with frontend FEATURE_LIMIT_UNITS).
_VOICE_FEATURES = frozenset({"outbound_calling", "inbound_calling", "ivr_mode"})


_DEFAULT_LIMIT_UNITS: Dict[str, str] = {
    "outbound_calling": "calls",
    "inbound_calling": "calls",
    "lead_management": "leads",
    "campaigns": "campaigns",
    "follow_up_calls": "calls",
    "whatsapp": "messages",
    "bulk_email": "emails",
    "knowledge_base_calling": "documents",
    "knowledge_base_chat": "documents",
    "csv_import": "imports",
    "lists": "lists",
    "products_catalog": "products",
    "agent_marketing_pro": "tokens",
    "agent_cold_caller": "tokens",
    "agent_warm_outreach": "tokens",
    "agent_consultant": "tokens",
    "agent_sales_ace": "tokens",
    "agent_executive": "tokens",
    "agent_customer_support": "tokens",
    "agent_ecommerce_order_taker": "tokens",
}


def merge_feature_limits_from_builder(
    builder_line_items: Optional[List[Dict[str, Any]]],
    feature_limits: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Builder line `data_limit` is the source of truth for per-feature caps.
    Stale `feature_limits` values (e.g. 500) must not override edited line limits (467).

    When the package builder has at least one line, only features listed there exist on the
    package - stray keys in `feature_limits` are ignored so unassigned modules do not grant limits.
    """
    bl = builder_line_items or []
    fl = feature_limits or {}
    if bl:
        out: Dict[str, Any] = {}
        for item in bl:
            fk = item.get("feature_key")
            if not fk or fk in _BUILDER_SKIP_DATA_LIMIT_KEYS:
                continue
            dl = item.get("data_limit")
            if dl is not None and int(dl) > 0:
                prev = fl.get(fk) if isinstance(fl.get(fk), dict) else {}
                unit = _limit_unit_for_builder_line(item, fk, prev.get("unit"))
                out[fk] = {"value": int(dl), "unit": unit}
        return out

    out = dict(fl)
    for item in bl:
        fk = item.get("feature_key")
        if not fk:
            continue
        dl = item.get("data_limit")
        if dl is not None and int(dl) > 0:
            prev = out.get(fk) if isinstance(out.get(fk), dict) else {}
            unit = _limit_unit_for_builder_line(item, fk, prev.get("unit"))
            out[fk] = {"value": int(dl), "unit": unit}
        elif fk in out:
            del out[fk]
    return out


def _limit_unit_for_builder_line(
    item: Dict[str, Any],
    feature_key: str,
    fallback_unit: Optional[str] = None,
) -> str:
    """Resolve limit unit from builder line (data_limit_unit + price_unit)."""
    dlu = (item.get("data_limit_unit") or "").strip().lower()
    if dlu in ("minutes", "minute", "min"):
        return "minutes"
    if dlu in ("calls", "call"):
        return "calls"
    if dlu in ("documents", "document", "docs"):
        return "documents"
    if dlu in ("tokens", "token"):
        return "tokens"
    pu = (item.get("price_unit") or "").strip().lower()
    if pu == "per_minute":
        return "minutes"
    if pu == "per_call":
        return "calls"
    if pu == "per_unit" and feature_key in ("knowledge_base_calling", "knowledge_base_chat"):
        return "documents"
    if pu == "per_unit" and feature_key.startswith("agent_"):
        return "tokens"
    if fallback_unit:
        return str(fallback_unit)
    return _DEFAULT_LIMIT_UNITS.get(feature_key, "units")


def get_builder_line_for_feature(plan_data: dict, feature_key: str) -> Optional[Dict[str, Any]]:
    for item in plan_data.get("builder_line_items") or []:
        if item.get("feature_key") == feature_key:
            return item if isinstance(item, dict) else None
    return None


def feature_limit_unit(plan_data: dict, feature_key: str) -> str:
    """Unit for enforcing/displaying a feature cap (calls, minutes, ...)."""
    item = get_builder_line_for_feature(plan_data, feature_key)
    if item:
        return _limit_unit_for_builder_line(item, feature_key)
    fl = (plan_data.get("feature_limits") or {}).get(feature_key)
    if isinstance(fl, dict):
        u = (fl.get("unit") or "").strip().lower()
        if u in ("minutes", "minute", "min"):
            return "minutes"
        if u in ("calls", "call"):
            return "calls"
        if u:
            return u
    return _DEFAULT_LIMIT_UNITS.get(feature_key, "units")


def is_minute_metered_voice(plan_data: dict, feature_key: str) -> bool:
    return feature_key in _VOICE_FEATURES and feature_limit_unit(plan_data, feature_key) == "minutes"


def get_feature_limit_from_plan(plan_data: dict, feature_key: str) -> Optional[int]:
    """
    Per-feature data_limit from builder_line_items or feature_limits.
    Returns None if unlimited / not set.
    """
    for item in plan_data.get("builder_line_items") or []:
        if item.get("feature_key") == feature_key:
            dl = item.get("data_limit")
            if dl is not None and int(dl) > 0:
                return int(dl)
    fl = (plan_data.get("feature_limits") or {}).get(feature_key)
    if fl:
        if isinstance(fl, dict):
            monthly = fl.get("monthly_value")
            if monthly is not None:
                try:
                    mv = int(monthly)
                    if mv > 0:
                        return mv
                except (TypeError, ValueError):
                    pass
        val = fl.get("value") if isinstance(fl, dict) else fl
        if val and int(val) > 0:
            return int(val)
    return None


def effective_max_calls_per_month(plan_data: dict) -> int:
    """Display/enforcement-aligned cap for outbound calls."""
    base = int(plan_data.get("max_calls_per_month") or 0)
    cap = get_feature_limit_from_plan(plan_data, "outbound_calling")
    if cap is not None:
        return cap if base == 0 else min(base, cap)
    return base


def effective_max_documents(plan_data: dict) -> int:
    """Display/enforcement-aligned cap for KB documents (calling + chat KB lines)."""
    base = int(plan_data.get("max_documents") or 0)
    cap_k = get_feature_limit_from_plan(plan_data, "knowledge_base_calling")
    cap_c = get_feature_limit_from_plan(plan_data, "knowledge_base_chat")
    caps = [c for c in (cap_k, cap_c) if c is not None]
    cap = max(caps) if caps else None
    if cap is not None:
        return cap if base == 0 else min(base, cap)
    return base


def persist_legacy_limits(
    builder_line_items: Optional[List[Dict[str, Any]]],
    feature_limits: Optional[Dict[str, Any]],
    requested_calls: int,
    requested_docs: int,
) -> tuple[int, int]:
    """
    Values to store on Plan.max_calls_per_month / max_documents.
    Builder overrides win when a limit is set for that feature; otherwise use requested (form) values.
    """
    combined: dict = {
        "builder_line_items": builder_line_items or [],
        "feature_limits": feature_limits or {},
        "max_calls_per_month": 0,
        "max_documents": 0,
    }
    c = get_feature_limit_from_plan(combined, "outbound_calling")
    d_k = get_feature_limit_from_plan(combined, "knowledge_base_calling")
    d_c = get_feature_limit_from_plan(combined, "knowledge_base_chat")
    doc_caps = [x for x in (d_k, d_c) if x is not None]
    d = max(doc_caps) if doc_caps else None

    out_calls = c if c is not None else int(requested_calls or 0)
    out_docs = d if d is not None else int(requested_docs or 0)
    return out_calls, out_docs


def enrich_plan_dict(plan: dict) -> dict:
    """Attach effective limits for API consumers (billing, admin)."""
    out = dict(plan)
    out["feature_limits"] = merge_feature_limits_from_builder(
        out.get("builder_line_items"),
        out.get("feature_limits"),
    )
    out["max_calls_per_month"] = effective_max_calls_per_month({**plan, "feature_limits": out["feature_limits"]})
    out["max_documents"] = effective_max_documents({**plan, "feature_limits": out["feature_limits"]})
    return out
