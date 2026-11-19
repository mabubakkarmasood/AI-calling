"""Country-aware phone normalization."""
from app.services.chat_analytics_service import country_code_from_phone
from app.services.whatsapp_service import normalize_whatsapp_recipient
from app.utils import phone_regions


def test_local_number_uses_the_stores_country():
    assert phone_regions.to_international("0300 123 4567", "PK") == "923001234567"
    assert phone_regions.to_international("07700 900123", "GB") == "447700900123"
    assert phone_regions.to_international("0412 345 678", "AU") == "61412345678"


def test_international_number_is_left_alone():
    assert phone_regions.to_international("+92 300 1234567", "GB") == "923001234567"
    assert phone_regions.to_international("14155552671", "PK") == "14155552671"


def test_local_number_without_a_known_country_keeps_its_digits():
    assert phone_regions.to_international("03001234567", None) == "03001234567"
    assert phone_regions.to_international("03001234567", "ZZ") == "03001234567"


def test_empty_input():
    assert phone_regions.to_international("", "PK") == ""
    assert phone_regions.to_international(None, "PK") == ""


def test_whatsapp_recipient_is_country_aware():
    """The same local number reaches different people in different stores."""
    assert normalize_whatsapp_recipient("03001234567", "PK") == "923001234567"
    assert normalize_whatsapp_recipient("03001234567", "NL") == "313001234567"


def test_whatsapp_honors_explicit_plus_not_tenant_country():
    """+92 must not become +1 when the tenant store country is US."""
    assert normalize_whatsapp_recipient("+923247441482", "US") == "923247441482"
    assert normalize_whatsapp_recipient("+92 3247441482", "US") == "923247441482"
    assert normalize_whatsapp_recipient("+92 03247441482", "US") == "923247441482"


def test_country_from_phone_prefers_the_longest_code():
    assert country_code_from_phone("971501234567") == "AE"
    assert country_code_from_phone("923001234567") == "PK"
    assert country_code_from_phone("14155552671") == "US"
    assert country_code_from_phone("") is None
