"""Unit tests for WhatsApp block service (pure helpers)."""
import pytest

from app.services.whatsapp_block_service import block_number, normalize_whatsapp_phone


def test_normalize_whatsapp_phone():
    assert normalize_whatsapp_phone("+92 300 1234567") == "923001234567"
    assert normalize_whatsapp_phone("923001234567") == "923001234567"
    assert normalize_whatsapp_phone("whatsapp:+923001234567") == "923001234567"
    assert normalize_whatsapp_phone("") == ""


def test_block_invalid_phone_raises():
    with pytest.raises(ValueError):
        block_number(None, None, None, "")  # type: ignore[arg-type]
