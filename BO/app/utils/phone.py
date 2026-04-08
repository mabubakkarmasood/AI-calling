"""Phone number utilities for international (E.164) format support."""
import re


def normalize_phone_e164(phone: str, default_country_code: str = "1") -> str:
    """
    Normalize phone number to E.164 format for Twilio/international calls.
    E.164: +[country code][subscriber number], e.g. +14155551234, +442071234567
    
    - Strips spaces, dashes, parentheses, dots
    - Ensures + prefix
    - If no country code, assumes US (+1) when default_country_code is "1"
    """
    if not phone or not isinstance(phone, str):
        return ""
    digits = re.sub(r"[^\d+]", "", phone.strip())
    if not digits:
        return ""
    if digits.startswith("+"):
        return "+" + digits[1:]  # Keep + and digits only
    # No + prefix - add country code
    if digits.startswith("1") and len(digits) == 11:
        return "+" + digits  # US already has 1
    if len(digits) == 10 and default_country_code == "1":
        return "+1" + digits  # US 10-digit
    return "+" + digits  # Assume already has country code
