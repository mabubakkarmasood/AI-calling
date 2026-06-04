"""
Usage-log package pool $ estimate (mirrors frontend computeUsageLogPackagePoolMoney).

Pool = sum of positive builder sell_price on capped feature rows; weights = sell else
frozen module base_price_usd (else tiny epsilon). Each feature slice is prorated by
used/limit and remaining/limit.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Mapping, Optional, Tuple

_DEFAULT_LIMIT_UNITS: Dict[str, str] = {
    "outbound_calling": "calls",
    "inbound_calling": "calls",
    "lead_management": "leads",
    "campaigns": "campaigns",
    "whatsapp": "messages",
    "bulk_email": "emails",
    "knowledge_base_calling": "tokens",
    "knowledge_base_chat": "tokens",
    "csv_import": "imports",
    "lists": "lists",
}


def _num(v: Any) -> Optional[float]:
    if v is None or v == "":
        return None
    try:
        x = float(v)
        if not math.isfinite(x):
            return None
        return x
    except (TypeError, ValueError):
        return None


_SKIP_AGGREGATE_ONLY_FEATURES = frozenset(
    {"outbound_calling", "inbound_calling", "knowledge_base_calling", "knowledge_base_chat"}
)


def used_for_limit_unit(unit: str, cu: Mapping[str, Any], feature_key: str) -> Optional[int]:
    u = (unit or "").lower().strip()
    if feature_key in ("outbound_calling", "inbound_calling"):
        return int(cu.get("calls_used") or 0)
    if feature_key in ("knowledge_base_calling", "knowledge_base_chat"):
        return int(cu.get("tokens_used") or 0)

    feats = cu.get("features")
    if isinstance(feats, dict) and feature_key and feature_key not in _SKIP_AGGREGATE_ONLY_FEATURES:
        if feature_key in feats:
            raw = feats.get(feature_key)
            try:
                return int(raw)
            except (TypeError, ValueError):
                pass

    if u in ("calls", "call"):
        return int(cu.get("calls_used") or 0)
    if u in ("tokens", "token"):
        return int(cu.get("tokens_used") or 0)
    if u in ("imports", "documents", "document", "docs"):
        return int(cu.get("documents_used") or 0)
    return None


def limit_used_metrics(
    feature_key: str,
    feature_limits: Mapping[str, Any],
    purchased_lines: List[Mapping[str, Any]],
    cu: Mapping[str, Any],
    plan_cap: Mapping[str, Any],
) -> Tuple[str, int, Optional[int], Optional[int]]:
    """Returns (limit_label, limit_num, used_num, remaining_num) — label simplified for pool math."""
    fl = feature_limits.get(feature_key)
    line = next((li for li in purchased_lines if li.get("feature_key") == feature_key), None)
    default_unit = _DEFAULT_LIMIT_UNITS.get(feature_key, "")

    limit_num = 0
    if isinstance(fl, dict) and int(fl.get("value") or 0) > 0:
        limit_num = int(fl["value"])
    elif line and line.get("data_limit") is not None and int(line.get("data_limit") or 0) > 0:
        limit_num = int(line["data_limit"])

    if limit_num <= 0:
        mcm = int(plan_cap.get("max_calls_per_month") or 0)
        if mcm > 0 and feature_key in ("outbound_calling", "inbound_calling"):
            limit_num = mcm

    unit_for_usage = ""
    if isinstance(fl, dict) and (fl.get("unit") or "").strip():
        unit_for_usage = str(fl["unit"]).strip()
    elif default_unit:
        unit_for_usage = default_unit
    elif limit_num > 0 and feature_key in ("outbound_calling", "inbound_calling"):
        unit_for_usage = "calls"

    used_n = used_for_limit_unit(unit_for_usage, cu, feature_key)
    remaining_n: Optional[int] = None
    if limit_num > 0 and used_n is not None:
        remaining_n = max(limit_num - used_n, 0)

    limit_label = f"{limit_num}"  # unused by pool; kept for API symmetry
    return limit_label, limit_num, used_n, remaining_n


def compute_usage_log_package_pool_money(
    features: List[str],
    feature_limits: Mapping[str, Any],
    purchased_lines: List[Mapping[str, Any]],
    cu: Mapping[str, Any],
    plan_cap: Mapping[str, Any],
    rates_by_feature: Mapping[str, Mapping[str, Any]],
) -> Dict[str, Any]:
    by_feature: Dict[str, Dict[str, Optional[int]]] = {f: {"used_cents": None, "remaining_cents": None} for f in features}

    eligible: List[
        Tuple[str, int, Optional[int], Optional[int], Optional[Mapping[str, Any]], Optional[Mapping[str, Any]]]
    ] = []
    for f in features:
        _, limit_num, used_num, remaining_num = limit_used_metrics(
            f, feature_limits, purchased_lines, cu, plan_cap
        )
        line = next((li for li in purchased_lines if li.get("feature_key") == f), None)
        rate = rates_by_feature.get(f) if isinstance(rates_by_feature, dict) else None
        if limit_num > 0:
            eligible.append((f, limit_num, used_num, remaining_num, line, rate))

    pool_dollars = 0.0
    for fk, limit_num, used_num, remaining_num, line, rate in eligible:
        sp = _num(line.get("sell_price") if line else None) if line else None
        if sp is not None and sp > 0:
            pool_dollars += sp
    pool_cents = max(0, int(round(pool_dollars * 100)))

    if not eligible or pool_cents <= 0:
        return {"pool_cents": pool_cents, "by_feature": by_feature}

    weights: List[float] = []
    for fk, limit_num, used_num, remaining_num, line, rate in eligible:
        sp = _num(line.get("sell_price") if line else None) if line else None
        if sp is not None and sp > 0:
            weights.append(float(sp))
            continue
        b = _num(rate.get("base_price_usd") if rate else None) if rate else None
        if b is not None and b > 0:
            weights.append(float(b))
        else:
            weights.append(1e-6)

    sum_w = sum(weights)
    allocs: List[int] = []
    sum_alloc = 0
    for w in weights:
        c = int(round(pool_cents * w / sum_w)) if sum_w > 0 else 0
        allocs.append(c)
        sum_alloc += c
    drift = pool_cents - sum_alloc
    if drift != 0 and allocs:
        allocs[-1] += drift

    for i, (fk, L, used_num, remaining_num, line, rate) in enumerate(eligible):
        alloc = max(0, allocs[i] if i < len(allocs) else 0)
        if used_num is None or remaining_num is None:
            by_feature[fk] = {"used_cents": None, "remaining_cents": None}
            continue
        u = min(max(0, int(used_num)), L)
        r = min(max(0, int(remaining_num)), L)
        used_cents = max(0, int(round((alloc * u) / L))) if L else 0
        remaining_cents = max(0, int(round((alloc * r) / L))) if L else 0
        by_feature[fk] = {"used_cents": used_cents, "remaining_cents": remaining_cents}

    return {"pool_cents": pool_cents, "by_feature": by_feature}


def merge_builder_lines_for_display(
    purchased: List[Mapping[str, Any]],
    live: List[Mapping[str, Any]],
) -> List[Dict[str, Any]]:
    """Align with frontend mergeBuilderLinesForDisplay (union keys, purchased wins)."""
    live_by: Dict[str, Dict[str, Any]] = {}
    for li in live or []:
        fk = li.get("feature_key")
        if fk:
            live_by[str(fk)] = dict(li)
    keys: List[str] = sorted(
        set(
            [str(li.get("feature_key")) for li in (purchased or []) if li.get("feature_key")]
            + list(live_by.keys())
        )
    )
    out: List[Dict[str, Any]] = []
    for fk in keys:
        L = dict(live_by.get(fk) or {})
        P = next((dict(li) for li in (purchased or []) if li.get("feature_key") == fk), {})
        m = {**L, **P}
        if (m.get("data_limit") in (None, 0)) and L.get("data_limit"):
            m["data_limit"] = L["data_limit"]
        out.append(m)
    return out


def package_pool_estimate_for_usage_log(
    pu: Mapping[str, Any],
    rates_by_feature: Mapping[str, Mapping[str, Any]],
) -> Dict[str, Any]:
    """Build pool payload for admin usage-log GET responses."""
    plan = pu.get("plan") or {}
    purchased = pu.get("purchased") or {}
    cu = pu.get("current_usage") or {}
    features = list(plan.get("features") or [])
    purchased_lines = merge_builder_lines_for_display(
        list(purchased.get("builder_line_items") or []),
        list(plan.get("builder_line_items") or []),
    )
    merged_fl = plan.get("feature_limits") or {}
    if not isinstance(merged_fl, dict):
        merged_fl = {}
    plan_cap = {
        "max_calls_per_month": int(plan.get("max_calls_per_month") or 0),
        "max_documents": int(plan.get("max_documents") or 0),
    }
    return compute_usage_log_package_pool_money(
        features,
        merged_fl,
        purchased_lines,
        cu,
        plan_cap,
        rates_by_feature,
    )
