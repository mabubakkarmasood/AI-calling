from app.services.demo_public_config import (
    AGENT_SLUG_TO_PRESET,
    CHAT_ENABLED_AGENT_SLUGS,
    public_config_payload,
)


def test_all_demo_slugs_map_to_presets():
    assert len(AGENT_SLUG_TO_PRESET) == 8
    assert AGENT_SLUG_TO_PRESET["executive-brief"] == "executive"


def test_chat_only_support_and_ecommerce():
    assert CHAT_ENABLED_AGENT_SLUGS == frozenset({"customer-support", "ecommerce-order-taker"})


def test_public_config_lists_agents():
    payload = public_config_payload()
    assert "chat_agent_ids" in payload
    assert "voice_agent_ids" in payload
    assert len(payload["voice_agent_ids"]) == 8
