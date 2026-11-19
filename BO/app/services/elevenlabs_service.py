"""ElevenLabs text-to-speech for Twilio voice calls (μ-law 8 kHz)."""
from __future__ import annotations

import base64
import logging
from typing import AsyncIterator, Optional

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)

ELEVENLABS_BASE = "https://api.elevenlabs.io/v1"


def is_api_configured() -> bool:
    return bool((get_settings().ELEVENLABS_API_KEY or "").strip())


async def test_connection(*, voice_id: str, model_id: str) -> dict:
    """Short synthesis smoke test (returns byte length, not audio body to client)."""
    sample = "Advancall ElevenLabs connection test."
    total = 0
    async for chunk in stream_speech_mulaw_base64(
        sample,
        voice_id=voice_id,
        model_id=model_id,
    ):
        if chunk:
            total += len(chunk)
    if total <= 0:
        raise ValueError("ElevenLabs returned no audio")
    return {"ok": True, "audio_chunks": total, "characters": len(sample)}


async def stream_speech_mulaw_base64(
    text: str,
    *,
    voice_id: str,
    model_id: str,
    output_format: str = "ulaw_8000",
    timeout_sec: float = 45.0,
) -> AsyncIterator[str]:
    """Yield base64 μ-law chunks suitable for Twilio media payloads."""
    cleaned = (text or "").strip()
    if not cleaned or not voice_id:
        return
    api_key = (get_settings().ELEVENLABS_API_KEY or "").strip()
    if not api_key:
        raise RuntimeError("ELEVENLABS_API_KEY is not configured")

    url = f"{ELEVENLABS_BASE}/text-to-speech/{voice_id}/stream"
    params = {"output_format": output_format}
    headers = {
        "xi-api-key": api_key,
        "Content-Type": "application/json",
        "Accept": "audio/basic",
    }
    body = {
        "text": cleaned,
        "model_id": model_id,
    }
    chunk_size = 640  # ~80ms μ-law at 8kHz

    async with httpx.AsyncClient(timeout=timeout_sec) as client:
        async with client.stream("POST", url, params=params, headers=headers, json=body) as resp:
            if resp.status_code >= 400:
                detail = (await resp.aread())[:500]
                raise RuntimeError(
                    f"ElevenLabs TTS failed ({resp.status_code}): {detail!r}"
                )
            buffer = b""
            async for raw in resp.aiter_bytes():
                if not raw:
                    continue
                buffer += raw
                while len(buffer) >= chunk_size:
                    piece = buffer[:chunk_size]
                    buffer = buffer[chunk_size:]
                    yield base64.b64encode(piece).decode("ascii")
            if buffer:
                yield base64.b64encode(buffer).decode("ascii")


async def list_voices_preview(limit: int = 5) -> list[dict]:
    """Return a few voices for admin UI (id + name only)."""
    api_key = (get_settings().ELEVENLABS_API_KEY or "").strip()
    if not api_key:
        return []
    url = f"{ELEVENLABS_BASE}/voices"
    headers = {"xi-api-key": api_key}
    async with httpx.AsyncClient(timeout=20.0) as client:
        r = await client.get(url, headers=headers)
        r.raise_for_status()
        data = r.json()
    voices = data.get("voices") if isinstance(data, dict) else []
    out = []
    for v in voices[: max(1, min(limit, 20))]:
        if not isinstance(v, dict):
            continue
        out.append({"voice_id": v.get("voice_id"), "name": v.get("name")})
    return out


def mask_api_key_configured() -> bool:
    return is_api_configured()
