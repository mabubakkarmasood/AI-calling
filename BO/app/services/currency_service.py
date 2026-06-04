"""Display currency conversion for product catalog (USD-base static rates)."""
from __future__ import annotations

from typing import Optional

# ISO 3166-1 alpha-2 → ISO 4217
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

# Units of foreign currency per 1 USD (approximate; refresh periodically or plug in API later)
USD_RATES: dict[str, float] = {
    "USD": 1.0,
    "EUR": 0.92,
    "GBP": 0.79,
    "AED": 3.67,
    "SAR": 3.75,
    "PKR": 278.0,
    "INR": 83.0,
    "CAD": 1.36,
    "AUD": 1.52,
}


def currency_for_country(country_code: str | None) -> str:
    if not country_code:
        return "USD"
    return COUNTRY_CURRENCY.get(country_code.upper().strip(), "USD")


def convert_amount(
    amount: float,
    from_currency: str,
    to_currency: str,
) -> Optional[float]:
    """Convert amount between currencies using USD as pivot."""
    if amount is None:
        return None
    src = (from_currency or "USD").upper().strip()
    dst = (to_currency or "USD").upper().strip()
    if src == dst:
        return round(float(amount), 2)
    rate_src = USD_RATES.get(src)
    rate_dst = USD_RATES.get(dst)
    if not rate_src or not rate_dst:
        return round(float(amount), 2)
    usd = float(amount) / rate_src
    return round(usd * rate_dst, 2)


def list_display_countries() -> list[dict[str, str]]:
    return [
        {"code": code, "label": COUNTRY_LABELS.get(code, code), "currency": cur}
        for code, cur in COUNTRY_CURRENCY.items()
    ]
