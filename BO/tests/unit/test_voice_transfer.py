from types import SimpleNamespace

from app.services.voice_transfer import build_live_transfer_twiml, ivr_option_is_live_agent, live_transfer_target


def test_ivr_live_agent_action():
    assert ivr_option_is_live_agent({"digit": "0", "action": "live_agent"})
    assert not ivr_option_is_live_agent({"digit": "1", "action": "ai_route"})
    assert not ivr_option_is_live_agent({"digit": "1"})


def test_build_live_transfer_twiml_contains_dial():
    xml = build_live_transfer_twiml("+15551234567", caller_id="+14155550100")
    assert "<Dial" in xml
    assert "+15551234567" in xml


def test_live_transfer_target_disabled():
    tenant = SimpleNamespace(inbound_live_transfer_enabled=False, inbound_live_transfer_number="+15551234567")
    assert live_transfer_target(tenant) == (False, "")