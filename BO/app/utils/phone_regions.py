"""Country dialing codes, shared by phone normalization and analytics.

Only what the platform needs: turn a store's country into a dialing code so a
locally-typed number can be made international, and read a country back off an
international number.
"""
from __future__ import annotations

import re

# ISO 3166-1 alpha-2 -> E.164 country calling code.
DIALING_CODES: dict[str, str] = {
    "AE": "971", "AR": "54", "AU": "61", "BD": "880", "BH": "973", "BR": "55",
    "CA": "1", "CH": "41", "CN": "86", "DE": "49", "DK": "45", "EG": "20",
    "ES": "34", "FR": "33", "GB": "44", "ID": "62", "IE": "353", "IN": "91",
    "IT": "39", "JO": "962", "JP": "81", "KE": "254", "KR": "82", "KW": "965",
    "LK": "94", "MA": "212", "MX": "52", "MY": "60", "NG": "234", "NL": "31",
    "NO": "47", "NP": "977", "NZ": "64", "OM": "968", "PH": "63", "PK": "92",
    "PL": "48", "PT": "351", "QA": "974", "SA": "966", "SE": "46", "SG": "65",
    "TH": "66", "TR": "90", "US": "1", "VN": "84", "ZA": "27",
}

# Ambiguous codes resolve to the larger market.
_PREFERRED_FOR_CODE = {"1": "US"}


def dialing_code(country: str | None) -> str:
    """Calling code digits for an ISO alpha-2 country, or "" if unknown."""
    return DIALING_CODES.get(str(country or "").strip().upper(), "")


def digits_only(phone: str | None) -> str:
    return re.sub(r"\D", "", str(phone or "").strip())


def country_from_phone(phone: str | None) -> str | None:
    """ISO alpha-2 for an international number, by longest matching code."""
    digits = digits_only(phone)
    if not digits:
        return None
    for code in sorted(set(DIALING_CODES.values()), key=len, reverse=True):
        if digits.startswith(code):
            preferred = _PREFERRED_FOR_CODE.get(code)
            if preferred:
                return preferred
            for iso, value in DIALING_CODES.items():
                if value == code:
                    return iso
    return None


def to_international(phone: str | None, default_country: str | None = None) -> str:
    """Digits only with a country code, using the store's country for local numbers.

    A leading 0 is a national trunk prefix in most of the world, so "03001234567"
    in a Pakistani store becomes "923001234567" and the same input in a UK store
    becomes "443001234567".
    """
    digits = digits_only(phone)
    if not digits:
        return ""
    if not digits.startswith("0"):
        return digits
    code = dialing_code(default_country)
    if not code:
        return digits
    return code + digits.lstrip("0")


def normalize_whatsapp_to(phone: str | None, default_country: str | None = None) -> str:
    """E.164 digits for Meta WhatsApp (no +). Honors explicit + in user input."""
    raw = str(phone or "").strip()
    digits = digits_only(raw)
    if not digits:
        return ""
    if raw.startswith("+") and len(digits) >= 10:
        # +92 03xx... -> drop trunk 0 after country code
        for code in sorted(set(DIALING_CODES.values()), key=len, reverse=True):
            if (
                digits.startswith(code)
                and len(digits) > len(code) + 1
                and digits[len(code)] == "0"
            ):
                digits = code + digits[len(code) + 1 :]
                break
        return digits
    return to_international(raw, default_country)
