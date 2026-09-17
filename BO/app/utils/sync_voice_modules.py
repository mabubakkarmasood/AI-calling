"""Push Config provider rates into feature module property rows."""
from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.models.feature_module_property import FeatureModuleProperty
from app.utils.provider_pricing import ProviderPricingConfig
from app.utils.voice_billing_rules import (
    compute_customer_block_price_usd,
    normalize_voice_billing_rules_dict,
)

_VOICE_KEYS = (
    ("outbound_calling", "outbound"),
    ("inbound_calling", "inbound"),
)

_CALLING_BILLING_UNITS = ("per_call", "per_minute", "per_month")
_MESSAGING_EMAIL_UNITS = ("per_unit", "per_month", "flat")
_BULK_EMAIL_KEY = "bulk_email"
_AGENT_PREFIX = "agent_"
_CHAT_TOKENS_KEY = "embed_chat_widget"


def _set_billing_option_price(extra: dict[str, Any], unit: str, price: float) -> None:
    raw = extra.get("billing_options")
    if not isinstance(raw, list):
        return
    updated: list[dict[str, Any]] = []
    for item in raw:
        if isinstance(item, dict) and str(item.get("unit")) == unit:
            updated.append({**item, "price_usd": price, "enabled": True})
        elif isinstance(item, dict):
            updated.append(dict(item))
    extra["billing_options"] = updated


def sync_openai_modules_from_provider_pricing(
    db: Session,
    pricing: ProviderPricingConfig,
) -> list[str]:
    """Push OpenAI token/voice rates into agent + chat token module rows."""
    oai = pricing.openai
    customer_per_token = oai.customer_usd_per_token()
    billing_snapshot = oai.openai_billing_snapshot()
    synced: list[str] = []

    rows = db.query(FeatureModuleProperty).all()
    for row in rows:
        fk = row.feature_key or ""
        if fk.startswith(_AGENT_PREFIX):
            extra: dict[str, Any] = dict(row.extra_metadata) if isinstance(row.extra_metadata, dict) else {}
            extra["openai_billing"] = billing_snapshot
            _set_billing_option_price(extra, "per_unit", customer_per_token)
            row.base_price_usd = customer_per_token
            row.individual_price_usd = customer_per_token
            row.extra_metadata = extra
            synced.append(fk)
        elif fk == _CHAT_TOKENS_KEY:
            extra = dict(row.extra_metadata) if isinstance(row.extra_metadata, dict) else {}
            extra["openai_billing"] = billing_snapshot
            extra["cache_token_cost"] = oai.cache_token_cost
            row.individual_price_usd = customer_per_token
            row.extra_metadata = extra
            synced.append(fk)

    return synced


def _markup_from_rates(twilio_per_min: float, customer_per_min: float) -> float:
    if twilio_per_min <= 0:
        return 1.0 if customer_per_min > 0 else 0.0
    return max(0.0, customer_per_min / twilio_per_min)


def _voice_rules_from_twilio(
    twilio_per_min: float,
    customer_per_min: float,
    min_billable_sec: int,
    billing_block_sec: int,
) -> dict:
    markup = _markup_from_rates(twilio_per_min, customer_per_min)
    customer_block = compute_customer_block_price_usd(
        twilio_per_min,
        min_billable_sec,
        billing_block_sec,
        markup,
    )
    return normalize_voice_billing_rules_dict(
        {
            "min_billable_sec": min_billable_sec,
            "billing_block_sec": billing_block_sec,
            "twilio_min_cost_usd": twilio_per_min,
            "markup_multiplier": markup,
            "customer_block_price_usd": customer_block,
        }
    )


def _ensure_billing_options(
    extra: dict[str, Any],
    feature_key: str,
    row: FeatureModuleProperty,
    customer_per_min: float,
) -> list[dict[str, Any]]:
    raw = extra.get("billing_options")
    opts: list[dict[str, Any]] = []
    if isinstance(raw, list) and raw:
        for item in raw:
            if isinstance(item, dict):
                opts.append(dict(item))

    by_unit = {str(o.get("unit")): o for o in opts if o.get("unit")}

    for unit in _CALLING_BILLING_UNITS:
        if unit not in by_unit:
            price = row.base_price_usd if row.price_unit == unit else 0.0
            if unit == "individual":
                price = row.individual_price_usd or 0.0
            by_unit[unit] = {
                "id": f"{feature_key}:{unit}",
                "unit": unit,
                "price_usd": price,
                "data_limit": row.data_limit_default if row.price_unit == unit else None,
                "data_limit_unit": row.data_limit_unit if row.price_unit == unit else None,
                "enabled": True,
            }

    per_min = by_unit.get("per_minute")
    if per_min is not None:
        per_min["price_usd"] = customer_per_min
        per_min["enabled"] = True

    return [by_unit[u] for u in _CALLING_BILLING_UNITS if u in by_unit]


def _ensure_messaging_billing_options(
    extra: dict[str, Any],
    feature_key: str,
    row: FeatureModuleProperty,
    customer_per_unit: float,
    *,
    units: tuple[str, ...],
    per_unit_key: str,
) -> list[dict[str, Any]]:
    raw = extra.get("billing_options")
    opts: list[dict[str, Any]] = []
    if isinstance(raw, list) and raw:
        for item in raw:
            if isinstance(item, dict):
                opts.append(dict(item))

    by_unit = {str(o.get("unit")): o for o in opts if o.get("unit")}

    for unit in units:
        if unit not in by_unit:
            price = row.base_price_usd if row.price_unit == unit else 0.0
            by_unit[unit] = {
                "id": f"{feature_key}:{unit}",
                "unit": unit,
                "price_usd": price,
                "data_limit": row.data_limit_default if row.price_unit == unit else None,
                "data_limit_unit": row.data_limit_unit if row.price_unit == unit else None,
                "enabled": True,
            }

    per_unit = by_unit.get(per_unit_key)
    if per_unit is not None:
        per_unit["price_usd"] = customer_per_unit
        per_unit["enabled"] = True

    return [by_unit[u] for u in units if u in by_unit]


def sync_voice_modules_from_provider_pricing(
    db: Session,
    pricing: ProviderPricingConfig,
) -> list[str]:
    """Update voice module properties from provider pricing. Returns synced feature_keys."""
    tw = pricing.twilio
    synced: list[str] = []

    for feature_key, direction in _VOICE_KEYS:
        row = (
            db.query(FeatureModuleProperty)
            .filter(FeatureModuleProperty.feature_key == feature_key)
            .first()
        )
        if not row:
            continue

        twilio_per_min = round(tw.usd_per_minute_for_direction(direction), 4)
        customer_per_min = round(tw.customer_usd_per_minute_for_direction(direction), 4)

        extra: dict[str, Any] = dict(row.extra_metadata) if isinstance(row.extra_metadata, dict) else {}
        extra["voice_billing_rules"] = _voice_rules_from_twilio(
            twilio_per_min,
            customer_per_min,
            tw.min_billable_sec,
            tw.billing_block_sec,
        )
        extra["billing_options"] = _ensure_billing_options(extra, feature_key, row, customer_per_min)

        default_unit = extra.get("default_billing_unit") or row.price_unit
        if default_unit == "per_minute":
            row.base_price_usd = customer_per_min

        row.extra_metadata = extra
        synced.append(feature_key)

    return synced


def sync_sendgrid_module_from_provider_pricing(
    db: Session,
    pricing: ProviderPricingConfig,
) -> list[str]:
    """Update bulk_email module per-email price from SendGrid config."""
    row = (
        db.query(FeatureModuleProperty)
        .filter(FeatureModuleProperty.feature_key == _BULK_EMAIL_KEY)
        .first()
    )
    if not row:
        return []

    sg = pricing.sendgrid
    customer_per_email = round(sg.customer_usd_per_email, 4)

    extra: dict[str, Any] = dict(row.extra_metadata) if isinstance(row.extra_metadata, dict) else {}
    extra["sendgrid_billing"] = {
        "usd_per_email": round(sg.usd_per_email, 4),
        "customer_usd_per_email": customer_per_email,
        "monthly_plan_usd": round(sg.monthly_plan_usd, 4),
    }
    extra["billing_options"] = _ensure_messaging_billing_options(
        extra,
        _BULK_EMAIL_KEY,
        row,
        customer_per_email,
        units=_MESSAGING_EMAIL_UNITS,
        per_unit_key="per_unit",
    )

    default_unit = extra.get("default_billing_unit") or row.price_unit
    if default_unit == "per_unit":
        row.base_price_usd = customer_per_email

    row.extra_metadata = extra
    return [_BULK_EMAIL_KEY]


def sync_modules_from_provider_pricing(
    db: Session,
    pricing: ProviderPricingConfig,
) -> list[str]:
    """Sync voice + SendGrid + OpenAI module rows after Config save."""
    synced = sync_voice_modules_from_provider_pricing(db, pricing)
    synced.extend(sync_sendgrid_module_from_provider_pricing(db, pricing))
    synced.extend(sync_openai_modules_from_provider_pricing(db, pricing))
    return synced
