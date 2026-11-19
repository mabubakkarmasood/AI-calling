"""ElevenLabs service helpers."""
import asyncio

from app.services import elevenlabs_service as svc


def test_stream_speech_requires_voice_id():
    async def run():
        gen = svc.stream_speech_mulaw_base64("hi", voice_id="", model_id="m")
        chunks = [c async for c in gen]
        assert chunks == []

    asyncio.run(run())


def test_is_api_configured_reflects_env(monkeypatch):
    monkeypatch.setenv("ELEVENLABS_API_KEY", "")
    from app.config import get_settings

    get_settings.cache_clear()
    assert svc.is_api_configured() is False
