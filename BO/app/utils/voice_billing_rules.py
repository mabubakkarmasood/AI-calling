"""Admin-configurable Twilio voice billing rules (min charge + block size)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from sqlalchemy.orm import Session

DEFAULT_MIN_BILLABLE_SEC = 60
DEFAULT_BILLING_BLOCK_SEC = 60
DEFAULT_TWILIO_MIN_COST_USD = 0.0
DEFAULT_CUSTOMER_BLOCK_PRICE_USD = 0.0
DEFAULT_MARKUP_MULTIPLIER = 1.0

_VOICE_RULE_FEATURE_KEYS = frozenset({"outbound_calling", "inbound_calling"})


def _parse_usd(raw: Any, default: float) -> float:
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return default
    return max(0.0, value)


def _parse_multiplier(raw: Any, default: float) -> float:
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return default
    return max(0.0, value)


def compute_twilio_block_cost_usd(
    twilio_min_cost_usd: float,
    min_billable_sec: int,
    billing_block_sec: int,
) -> float:
    min_sec = max(1, int(min_billable_sec))
    block = max(1, int(billing_block_sec))
    twilio_min = max(0.0, float(twilio_min_cost_usd))
    return twilio_min * (block / min_sec)


def compute_customer_block_price_usd(
    twilio_min_cost_usd: float,
    min_billable_sec: int,
    billing_block_sec: int,
    markup_multiplier: float,
) -> float:
    twilio_block = compute_twilio_block_cost_usd(
        twilio_min_cost_usd, min_billable_sec, billing_block_sec
    )
    return twilio_block * max(0.0, float(markup_multiplier))


def compute_minimum_customer_charge_usd(
    customer_block_price_usd: float,
    min_billable_sec: int,
    billing_block_sec: int,
) -> float:
    block = max(1, int(billing_block_sec))
    min_sec = max(1, int(min_billable_sec))
    price = max(0.0, float(customer_block_price_usd))
    return price * (min_sec / block)


def infer_markup_multiplier(
    twilio_min_cost_usd: float,
    min_billable_sec: int,
    billing_block_sec: int,
    customer_block_price_usd: float,
    stored_markup: Optional[float] = None,
) -> float:
    if stored_markup is not None and stored_markup > 0:
        return stored_markup
    twilio_block = compute_twilio_block_cost_usd(
        twilio_min_cost_usd, min_billable_sec, billing_block_sec
    )
    if twilio_block > 0 and customer_block_price_usd > 0:
        return customer_block_price_usd / twilio_block
    return DEFAULT_MARKUP_MULTIPLIER


@dataclass(frozen=True)
class VoiceBillingRules:
    min_billable_sec: int = DEFAULT_MIN_BILLABLE_SEC
    billing_block_sec: int = DEFAULT_BILLING_BLOCK_SEC
    twilio_min_cost_usd: float = DEFAULT_TWILIO_MIN_COST_USD
    markup_multiplier: float = DEFAULT_MARKUP_MULTIPLIER
    customer_block_price_usd: float = DEFAULT_CUSTOMER_BLOCK_PRICE_USD

    def to_dict(self) -> dict:
        return {
            "min_billable_sec": self.min_billable_sec,
            "billing_block_sec": self.billing_block_sec,
            "twilio_min_cost_usd": self.twilio_min_cost_usd,
            "markup_multiplier": self.markup_multiplier,
            "customer_block_price_usd": self.customer_block_price_usd,
        }

    def twilio_block_cost_usd(self) -> float:
        return compute_twilio_block_cost_usd(
            self.twilio_min_cost_usd,
            self.min_billable_sec,
            self.billing_block_sec,
        )

    def minimum_customer_charge_usd(self) -> float:
        return compute_minimum_customer_charge_usd(
            self.customer_block_price_usd,
            self.min_billable_sec,
            self.billing_block_sec,
        )


def parse_voice_billing_rules(raw: Any) -> VoiceBillingRules:
    if not isinstance(raw, dict):
        return VoiceBillingRules()
    try:
        min_sec = int(raw.get("min_billable_sec", DEFAULT_MIN_BILLABLE_SEC))
        block = int(raw.get("billing_block_sec", DEFAULT_BILLING_BLOCK_SEC))
    except (TypeError, ValueError):
        return VoiceBillingRules()
    min_sec = max(1, min(300, min_sec))
    block = max(1, min(3600, block))
    twilio_cost = _parse_usd(raw.get("twilio_min_cost_usd"), DEFAULT_TWILIO_MIN_COST_USD)
    stored_customer = _parse_usd(raw.get("customer_block_price_usd"), DEFAULT_CUSTOMER_BLOCK_PRICE_USD)
    stored_markup_raw = raw.get("markup_multiplier")
    stored_markup = (
        _parse_multiplier(stored_markup_raw, 0.0)
        if stored_markup_raw is not None
        else None
    )
    markup = infer_markup_multiplier(
        twilio_cost,
        min_sec,
        block,
        stored_customer,
        stored_markup if stored_markup and stored_markup > 0 else None,
    )
    customer = (
        stored_customer
        if stored_customer > 0
        else compute_customer_block_price_usd(twilio_cost, min_sec, block, markup)
    )
    return VoiceBillingRules(
        min_billable_sec=min_sec,
        billing_block_sec=block,
        twilio_min_cost_usd=twilio_cost,
        markup_multiplier=markup,
        customer_block_price_usd=customer,
    )


def normalize_voice_billing_rules_dict(raw: Any) -> dict:
    return parse_voice_billing_rules(raw).to_dict()


def load_voice_billing_rules(db: Session, feature_key: str) -> VoiceBillingRules:
    if feature_key not in _VOICE_RULE_FEATURE_KEYS:
        return VoiceBillingRules()
    from app.models.feature_module_property import FeatureModuleProperty

    row = (
        db.query(FeatureModuleProperty)
        .filter(
            FeatureModuleProperty.feature_key == feature_key,
            FeatureModuleProperty.is_active == True,
        )
        .first()
    )
    if not row or not isinstance(row.extra_metadata, dict):
        return VoiceBillingRules()
    return parse_voice_billing_rules(row.extra_metadata.get("voice_billing_rules"))


def rules_for_call_direction(db: Session, direction: str) -> VoiceBillingRules:
    fk = "inbound_calling" if (direction or "").strip().lower() == "inbound" else "outbound_calling"
    return load_voice_billing_rules(db, fk)
