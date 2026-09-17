"""Parse dashboard time-range presets into UTC datetimes."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

RANGE_PRESETS = frozenset({
    "1m", "30m", "1h", "1w", "2w", "1mo", "all",
})


def resolve_time_range(
    *,
    range_preset: str | None = None,
    from_dt: datetime | None = None,
    to_dt: datetime | None = None,
    project_created_at: datetime | None = None,
) -> tuple[datetime, datetime, str]:
    """Return (start, end, preset_label). Custom from/to overrides preset."""
    now = datetime.utcnow()
    end = to_dt or now

    if from_dt is not None:
        start = from_dt
        label = "custom"
        return start, end, label

    preset = (range_preset or "1w").strip().lower()
    if preset not in RANGE_PRESETS:
        preset = "1w"

    deltas = {
        "1m": timedelta(minutes=1),
        "30m": timedelta(minutes=30),
        "1h": timedelta(hours=1),
        "1w": timedelta(days=7),
        "2w": timedelta(days=14),
        "1mo": timedelta(days=30),
    }
    if preset == "all":
        start = project_created_at or (now - timedelta(days=3650))
    else:
        start = now - deltas[preset]
    return start, end, preset


def chart_granularity(preset: str, span_seconds: float) -> str:
    """minute | hour | day | week"""
    if preset in ("1m", "30m") or span_seconds <= 3600:
        return "minute"
    if preset == "1h" or span_seconds <= 86400 * 2:
        return "hour"
    if preset in ("1w", "2w", "1mo") or span_seconds <= 86400 * 90:
        return "day"
    return "week"


def build_time_series(
    rows: list[Any],
    *,
    start: datetime,
    end: datetime,
    preset: str,
) -> list[dict[str, Any]]:
    """Bucket event rows into {period, events} series."""
    span = (end - start).total_seconds()
    gran = chart_granularity(preset, span)
    buckets: dict[str, int] = {}

    def _key(ts: datetime) -> str:
        if gran == "minute":
            return ts.strftime("%Y-%m-%d %H:%M")
        if gran == "hour":
            return ts.strftime("%Y-%m-%d %H:00")
        if gran == "week":
            return ts.strftime("%Y-W%W")
        return ts.strftime("%Y-%m-%d")

    for r in rows:
        if not r.created_at:
            continue
        if r.created_at < start or r.created_at > end:
            continue
        k = _key(r.created_at)
        buckets[k] = buckets.get(k, 0) + 1

    return [{"period": p, "events": buckets[p]} for p in sorted(buckets.keys())]
