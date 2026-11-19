"""ElevenLabs voice resolution and provider pricing."""
from unittest.mock import MagicMock, patch

from app.utils.elevenlabs_voice import resolve_elevenlabs_voice_id, should_use_elevenlabs_tts
from app.utils.provider_pricing import parse_elevenlabs_pricing, parse_provider_pricing


def test_parse_elevenlabs_defaults():
    cfg = parse_elevenlabs_pricing({})
    assert cfg.enabled_globally is False
    assert cfg.default_model_id == "eleven_turbo_v2_5"
    assert cfg.output_format == "ulaw_8000"
    assert cfg.wholesale_usd_per_minute() > 0


def test_parse_provider_includes_elevenlabs():
    cfg = parse_provider_pricing({})
    assert cfg.elevenlabs.default_model_id == "eleven_turbo_v2_5"


def test_resolve_preset_map_over_default():
    db = MagicMock()
    raw = {
        "elevenlabs": {
            "preset_voice_map": {"marketing_pro": "voice-abc"},
            "default_voice_id": "voice-default",
        }
    }
    with patch("app.utils.elevenlabs_voice.load_provider_pricing") as load:
        load.return_value = parse_provider_pricing(raw)
        assert resolve_elevenlabs_voice_id(db, "marketing_pro") == "voice-abc"
        assert resolve_elevenlabs_voice_id(db, "cold_caller") == "voice-default"


def test_should_use_elevenlabs_requires_all_flags():
    db = MagicMock()
    settings = MagicMock()
    settings.VOICE_TTS_PROVIDER = "elevenlabs"
    settings.ELEVENLABS_API_KEY = "sk-test"
    pricing = parse_provider_pricing({"elevenlabs": {"enabled_globally": True}})
    with patch("app.config.get_settings", return_value=settings):
        with patch("app.utils.elevenlabs_voice.load_provider_pricing", return_value=pricing):
            assert should_use_elevenlabs_tts(db) is True
    settings.ELEVENLABS_API_KEY = ""
    with patch("app.config.get_settings", return_value=settings):
        with patch("app.utils.elevenlabs_voice.load_provider_pricing", return_value=pricing):
            assert should_use_elevenlabs_tts(db) is False
