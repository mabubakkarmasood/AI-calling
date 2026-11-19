"""Global Twilio / OpenAI cost config (Admin -> Config -> Modules)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

PROVIDER_PRICING_KEY = "provider_pricing"

DEFAULT_TWILIO = {
    "outbound_usd_per_minute": 0.014,
    "inbound_usd_per_minute": 0.0085,
    "phone_number_usd_per_month": 1.15,
    "customer_outbound_usd_per_minute": 0.05,
    "customer_inbound_usd_per_minute": 0.04,
    "min_billable_sec": 60,
    "billing_block_sec": 60,
    "charge_customer_on_no_answer": True,
    "charge_customer_on_busy_failed": False,
}

DEFAULT_OPENAI = {
    "cost_per_1k_tokens": 0.015,
    "customer_usd_per_1k_tokens": 0.03,
    "estimated_usd_per_minute_connected": 0.06,
    "customer_usd_per_minute_connected": 0.12,
    "realtime_audio_input_usd_per_1m_tokens": 100.0,
    "realtime_audio_output_usd_per_1m_tokens": 200.0,
    "cache_token_cost": 5,
}

# Planning assumption when deriving $/min from Realtime audio token rates.
_OPENAI_AUDIO_INPUT_TOKENS_PER_MIN = 500.0
_OPENAI_AUDIO_OUTPUT_TOKENS_PER_MIN = 500.0

DEFAULT_SENDGRID = {
    "usd_per_email": 0.001,
    "customer_usd_per_email": 0.002,
    "monthly_plan_usd": 0.0,
}

DEFAULT_ELEVENLABS = {
    "enabled_globally": False,
    "usd_per_1k_characters": 0.18,
    "customer_usd_per_1k_characters": 0.36,
    "estimated_characters_per_minute": 400.0,
    "default_model_id": "eleven_turbo_v2_5",
    "default_voice_id": "",
    "output_format": "ulaw_8000",
    "fallback_to_openai": True,
    "preset_voice_map": {},
}


def _parse_nonneg_float(raw: Any, default: float) -> float:
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return default
    return max(0.0, value)


def _parse_nonneg_int(raw: Any, default: int, *, lo: int = 1, hi: int = 3600) -> int:
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, value))


def _parse_bool(raw: Any, default: bool) -> bool:
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, str):
        return raw.strip().lower() in ("1", "true", "yes", "on")
    if raw is None:
        return default
    return bool(raw)


@dataclass(frozen=True)
class TwilioPricingConfig:
    outbound_usd_per_minute: float
    inbound_usd_per_minute: float
    phone_number_usd_per_month: float
    customer_outbound_usd_per_minute: float
    customer_inbound_usd_per_minute: float
    min_billable_sec: int
    billing_block_sec: int
    charge_customer_on_no_answer: bool
    charge_customer_on_busy_failed: bool

    def to_dict(self) -> dict:
        return {
            "outbound_usd_per_minute": self.outbound_usd_per_minute,
            "inbound_usd_per_minute": self.inbound_usd_per_minute,
            "phone_number_usd_per_month": self.phone_number_usd_per_month,
            "customer_outbound_usd_per_minute": self.customer_outbound_usd_per_minute,
            "customer_inbound_usd_per_minute": self.customer_inbound_usd_per_minute,
            "min_billable_sec": self.min_billable_sec,
            "billing_block_sec": self.billing_block_sec,
            "charge_customer_on_no_answer": self.charge_customer_on_no_answer,
            "charge_customer_on_busy_failed": self.charge_customer_on_busy_failed,
        }

    def customer_usd_per_minute_for_direction(self, direction: str) -> float:
        if (direction or "").strip().lower() == "inbound":
            return self.customer_inbound_usd_per_minute
        return self.customer_outbound_usd_per_minute

    def usd_per_minute_for_direction(self, direction: str) -> float:
        if (direction or "").strip().lower() == "inbound":
            return self.inbound_usd_per_minute
        return self.outbound_usd_per_minute

    def twilio_min_cost_usd_for_voice_rules(self, direction: str) -> float:
        """Cost for min_billable window - equals $/min when min and block are both 60."""
        rate = self.usd_per_minute_for_direction(direction)
        block = max(1, self.billing_block_sec)
        min_sec = max(1, self.min_billable_sec)
        return rate * (min_sec / block)


@dataclass(frozen=True)
class OpenAIPricingConfig:
    cost_per_1k_tokens: float
    customer_usd_per_1k_tokens: float
    estimated_usd_per_minute_connected: float
    customer_usd_per_minute_connected: float
    realtime_audio_input_usd_per_1m_tokens: float
    realtime_audio_output_usd_per_1m_tokens: float
    cache_token_cost: int

    def to_dict(self) -> dict:
        return {
            "cost_per_1k_tokens": self.cost_per_1k_tokens,
            "customer_usd_per_1k_tokens": self.customer_usd_per_1k_tokens,
            "estimated_usd_per_minute_connected": self.estimated_usd_per_minute_connected,
            "customer_usd_per_minute_connected": self.customer_usd_per_minute_connected,
            "realtime_audio_input_usd_per_1m_tokens": self.realtime_audio_input_usd_per_1m_tokens,
            "realtime_audio_output_usd_per_1m_tokens": self.realtime_audio_output_usd_per_1m_tokens,
            "cache_token_cost": self.cache_token_cost,
        }

    def wholesale_usd_per_token(self) -> float:
        return round(self.cost_per_1k_tokens / 1000.0, 6)

    def customer_usd_per_token(self) -> float:
        return round(self.customer_usd_per_1k_tokens / 1000.0, 6)

    def wholesale_usd_per_minute_connected(self) -> float:
        return openai_wholesale_usd_per_minute(self)

    def openai_billing_snapshot(self) -> dict:
        return {
            "cost_per_1k_tokens": self.cost_per_1k_tokens,
            "customer_usd_per_1k_tokens": self.customer_usd_per_1k_tokens,
            "cost_usd_per_token": self.wholesale_usd_per_token(),
            "customer_usd_per_token": self.customer_usd_per_token(),
            "estimated_usd_per_minute_connected": self.estimated_usd_per_minute_connected,
            "customer_usd_per_minute_connected": self.customer_usd_per_minute_connected,
            "realtime_audio_input_usd_per_1m_tokens": self.realtime_audio_input_usd_per_1m_tokens,
            "realtime_audio_output_usd_per_1m_tokens": self.realtime_audio_output_usd_per_1m_tokens,
            "wholesale_usd_per_minute_connected": self.wholesale_usd_per_minute_connected(),
            "cache_token_cost": self.cache_token_cost,
            "source": "provider_pricing",
        }


@dataclass(frozen=True)
class SendGridPricingConfig:
    usd_per_email: float
    customer_usd_per_email: float
    monthly_plan_usd: float

    def to_dict(self) -> dict:
        return {
            "usd_per_email": self.usd_per_email,
            "customer_usd_per_email": self.customer_usd_per_email,
            "monthly_plan_usd": self.monthly_plan_usd,
        }


@dataclass(frozen=True)
class ElevenLabsPricingConfig:
    enabled_globally: bool
    usd_per_1k_characters: float
    customer_usd_per_1k_characters: float
    estimated_characters_per_minute: float
    default_model_id: str
    default_voice_id: str
    output_format: str
    fallback_to_openai: bool
    preset_voice_map: dict

    def to_dict(self) -> dict:
        return {
            "enabled_globally": self.enabled_globally,
            "usd_per_1k_characters": self.usd_per_1k_characters,
            "customer_usd_per_1k_characters": self.customer_usd_per_1k_characters,
            "estimated_characters_per_minute": self.estimated_characters_per_minute,
            "default_model_id": self.default_model_id,
            "default_voice_id": self.default_voice_id,
            "output_format": self.output_format,
            "fallback_to_openai": self.fallback_to_openai,
            "preset_voice_map": dict(self.preset_voice_map or {}),
        }

    def wholesale_usd_per_minute(self) -> float:
        chars = max(1.0, float(self.estimated_characters_per_minute))
        return round(chars / 1000.0 * self.usd_per_1k_characters, 6)

    def customer_usd_per_minute(self) -> float:
        chars = max(1.0, float(self.estimated_characters_per_minute))
        return round(chars / 1000.0 * self.customer_usd_per_1k_characters, 6)


@dataclass(frozen=True)
class ProviderPricingConfig:
    twilio: TwilioPricingConfig
    openai: OpenAIPricingConfig
    sendgrid: SendGridPricingConfig
    elevenlabs: ElevenLabsPricingConfig

    def to_dict(self) -> dict:
        return {
            "twilio": self.twilio.to_dict(),
            "openai": self.openai.to_dict(),
            "sendgrid": self.sendgrid.to_dict(),
            "elevenlabs": self.elevenlabs.to_dict(),
        }


def parse_twilio_pricing(raw: Any) -> TwilioPricingConfig:
    d = raw if isinstance(raw, dict) else {}
    outbound = _parse_nonneg_float(
        d.get("outbound_usd_per_minute"), DEFAULT_TWILIO["outbound_usd_per_minute"]
    )
    inbound = _parse_nonneg_float(
        d.get("inbound_usd_per_minute"), DEFAULT_TWILIO["inbound_usd_per_minute"]
    )
    cust_out = _parse_nonneg_float(
        d.get("customer_outbound_usd_per_minute"),
        DEFAULT_TWILIO["customer_outbound_usd_per_minute"],
    )
    cust_in = _parse_nonneg_float(
        d.get("customer_inbound_usd_per_minute"),
        DEFAULT_TWILIO["customer_inbound_usd_per_minute"],
    )
    if cust_out <= 0 and outbound > 0:
        cust_out = outbound * 2
    if cust_in <= 0 and inbound > 0:
        cust_in = inbound * 2
    return TwilioPricingConfig(
        outbound_usd_per_minute=outbound,
        inbound_usd_per_minute=inbound,
        phone_number_usd_per_month=_parse_nonneg_float(
            d.get("phone_number_usd_per_month"), DEFAULT_TWILIO["phone_number_usd_per_month"]
        ),
        customer_outbound_usd_per_minute=cust_out,
        customer_inbound_usd_per_minute=cust_in,
        min_billable_sec=60,
        billing_block_sec=60,
        charge_customer_on_no_answer=True,
        charge_customer_on_busy_failed=False,
    )


def parse_openai_pricing(raw: Any) -> OpenAIPricingConfig:
    d = raw if isinstance(raw, dict) else {}
    wholesale_1k = _parse_nonneg_float(
        d.get("cost_per_1k_tokens"), DEFAULT_OPENAI["cost_per_1k_tokens"]
    )
    customer_1k = _parse_nonneg_float(
        d.get("customer_usd_per_1k_tokens"), DEFAULT_OPENAI["customer_usd_per_1k_tokens"]
    )
    if customer_1k <= 0 and wholesale_1k > 0:
        customer_1k = wholesale_1k * 2
    wholesale_min = _parse_nonneg_float(
        d.get("estimated_usd_per_minute_connected"),
        DEFAULT_OPENAI["estimated_usd_per_minute_connected"],
    )
    customer_min = _parse_nonneg_float(
        d.get("customer_usd_per_minute_connected"),
        DEFAULT_OPENAI["customer_usd_per_minute_connected"],
    )
    if customer_min <= 0 and wholesale_min > 0:
        customer_min = wholesale_min * 2
    try:
        cache_cost = int(d.get("cache_token_cost", DEFAULT_OPENAI["cache_token_cost"]))
    except (TypeError, ValueError):
        cache_cost = DEFAULT_OPENAI["cache_token_cost"]
    cache_cost = max(1, min(1000, cache_cost))
    return OpenAIPricingConfig(
        cost_per_1k_tokens=wholesale_1k,
        customer_usd_per_1k_tokens=customer_1k,
        estimated_usd_per_minute_connected=wholesale_min,
        customer_usd_per_minute_connected=customer_min,
        realtime_audio_input_usd_per_1m_tokens=_parse_nonneg_float(
            d.get("realtime_audio_input_usd_per_1m_tokens"),
            DEFAULT_OPENAI["realtime_audio_input_usd_per_1m_tokens"],
        ),
        realtime_audio_output_usd_per_1m_tokens=_parse_nonneg_float(
            d.get("realtime_audio_output_usd_per_1m_tokens"),
            DEFAULT_OPENAI["realtime_audio_output_usd_per_1m_tokens"],
        ),
        cache_token_cost=cache_cost,
    )


def openai_wholesale_usd_per_minute(cfg: OpenAIPricingConfig) -> float:
    """Wholesale OpenAI $/min - from Realtime audio rates when set, else flat estimate."""
    in_rate = cfg.realtime_audio_input_usd_per_1m_tokens
    out_rate = cfg.realtime_audio_output_usd_per_1m_tokens
    if in_rate > 0 and out_rate > 0:
        derived = (
            _OPENAI_AUDIO_INPUT_TOKENS_PER_MIN / 1_000_000.0 * in_rate
            + _OPENAI_AUDIO_OUTPUT_TOKENS_PER_MIN / 1_000_000.0 * out_rate
        )
        if derived > 0:
            return round(derived, 6)
    return round(cfg.estimated_usd_per_minute_connected, 6)


def addon_pack_price_from_openai(quantity: int, customer_usd_per_1k: float) -> float:
    """Suggest one-time chat token add-on price from customer $/1K tokens."""
    qty = max(0, int(quantity))
    rate = max(0.0, float(customer_usd_per_1k))
    return round(qty / 1000.0 * rate, 2)


def get_cache_token_cost(db: Session) -> int:
    return load_provider_pricing(db).openai.cache_token_cost


def parse_elevenlabs_pricing(raw: Any) -> ElevenLabsPricingConfig:
    d = raw if isinstance(raw, dict) else {}
    wholesale_1k = _parse_nonneg_float(
        d.get("usd_per_1k_characters"), DEFAULT_ELEVENLABS["usd_per_1k_characters"]
    )
    customer_1k = _parse_nonneg_float(
        d.get("customer_usd_per_1k_characters"),
        DEFAULT_ELEVENLABS["customer_usd_per_1k_characters"],
    )
    if customer_1k <= 0 and wholesale_1k > 0:
        customer_1k = wholesale_1k * 2
    pmap = d.get("preset_voice_map")
    preset_voice_map: dict = {}
    if isinstance(pmap, dict):
        preset_voice_map = {str(k): str(v or "").strip() for k, v in pmap.items()}
    model_id = str(d.get("default_model_id") or DEFAULT_ELEVENLABS["default_model_id"]).strip()
    voice_id = str(d.get("default_voice_id") or DEFAULT_ELEVENLABS["default_voice_id"]).strip()
    out_fmt = str(d.get("output_format") or DEFAULT_ELEVENLABS["output_format"]).strip()
    return ElevenLabsPricingConfig(
        enabled_globally=_parse_bool(d.get("enabled_globally"), DEFAULT_ELEVENLABS["enabled_globally"]),
        usd_per_1k_characters=wholesale_1k,
        customer_usd_per_1k_characters=customer_1k,
        estimated_characters_per_minute=_parse_nonneg_float(
            d.get("estimated_characters_per_minute"),
            DEFAULT_ELEVENLABS["estimated_characters_per_minute"],
        ),
        default_model_id=model_id or DEFAULT_ELEVENLABS["default_model_id"],
        default_voice_id=voice_id,
        output_format=out_fmt or "ulaw_8000",
        fallback_to_openai=_parse_bool(
            d.get("fallback_to_openai"), DEFAULT_ELEVENLABS["fallback_to_openai"]
        ),
        preset_voice_map=preset_voice_map,
    )


def parse_sendgrid_pricing(raw: Any) -> SendGridPricingConfig:
    d = raw if isinstance(raw, dict) else {}
    wholesale = _parse_nonneg_float(d.get("usd_per_email"), DEFAULT_SENDGRID["usd_per_email"])
    customer = _parse_nonneg_float(
        d.get("customer_usd_per_email"), DEFAULT_SENDGRID["customer_usd_per_email"]
    )
    if customer <= 0 and wholesale > 0:
        customer = wholesale * 2
    return SendGridPricingConfig(
        usd_per_email=wholesale,
        customer_usd_per_email=customer,
        monthly_plan_usd=_parse_nonneg_float(
            d.get("monthly_plan_usd"), DEFAULT_SENDGRID["monthly_plan_usd"]
        ),
    )


def parse_provider_pricing(raw: Any) -> ProviderPricingConfig:
    d = raw if isinstance(raw, dict) else {}
    return ProviderPricingConfig(
        twilio=parse_twilio_pricing(d.get("twilio")),
        openai=parse_openai_pricing(d.get("openai")),
        sendgrid=parse_sendgrid_pricing(d.get("sendgrid")),
        elevenlabs=parse_elevenlabs_pricing(d.get("elevenlabs")),
    )


def default_provider_pricing_dict() -> dict:
    return parse_provider_pricing({}).to_dict()


def load_provider_pricing(db: Session) -> ProviderPricingConfig:
    from app.models.system_config import SystemConfig

    row = db.query(SystemConfig).filter(SystemConfig.key == PROVIDER_PRICING_KEY).first()
    if not row or not isinstance(row.value, dict):
        return parse_provider_pricing({})
    return parse_provider_pricing(row.value)


def estimate_minutes_cost(
    minutes: float,
    *,
    twilio_usd_per_minute: float,
    openai_usd_per_minute: float,
    sell_usd_per_minute: float,
    elevenlabs_usd_per_minute: float = 0.0,
) -> Dict[str, float]:
    m = max(0.0, float(minutes))
    twilio = round(m * max(0.0, twilio_usd_per_minute), 4)
    openai = round(m * max(0.0, openai_usd_per_minute), 4)
    elevenlabs = round(m * max(0.0, elevenlabs_usd_per_minute), 4)
    combined = round(twilio + openai + elevenlabs, 4)
    sell = round(m * max(0.0, sell_usd_per_minute), 4)
    margin = round(sell - combined, 4)
    margin_pct = round((margin / sell * 100.0) if sell > 0 else 0.0, 2)
    return {
        "minutes": m,
        "twilio_cost_usd": twilio,
        "openai_cost_usd": openai,
        "elevenlabs_cost_usd": elevenlabs,
        "combined_cost_usd": combined,
        "sell_revenue_usd": sell,
        "margin_usd": margin,
        "margin_percent": margin_pct,
    }


def estimate_emails_cost(
    emails: float,
    *,
    sendgrid_usd_per_email: float,
    sell_usd_per_email: float,
    monthly_plan_usd: float = 0.0,
) -> Dict[str, float]:
    n = max(0.0, float(emails))
    variable = round(n * max(0.0, sendgrid_usd_per_email), 4)
    plan = round(max(0.0, float(monthly_plan_usd)), 4)
    sendgrid = round(variable + plan, 4)
    sell = round(n * max(0.0, sell_usd_per_email), 4)
    margin = round(sell - sendgrid, 4)
    margin_pct = round((margin / sell * 100.0) if sell > 0 else 0.0, 2)
    return {
        "emails": n,
        "sendgrid_cost_usd": sendgrid,
        "sendgrid_variable_usd": variable,
        "sendgrid_plan_usd": plan,
        "sell_revenue_usd": sell,
        "margin_usd": margin,
        "margin_percent": margin_pct,
    }
