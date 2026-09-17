"""Phase 3 voice orchestrator tests."""
import sys
import types
from uuid import uuid4

import pytest

from app.services.chat_orchestrator.channel_constants import (
    CHAT_ONLY_PRESETS,
    VOICE_ONLY_PRESETS,
    preset_allowed_on_channel,
)
from app.services.chat_orchestrator.voice_orchestrator import (
    CAMPAIGN_TYPE_DEFAULT_PRESET,
    resolve_campaign_preset,
    resolve_voice_agent,
    voice_channel_for_call,
)


class _Campaign:
    def __init__(self, *, ctype="new_leads", preset=None):
        self.id = uuid4()
        self.campaign_type = ctype
        self.agent_voice_preset = preset
        self.agent_prompt_override = None


class _Tenant:
    id = uuid4()
    name = "Acme"
    agent_voice_preset = "marketing_pro"
    agent_name = "Alex"


class _FakeDB:
    pass


@pytest.fixture
def stub_voice_deps(monkeypatch):
    """Stub entitlements/profile services without pulling in billing/stripe."""
    entitlements = types.ModuleType("app.services.agent_entitlements")
    entitlements.tenant_may_use_preset = lambda *args, **kwargs: True
    entitlements.allowed_agent_feature_keys = lambda *args, **kwargs: set()
    monkeypatch.setitem(sys.modules, "app.services.agent_entitlements", entitlements)

    profiles = types.ModuleType("app.services.agent_profile_service")
    profiles.seed_platform_agent_templates = lambda db: 0
    profiles.resolve_agent_profile = lambda *args, **kwargs: None
    monkeypatch.setitem(sys.modules, "app.services.agent_profile_service", profiles)


def test_campaign_type_defaults():
    assert CAMPAIGN_TYPE_DEFAULT_PRESET["new_leads"] == "cold_caller"
    assert CAMPAIGN_TYPE_DEFAULT_PRESET["followup"] == "warm_outreach"


def test_resolve_campaign_explicit_preset():
    c = _Campaign(preset="sales_ace")
    assert resolve_campaign_preset(c) == "sales_ace"


def test_resolve_campaign_type_fallback():
    c = _Campaign(ctype="followup")
    assert resolve_campaign_preset(c) == "warm_outreach"


def test_channel_isolation_chat_vs_voice():
    assert preset_allowed_on_channel("cold_caller", "embed") is False
    assert preset_allowed_on_channel("customer_support", "outbound_voice") is False
    assert preset_allowed_on_channel("cold_caller", "outbound_voice") is True
    assert preset_allowed_on_channel("customer_support", "embed") is True


def test_voice_channel_for_call():
    assert voice_channel_for_call(call_type="inbound") == "inbound_voice"
    assert voice_channel_for_call(call_type="cold_call", direction="outbound") == "outbound_voice"


def test_followup_campaign_uses_warm_outreach(stub_voice_deps):
    resolution = resolve_voice_agent(
        _FakeDB(),
        tenant=_Tenant(),
        campaign=_Campaign(ctype="followup"),
        call_type="follow_up",
    )
    assert resolution.preset_id == "warm_outreach"


def test_new_leads_campaign_uses_cold_caller(stub_voice_deps):
    resolution = resolve_voice_agent(
        _FakeDB(),
        tenant=_Tenant(),
        campaign=_Campaign(ctype="new_leads"),
        call_type="cold_call",
    )
    assert resolution.preset_id == "cold_caller"


def test_chat_only_presets_blocked_on_voice():
    assert "customer_support" in CHAT_ONLY_PRESETS
    assert "cold_caller" in VOICE_ONLY_PRESETS
