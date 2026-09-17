"""The Twilio media-stream URL is public, so the handler must verify ownership."""
import uuid
from types import SimpleNamespace

from app.services.realtime_bridge import _stream_is_authorized


def _call(tenant_id, status="in_progress"):
    return SimpleNamespace(tenant_id=tenant_id, status=status)


def test_missing_call_is_rejected():
    assert _stream_is_authorized(None, str(uuid.uuid4())) is False


def test_call_from_another_tenant_is_rejected():
    owner = uuid.uuid4()
    attacker = uuid.uuid4()
    assert _stream_is_authorized(_call(owner), str(attacker)) is False


def test_finished_call_cannot_be_replayed():
    tenant = uuid.uuid4()
    for status in ("completed", "failed", "no_answer"):
        assert _stream_is_authorized(_call(tenant, status), str(tenant)) is False


def test_live_call_for_owning_tenant_is_allowed():
    tenant = uuid.uuid4()
    for status in ("initiated", "ringing", "in_progress"):
        assert _stream_is_authorized(_call(tenant, status), str(tenant)) is True
