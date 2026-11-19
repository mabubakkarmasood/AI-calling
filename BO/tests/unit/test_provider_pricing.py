"""Provider pricing config (Admin -> Config)."""
from app.utils.provider_pricing import estimate_minutes_cost, parse_provider_pricing


def test_default_min_billable_is_60():
    cfg = parse_provider_pricing({})
    assert cfg.twilio.min_billable_sec == 60
    assert cfg.twilio.billing_block_sec == 60


def test_twilio_min_cost_equals_per_minute_when_60_60():
    cfg = parse_provider_pricing({"twilio": {"outbound_usd_per_minute": 0.014}})
    assert abs(cfg.twilio.twilio_min_cost_usd_for_voice_rules("outbound") - 0.014) < 1e-9


def test_estimate_minutes_cost():
    out = estimate_minutes_cost(
        30,
        twilio_usd_per_minute=0.014,
        openai_usd_per_minute=0.06,
        sell_usd_per_minute=0.15,
    )
    assert out["minutes"] == 30
    assert abs(out["twilio_cost_usd"] - 0.42) < 1e-3
    assert abs(out["openai_cost_usd"] - 1.8) < 1e-3
    assert abs(out["sell_revenue_usd"] - 4.5) < 1e-3
    assert out["margin_usd"] > 0


def test_parse_openai_and_twilio():
    raw = {
        "twilio": {
            "outbound_usd_per_minute": 0.02,
            "inbound_usd_per_minute": 0.01,
            "customer_outbound_usd_per_minute": 0.06,
            "customer_inbound_usd_per_minute": 0.05,
        },
        "openai": {
            "estimated_usd_per_minute_connected": 0.08,
            "customer_usd_per_1k_tokens": 0.04,
            "cache_token_cost": 7,
        },
        "sendgrid": {
            "usd_per_email": 0.001,
            "customer_usd_per_email": 0.0025,
        },
    }
    cfg = parse_provider_pricing(raw)
    assert cfg.twilio.outbound_usd_per_minute == 0.02
    assert cfg.twilio.customer_outbound_usd_per_minute == 0.06
    assert cfg.twilio.min_billable_sec == 60
    assert cfg.twilio.charge_customer_on_no_answer is True
    assert cfg.twilio.charge_customer_on_busy_failed is False
    assert cfg.openai.estimated_usd_per_minute_connected == 0.08
    assert cfg.openai.customer_usd_per_1k_tokens == 0.04
    assert cfg.openai.cache_token_cost == 7
    assert abs(cfg.sendgrid.usd_per_email - 0.001) < 1e-9
    assert abs(cfg.sendgrid.customer_usd_per_email - 0.0025) < 1e-9
    assert cfg.elevenlabs.enabled_globally is False
    assert cfg.elevenlabs.default_model_id == "eleven_turbo_v2_5"


def test_openai_wholesale_usd_per_minute_from_audio_rates():
    from app.utils.provider_pricing import openai_wholesale_usd_per_minute, parse_openai_pricing

    cfg = parse_openai_pricing(
        {
            "realtime_audio_input_usd_per_1m_tokens": 100.0,
            "realtime_audio_output_usd_per_1m_tokens": 200.0,
            "estimated_usd_per_minute_connected": 0.06,
        }
    )
    # 500 in + 500 out tokens/min -> 0.05 + 0.10 = 0.15
    assert abs(openai_wholesale_usd_per_minute(cfg) - 0.15) < 1e-6


def test_addon_pack_price_from_openai():
    from app.utils.provider_pricing import addon_pack_price_from_openai

    assert addon_pack_price_from_openai(10_000, 0.03) == 0.3
    assert addon_pack_price_from_openai(50_000, 0.05) == 2.5


def test_estimate_emails_cost():
    from app.utils.provider_pricing import estimate_emails_cost

    out = estimate_emails_cost(
        1000,
        sendgrid_usd_per_email=0.001,
        sell_usd_per_email=0.002,
    )
    assert out["emails"] == 1000
    assert abs(out["sendgrid_cost_usd"] - 1.0) < 1e-3
    assert abs(out["sell_revenue_usd"] - 2.0) < 1e-3
    assert out["margin_usd"] > 0
