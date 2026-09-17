"""Which currency a store in a given country prices in.

Deliberately no FX conversion: quoting a customer a converted price from a rate
table baked into the source would be wrong the day after it was written. Stores
price in their own currency and that is what we show.
"""
from __future__ import annotations

# ISO 3166-1 alpha-2 -> ISO 4217
COUNTRY_CURRENCY: dict[str, str] = {
    "US": "USD",
    "GB": "GBP",
    "DE": "EUR",
    "FR": "EUR",
    "AE": "AED",
    "SA": "SAR",
    "PK": "PKR",
    "IN": "INR",
    "CA": "CAD",
    "AU": "AUD",
}

COUNTRY_LABELS: dict[str, str] = {
    "US": "United States",
    "GB": "United Kingdom",
    "DE": "Germany",
    "FR": "France",
    "AE": "United Arab Emirates",
    "SA": "Saudi Arabia",
    "PK": "Pakistan",
    "IN": "India",
    "CA": "Canada",
    "AU": "Australia",
}

def currency_for_country(country_code: str | None) -> str:
    """Best guess at a store's currency from its country, or "" if unknown."""
    return COUNTRY_CURRENCY.get(str(country_code or "").upper().strip(), "")


def list_display_countries() -> list[dict[str, str]]:
    return [
        {"code": code, "label": COUNTRY_LABELS.get(code, code), "currency": cur}
        for code, cur in COUNTRY_CURRENCY.items()
    ]
