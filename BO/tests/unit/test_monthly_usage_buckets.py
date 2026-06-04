"""Monthly bucket rotation and limit enrichment (billing period spec)."""
from datetime import datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

from app.services.monthly_usage_buckets import (
    _expired_from_allowance_and_used,
    billing_period_months_from_snap,
    enrich_snapshot_feature_limits,
    maybe_rotate_monthly_bucket,
    period_month_index,
)


def test_enrich_snapshot_feature_limits_term_total():
    snap = {
        "billing_period_months": 3,
        "builder_line_items": [
            {"feature_key": "outbound_calling", "data_limit": 100},
        ],
        "feature_limits": {},
    }
    out = enrich_snapshot_feature_limits(snap)
    fl = out["feature_limits"]["outbound_calling"]
    assert fl["monthly_value"] == 100
    assert fl["term_total_value"] == 300
    assert out["limits_are_monthly"] is True


def test_period_month_index_30_day_slots():
    start = datetime(2026, 1, 1)
    assert period_month_index(start, start + timedelta(days=29), 3) == 0
    assert period_month_index(start, start + timedelta(days=30), 3) == 1
    assert period_month_index(start, start + timedelta(days=89), 3) == 2


def test_maybe_rotate_resets_counters_and_archives_expired():
    period_start = datetime(2026, 1, 1)
    snap = enrich_snapshot_feature_limits(
        {
            "billing_period_months": 3,
            "captured_at": period_start.isoformat() + "Z",
            "builder_line_items": [{"feature_key": "outbound_calling", "data_limit": 100}],
            "feature_limits": {},
        }
    )
    ent = SimpleNamespace(
        period_started_at=period_start,
        calls_count=60,
        documents_count=0,
        tokens_used=0,
        feature_usage_counts={"outbound_calling": 60},
        monthly_bucket_state={"current_month_index": 0, "history": []},
    )
    now = period_start + timedelta(days=31)
    changed = maybe_rotate_monthly_bucket(ent, snap, now=now)
    assert changed is True
    assert ent.calls_count == 0
    assert ent.feature_usage_counts.get("outbound_calling") is None
    hist = ent.monthly_bucket_state["history"]
    assert len(hist) == 1
    assert hist[0]["used"]["outbound_calling"] == 60
    assert hist[0]["expired"]["outbound_calling"] == 40
    assert ent.monthly_bucket_state["current_month_index"] == 1


def test_expired_remaining_math():
    expired = _expired_from_allowance_and_used({"outbound_calling": 100}, {"outbound_calling": 60})
    assert expired["outbound_calling"] == 40


def test_billing_period_months_default():
    assert billing_period_months_from_snap({}) == 1
    assert billing_period_months_from_snap({"billing_period_months": 9}) == 9
