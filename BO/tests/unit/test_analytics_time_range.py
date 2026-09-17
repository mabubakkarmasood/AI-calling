"""Tests for dashboard time-range presets and time series bucketing."""
from datetime import datetime, timedelta

from app.services.analytics_time_range import (
    RANGE_PRESETS,
    build_time_series,
    chart_granularity,
    resolve_time_range,
)


class _FakeRow:
    def __init__(self, created_at: datetime):
        self.created_at = created_at


def test_range_presets_include_short_windows():
    assert "1m" in RANGE_PRESETS
    assert "30m" in RANGE_PRESETS
    assert "all" in RANGE_PRESETS


def test_resolve_time_range_one_week():
    now = datetime.utcnow()
    start, end, label = resolve_time_range(range_preset="1w")
    assert label == "1w"
    assert (end - start).days == 7


def test_resolve_time_range_custom_overrides_preset():
    start_in = datetime(2026, 1, 1)
    end_in = datetime(2026, 1, 15)
    start, end, label = resolve_time_range(from_dt=start_in, to_dt=end_in)
    assert label == "custom"
    assert start == start_in
    assert end == end_in


def test_resolve_time_range_all_uses_project_created():
    created = datetime(2025, 6, 1)
    start, _, label = resolve_time_range(range_preset="all", project_created_at=created)
    assert label == "all"
    assert start == created


def test_chart_granularity_minute_for_short_preset():
    assert chart_granularity("1m", 60) == "minute"
    assert chart_granularity("1h", 7200) == "hour"


def test_build_time_series_buckets_events():
    start = datetime(2026, 1, 1, 10, 0)
    rows = [
        _FakeRow(start + timedelta(minutes=5)),
        _FakeRow(start + timedelta(minutes=5)),
        _FakeRow(start + timedelta(minutes=15)),
    ]
    series = build_time_series(rows, start=start, end=start + timedelta(hours=1), preset="1h")
    assert sum(p["events"] for p in series) == 3
