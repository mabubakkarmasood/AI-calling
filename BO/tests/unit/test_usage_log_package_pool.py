"""Usage-log package pool $ proration for per-minute voice."""
from app.services.usage_log_package_pool import (
    compute_usage_log_package_pool_money,
    limit_used_metrics,
)


def _minute_outbound_pool_fixture():
    features = ["outbound_calling"]
    feature_limits = {"outbound_calling": {"value": 123, "unit": "minutes"}}
    purchased_lines = [
        {
            "feature_key": "outbound_calling",
            "sell_price": 4.92,
            "price_unit": "per_minute",
            "data_limit": 123,
            "data_limit_unit": "minutes",
        }
    ]
    cu = {
        "calls_used": 1,
        "documents_used": 0,
        "tokens_used": 0,
        "features": {"outbound_calling": 60},
    }
    plan_cap = {"max_calls_per_month": 0, "max_documents": 0}
    rates = {
        "outbound_calling": {
            "price_unit": "per_minute",
            "base_price_usd": 0,
            "individual_price_usd": 0.04,
        }
    }
    return features, feature_limits, purchased_lines, cu, plan_cap, rates


def test_per_minute_voice_pool_uses_second_capacity_not_minute_limit():
    features, fl, lines, cu, cap, rates = _minute_outbound_pool_fixture()
    out = compute_usage_log_package_pool_money(features, fl, lines, cu, cap, rates)
    row = out["by_feature"]["outbound_calling"]
    assert row["used_cents"] is not None
    assert row["remaining_cents"] is not None
    # 60 sec of 123 min (7380 sec) ≈ 0.81% of $4.92 -> ~4¢ used, not $2.40 (240¢)
    assert row["used_cents"] < 20
    assert row["remaining_cents"] > 470
    assert row["used_cents"] + row["remaining_cents"] == 492


def test_per_minute_voice_remaining_seconds_in_pool():
    features, fl, lines, cu, cap, rates = _minute_outbound_pool_fixture()
    _, _, used_num, remaining_num = limit_used_metrics("outbound_calling", fl, lines, cu, cap)
    assert used_num == 60
    assert remaining_num == 123 * 60 - 60
