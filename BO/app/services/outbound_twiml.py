"""TwiML builders for outbound calls (AMD gate + media stream)."""
from __future__ import annotations


def build_outbound_media_stream_twiml(call_id: str, tenant_id: str, webhook_base: str) -> str:
    """Connect Twilio Media Stream to OpenAI bridge (after human answer when AMD is on)."""
    base = (webhook_base or "").strip().rstrip("/")
    host = base.replace("https://", "wss://").replace("http://", "ws://")
    stream_url = f"{host}/api/voice/media-stream?call_id={call_id}&tenant_id={tenant_id}"
    stream_url_escaped = stream_url.replace("&", "&amp;")
    status_cb = f"{base}/api/voice/stream-status?call_id={call_id}"
    status_cb_escaped = status_cb.replace("&", "&amp;")
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        "<Response>"
        "<Connect>"
        f'<Stream url="{stream_url_escaped}" statusCallback="{status_cb_escaped}">'
        f'<Parameter name="call_id" value="{call_id}"/>'
        f'<Parameter name="tenant_id" value="{tenant_id}"/>'
        "</Stream>"
        "</Connect>"
        "</Response>"
    )


def build_outbound_answer_wait_twiml(max_seconds: int = 120) -> str:
    """Hold the answered leg silent until AMD routes to stream or hangup."""
    pause = max(10, min(120, int(max_seconds)))
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        "<Response>"
        f'<Pause length="{pause}"/>'
        "</Response>"
    )