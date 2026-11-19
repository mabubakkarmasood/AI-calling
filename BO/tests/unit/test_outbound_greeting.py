"""Outbound voice: greet on answer, not after callee says hello."""
from types import SimpleNamespace

from app.services.realtime_bridge import (
    _build_greeting_pair,
    _is_outbound_voice_call,
)


def test_cold_call_outbound_has_spoken_greeting():
    tenant = SimpleNamespace(inbound_greeting="")
    instruction, spoken = _build_greeting_pair(
        call_type="cold_call",
        preset_id="default",
        lead_name="Alex",
        company="Acme",
        agent_name="Sarah",
        tenant=tenant,
        lead=None,
    )
    assert spoken is not None
    assert "Alex" in spoken
    assert "immediately" in instruction.lower() or "do not wait" in instruction.lower()


def test_inbound_has_no_forced_spoken_line():
    tenant = SimpleNamespace(inbound_greeting="")
    _, spoken = _build_greeting_pair(
        call_type="inbound",
        preset_id="default",
        lead_name="Alex",
        company="Acme",
        agent_name="Sarah",
        tenant=tenant,
        lead=None,
    )
    assert spoken is None


def test_outbound_voice_detection():
    assert _is_outbound_voice_call("cold_call", "outbound")
    assert not _is_outbound_voice_call("inbound", "inbound")
    assert not _is_outbound_voice_call("inbound_support", "outbound")