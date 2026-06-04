"""
Monthly usage buckets inside a multi-month entitlement period.

- Package builder limits are **per month** (enforced cap).
- billing_period_months scales **term total commitment** (display): monthly × months.
- Unused allowance at each 30-day month boundary **expires** (archived in monthly_bucket_state).
- No carryover between separate package purchases (see usage_log_order_service).
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID

from app.services.feature_usage_catalog import FEATURE_USAGE_REGISTRY, MeasureType
from app.utils.plan_limits import get_feature_limit_from_plan, merge_feature_limits_from_builder

# Measure types whose entitlement counters reset each period month
_MONTHLY_RESET_MEASURE_TYPES = frozenset(
    {
        MeasureType.VOICE_OUTBOUND,
        MeasureType.VOICE_INBOUND,
        MeasureType.VOICE_IVR,
        MeasureType.JSON_COUNTER,
        MeasureType.DOCUMENTS,
        MeasureType.TOKENS,
        MeasureType.INTEGRATION_EVENTS,
        MeasureType.CALLS_TABLE,
    }
)


def billing_period_months_from_snap(snap: Optional[Dict[str, Any]]) -> int:
    if not snap or not isinstance(snap, dict):
        return 1
    try:
        m = int(snap.get("billing_period_months") or 1)
    except (TypeError, ValueError):
        m = 1
    return max(1, m)


def enrich_snapshot_feature_limits(snap: Dict[str, Any]) -> Dict[str, Any]:
    """
    Add monthly_value + term_total_value on each feature_limits entry.
    Sets feature_limits_term_totals for usage log headers.
    """
    if not isinstance(snap, dict):
        return snap
    out = deepcopy(snap)
    bpm = billing_period_months_from_snap(out)
    bl = out.get("builder_line_items") or []
    fl_src = out.get("feature_limits") or {}
    merged = merge_feature_limits_from_builder(bl, fl_src)
    enriched_fl: Dict[str, Any] = {}
    term_totals: Dict[str, Any] = {}
    for fk, entry in merged.items():
        if not isinstance(entry, dict):
            continue
        monthly = int(entry.get("value") or 0)
        if monthly <= 0:
            continue
        unit = entry.get("unit") or "units"
        term_total = monthly * bpm
        enriched_fl[fk] = {
            "value": monthly,
            "monthly_value": monthly,
            "term_total_value": term_total,
            "unit": unit,
        }
        term_totals[fk] = {"value": term_total, "monthly_value": monthly, "unit": unit}
    out["feature_limits"] = enriched_fl
    out["feature_limits_term_totals"] = term_totals
    out["limits_are_monthly"] = True
    return out


def period_month_index(period_start: datetime, now: datetime, max_months: int) -> int:
    """0-based index of the current 30-day month slot inside the entitlement."""
    if period_start.tzinfo:
        period_start = period_start.replace(tzinfo=None)
    if now.tzinfo:
        now = now.replace(tzinfo=None)
    if now < period_start:
        return 0
    idx = (now - period_start).days // 30
    return min(max(0, idx), max(0, max_months - 1))


def month_window(period_start: datetime, month_index: int) -> Tuple[datetime, datetime]:
    start = period_start + timedelta(days=30 * month_index)
    end = period_start + timedelta(days=30 * (month_index + 1))
    return start, end


def _feature_keys_for_snap(snap: Dict[str, Any]) -> List[str]:
    keys: set[str] = set()
    for fk in snap.get("features") or []:
        if fk:
            keys.add(str(fk))
    bl = snap.get("builder_line_items") or []
    fl_src = snap.get("feature_limits") or {}
    merged = merge_feature_limits_from_builder(bl, fl_src if isinstance(fl_src, dict) else {})
    for fk in merged:
        keys.add(str(fk))
    return sorted(keys)


def _allowances_from_snap(snap: Dict[str, Any]) -> Dict[str, int]:
    out: Dict[str, int] = {}
    bl = snap.get("builder_line_items") or []
    fl_src = snap.get("feature_limits") or {}
    fl = merge_feature_limits_from_builder(bl, fl_src if isinstance(fl_src, dict) else {})
    if not isinstance(fl, dict):
        fl = {}
    for fk, entry in fl.items():
        if not isinstance(entry, dict):
            continue
        monthly = entry.get("monthly_value")
        if monthly is None:
            monthly = entry.get("value")
        try:
            v = int(monthly or 0)
        except (TypeError, ValueError):
            v = 0
        if v > 0:
            out[str(fk)] = v
    if not out:
        for fk in ("outbound_calling", "inbound_calling"):
            lim = get_feature_limit_from_plan(snap, fk)
            if lim and lim > 0:
                out[fk] = int(lim)
    return out


def _used_snapshot_from_ent_row(
    calls_count: int,
    documents_count: int,
    tokens_used: int,
    feature_usage_counts: Dict[str, Any],
) -> Dict[str, int]:
    used: Dict[str, int] = {}
    jc = feature_usage_counts if isinstance(feature_usage_counts, dict) else {}
    for k, v in jc.items():
        if str(k).startswith("_"):
            continue
        try:
            used[str(k)] = int(v or 0)
        except (TypeError, ValueError):
            pass
    if calls_count > 0 and "outbound_calling" not in used:
        used["outbound_calling"] = int(calls_count)
    if documents_count > 0:
        used.setdefault("knowledge_base_calling", int(documents_count))
    if tokens_used > 0:
        used.setdefault("embed_chat_widget", int(tokens_used))
    return used


def _used_for_monthly_slice(
    calls_count: int,
    documents_count: int,
    tokens_used: int,
    feature_usage_counts: Dict[str, Any],
    snap: Dict[str, Any],
    *,
    tenant: Any = None,
    registry: Any = None,
    usage_frozen: bool = False,
) -> Dict[str, int]:
    """Counters on entitlement row; optionally enrich with registry for ORM-metered features."""
    used = _used_snapshot_from_ent_row(calls_count, documents_count, tokens_used, feature_usage_counts)
    if usage_frozen or tenant is None or registry is None:
        return used
    for fk in _feature_keys_for_snap(snap):
        if fk not in FEATURE_USAGE_REGISTRY:
            continue
        try:
            used[fk] = int(registry.measure_usage(tenant, fk, snap=snap))
        except Exception:
            pass
    return used


def _expired_from_allowance_and_used(allowances: Dict[str, int], used: Dict[str, int]) -> Dict[str, int]:
    expired: Dict[str, int] = {}
    keys = set(allowances) | set(used)
    for fk in keys:
        cap = int(allowances.get(fk) or 0)
        u = int(used.get(fk) or 0)
        if cap > 0 and u < cap:
            expired[fk] = cap - u
    return expired


def get_monthly_bucket_state(raw: Any) -> Dict[str, Any]:
    if isinstance(raw, dict):
        return dict(raw)
    return {"current_month_index": 0, "history": []}


def build_month_slice_record(
    *,
    month_index: int,
    period_start: datetime,
    snap: Dict[str, Any],
    calls_count: int,
    documents_count: int,
    tokens_used: int,
    feature_usage_counts: Dict[str, Any],
    ended_at: datetime,
) -> Dict[str, Any]:
    allowances = _allowances_from_snap(snap)
    used = _used_for_monthly_slice(
        calls_count,
        documents_count,
        tokens_used,
        feature_usage_counts,
        snap,
    )
    expired = _expired_from_allowance_and_used(allowances, used)
    win_start, win_end = month_window(period_start, month_index)
    bpm = billing_period_months_from_snap(snap)
    return {
        "month_index": month_index,
        "month_label": f"Period month {month_index + 1} of {bpm}",
        "period_month_of": bpm,
        "started_at": win_start.isoformat() + "Z",
        "ended_at": ended_at.isoformat() + "Z",
        "window_ends_at": win_end.isoformat() + "Z",
        "allowances": allowances,
        "used": used,
        "expired": expired,
        "status": "closed",
    }


def maybe_rotate_monthly_bucket(
    ent_row: Any,
    snap: Dict[str, Any],
    *,
    now: Optional[datetime] = None,
) -> bool:
    """
    If the 30-day month index advanced, archive the previous month and reset counters.
    Returns True if a rotation occurred.
    """
    now = now or datetime.utcnow()
    period_start = getattr(ent_row, "period_started_at", None) or now
    if not period_start:
        period_start = now
    bpm = billing_period_months_from_snap(snap)
    new_idx = period_month_index(period_start, now, bpm)
    state = get_monthly_bucket_state(getattr(ent_row, "monthly_bucket_state", None))
    cur_idx = int(state.get("current_month_index") or 0)
    if new_idx <= cur_idx:
        state["current_month_index"] = new_idx
        ent_row.monthly_bucket_state = state
        return False

    history: List[Dict[str, Any]] = list(state.get("history") or [])
    if cur_idx < new_idx:
        history.append(
            build_month_slice_record(
                month_index=cur_idx,
                period_start=period_start,
                snap=snap,
                calls_count=int(getattr(ent_row, "calls_count", 0) or 0),
                documents_count=int(getattr(ent_row, "documents_count", 0) or 0),
                tokens_used=int(getattr(ent_row, "tokens_used", 0) or 0),
                feature_usage_counts=dict(getattr(ent_row, "feature_usage_counts", None) or {}),
                ended_at=now,
            )
        )
    ent_row.calls_count = 0
    ent_row.documents_count = 0
    ent_row.tokens_used = 0
    jc = dict(getattr(ent_row, "feature_usage_counts", None) or {})
    for fk in list(jc.keys()):
        spec = FEATURE_USAGE_REGISTRY.get(fk)
        if spec and spec.measure_type in _MONTHLY_RESET_MEASURE_TYPES:
            del jc[fk]
    ent_row.feature_usage_counts = jc
    state["current_month_index"] = new_idx
    state["history"] = history
    ent_row.monthly_bucket_state = state
    return True


def current_month_window_for_entitlement(
    ent_row: Any,
    snap: Dict[str, Any],
    *,
    now: Optional[datetime] = None,
) -> Tuple[datetime, datetime]:
    now = now or datetime.utcnow()
    period_start = getattr(ent_row, "period_started_at", None) or now
    bpm = billing_period_months_from_snap(snap)
    state = get_monthly_bucket_state(getattr(ent_row, "monthly_bucket_state", None))
    idx = int(state.get("current_month_index") or 0)
    idx = period_month_index(period_start, now, bpm)
    return month_window(period_start, idx)


def list_monthly_slices_for_entitlement(
    ent_row: Any,
    snap: Dict[str, Any],
    *,
    now: Optional[datetime] = None,
    include_open_month: bool = True,
    tenant: Any = None,
    registry: Any = None,
    usage_frozen: bool = False,
) -> List[Dict[str, Any]]:
    """History + optional open current month slice for usage log UI."""
    now = now or datetime.utcnow()
    period_start = getattr(ent_row, "period_started_at", None) or now
    state = get_monthly_bucket_state(getattr(ent_row, "monthly_bucket_state", None))
    out: List[Dict[str, Any]] = list(state.get("history") or [])
    if include_open_month and ent_row is not None:
        bpm = billing_period_months_from_snap(snap)
        idx = period_month_index(period_start, now, bpm)
        allowances = _allowances_from_snap(snap)
        used = _used_for_monthly_slice(
            int(getattr(ent_row, "calls_count", 0) or 0),
            int(getattr(ent_row, "documents_count", 0) or 0),
            int(getattr(ent_row, "tokens_used", 0) or 0),
            dict(getattr(ent_row, "feature_usage_counts", None) or {}),
            snap,
            tenant=tenant,
            registry=registry,
            usage_frozen=usage_frozen,
        )
        remaining: Dict[str, int] = {}
        for fk in set(allowances) | set(used):
            cap = int(allowances.get(fk) or 0)
            u = int(used.get(fk) or 0)
            if cap > u:
                remaining[fk] = cap - u
        win_start, win_end = month_window(period_start, idx)
        out = out + [
            {
                "month_index": idx,
                "month_label": f"Period month {idx + 1} of {bpm}",
                "period_month_of": bpm,
                "started_at": win_start.isoformat() + "Z",
                "ended_at": None,
                "window_ends_at": win_end.isoformat() + "Z",
                "allowances": allowances,
                "used": used,
                "expired": {},
                "remaining": remaining,
                "status": "open",
            }
        ]
    return sorted(out, key=lambda r: int(r.get("month_index") or 0))


def term_commitment_summary(snap: Optional[Dict[str, Any]], feature_key: str) -> Optional[Dict[str, Any]]:
    if not snap or not isinstance(snap, dict):
        return None
    bpm = billing_period_months_from_snap(snap)
    fl = (snap.get("feature_limits") or {}).get(feature_key)
    if isinstance(fl, dict) and fl.get("monthly_value") is not None:
        monthly = int(fl.get("monthly_value") or 0)
        return {
            "feature_key": feature_key,
            "monthly_allowance": monthly,
            "billing_period_months": bpm,
            "term_total_commitment": int(fl.get("term_total_value") or monthly * bpm),
            "enforced_per_month": monthly,
        }
    lim = get_feature_limit_from_plan(snap, feature_key)
    if lim and lim > 0:
        return {
            "feature_key": feature_key,
            "monthly_allowance": int(lim),
            "billing_period_months": bpm,
            "term_total_commitment": int(lim) * bpm,
            "enforced_per_month": int(lim),
        }
    return None
