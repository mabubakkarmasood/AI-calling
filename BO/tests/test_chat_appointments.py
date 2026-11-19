"""Lightweight tests for chat appointment helpers."""
from app.services.chat_appointment_service import wants_appointment


def test_wants_appointment_by_intent():
    assert wants_appointment("I want to book a meeting", {})


def test_wants_appointment_when_flow_active():
    assert wants_appointment("John Smith", {"active": True})


def test_wants_appointment_negative():
    assert not wants_appointment("what are your hours?", {})
