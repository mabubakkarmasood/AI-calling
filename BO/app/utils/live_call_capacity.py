"""
Live call capacity (Part 1: backpressure for predictable scale).

Tracks concurrent AI-bridged calls using Redis so counts work across multiple workers.
When Redis is unavailable, falls back to in-process counters (single-instance only).

- try_acquire: before OpenAI Realtime connects (WebSocket media stream)
- release: in finally when the stream ends
- should_reject_new_dial: before Twilio outbound.create (avoid wasted dials)
"""
from __future__ import annotations

import logging
import threading
from collections import defaultdict
from typing import Optional, Tuple

import redis

from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


class LiveCallCapacityExceeded(Exception):
    """Raised when a new outbound dial should not start because live-call caps are reached."""

    def __init__(self, message: str):
        self.message = message
        super().__init__(message)

# Redis DB 4 for live-call counters (distinct from rate limiter db=2)
_LIVE_DB = 4
_KEY_GLOBAL = "live_calls:global"
_PREFIX_TENANT = "live_calls:tenant:"

_redis: Optional[redis.Redis] = None

# In-process fallback (single uvicorn worker only; inaccurate if multiple processes without Redis)
_fallback_lock = threading.Lock()
_fallback_global = 0
_fallback_tenant: dict[str, int] = defaultdict(int)


def _client() -> Optional[redis.Redis]:
    global _redis
    if _redis is not None:
        return _redis
    try:
        c = redis.from_url(
            settings.REDIS_URL,
            decode_responses=True,
            socket_connect_timeout=2,
            socket_timeout=2,
            db=_LIVE_DB,
        )
        c.ping()
        _redis = c
        return c
    except Exception as e:
        logger.warning("Live call capacity: Redis unavailable, using in-process fallback: %s", e)
        _redis = None
    return None


def _max_global() -> int:
    return int(settings.MAX_CONCURRENT_LIVE_CALLS_GLOBAL or 0)


def _max_tenant() -> int:
    return int(settings.MAX_CONCURRENT_LIVE_CALLS_PER_TENANT or 0)


def _unlimited() -> bool:
    return _max_global() <= 0 and _max_tenant() <= 0


# Lua: atomic acquire — INCR both only if under caps
_ACQUIRE_LUA = """
local gkey = KEYS[1]
local tkey = KEYS[2]
local mg = tonumber(ARGV[1])
local mt = tonumber(ARGV[2])
local g = tonumber(redis.call('GET', gkey) or '0')
local t = tonumber(redis.call('GET', tkey) or '0')
if mg > 0 and g >= mg then
  return {0, 'global_full'}
end
if mt > 0 and t >= mt then
  return {0, 'tenant_full'}
end
redis.call('INCR', gkey)
redis.call('INCR', tkey)
redis.call('EXPIRE', gkey, 172800)
redis.call('EXPIRE', tkey, 172800)
return {1, 'ok'}
"""

# Lua: release — DECR both, floor at 0
_RELEASE_LUA = """
local gkey = KEYS[1]
local tkey = KEYS[2]
local g = tonumber(redis.call('GET', gkey) or '0')
local t = tonumber(redis.call('GET', tkey) or '0')
if g > 0 then redis.call('DECR', gkey) end
if t > 0 then redis.call('DECR', tkey) end
return 1
"""


def try_acquire_live_slot(tenant_id: str) -> Tuple[bool, str]:
    """
    Reserve one live AI slot for this tenant. Call before connecting to OpenAI Realtime.
    Returns (True, "") or (False, reason_code).
    """
    if _unlimited():
        return True, ""

    mg, mt = _max_global(), _max_tenant()
    r = _client()
    if r:
        try:
            out = r.eval(_ACQUIRE_LUA, 2, _KEY_GLOBAL, _PREFIX_TENANT + str(tenant_id), str(mg), str(mt))
            if not isinstance(out, (list, tuple)):
                ok = bool(out)
                reason = ""
            else:
                ok = bool(out[0])
                reason = str(out[1] or "") if len(out) > 1 else ""
                if isinstance(reason, bytes):
                    reason = reason.decode()
            if not ok:
                logger.warning(
                    "Live call capacity: reject tenant=%s reason=%s", tenant_id, reason
                )
            return ok, reason if not ok else ""
        except Exception as e:
            logger.error("Live call capacity Redis acquire failed: %s", e)
            return _try_acquire_fallback(tenant_id)

    return _try_acquire_fallback(tenant_id)


def _try_acquire_fallback(tenant_id: str) -> Tuple[bool, str]:
    mg, mt = _max_global(), _max_tenant()
    with _fallback_lock:
        g = _fallback_global
        t = _fallback_tenant[tenant_id]
        if mg > 0 and g >= mg:
            return False, "global_full"
        if mt > 0 and t >= mt:
            return False, "tenant_full"
        _fallback_global += 1
        _fallback_tenant[tenant_id] += 1
    return True, ""


def release_live_slot(tenant_id: str) -> None:
    """Release slot when media stream / OpenAI session ends."""
    if _unlimited():
        return

    r = _client()
    if r:
        try:
            r.eval(_RELEASE_LUA, 2, _KEY_GLOBAL, _PREFIX_TENANT + str(tenant_id))
        except Exception as e:
            logger.error("Live call capacity Redis release failed: %s", e)
            _release_fallback(tenant_id)
        return

    _release_fallback(tenant_id)


def _release_fallback(tenant_id: str) -> None:
    with _fallback_lock:
        if _fallback_global > 0:
            _fallback_global -= 1
        if _fallback_tenant[tenant_id] > 0:
            _fallback_tenant[tenant_id] -= 1


def should_reject_new_dial(tenant_id: str) -> Tuple[bool, str]:
    """
    Before Twilio calls.create — if already at live capacity, skip dial (saves Twilio + user confusion).
    Returns (True, message) if should reject, else (False, "").
    """
    if _unlimited():
        return False, ""

    mg, mt = _max_global(), _max_tenant()
    r = _client()
    if r:
        try:
            g = int(r.get(_KEY_GLOBAL) or 0)
            t = int(r.get(_PREFIX_TENANT + str(tenant_id)) or 0)
            if mg > 0 and g >= mg:
                return True, "System is at maximum concurrent live calls. Try again shortly."
            if mt > 0 and t >= mt:
                return True, "Your account is at maximum concurrent live calls. End a call or upgrade."
            return False, ""
        except Exception as e:
            logger.warning("should_reject_new_dial Redis read failed: %s", e)

    with _fallback_lock:
        if mg > 0 and _fallback_global >= mg:
            return True, "System is at maximum concurrent live calls. Try again shortly."
        if mt > 0 and _fallback_tenant[tenant_id] >= mt:
            return True, "Your account is at maximum concurrent live calls. End a call or upgrade."
    return False, ""


def reject_new_dial_if_full(tenant_id: str) -> None:
    """Raise LiveCallCapacityExceeded when at capacity (outbound dial path)."""
    reject, msg = should_reject_new_dial(tenant_id)
    if reject:
        raise LiveCallCapacityExceeded(msg)


def get_scale_snapshot() -> dict:
    """For /api/health/scale — observability."""
    mg, mt = _max_global(), _max_tenant()
    out: dict = {
        "max_concurrent_live_calls_global": mg if mg > 0 else None,
        "max_concurrent_live_calls_per_tenant": mt if mt > 0 else None,
        "unlimited": _unlimited(),
        "redis_backend": False,
        "live_calls_global": None,
    }
    r = _client()
    if r:
        try:
            out["redis_backend"] = True
            out["live_calls_global"] = int(r.get(_KEY_GLOBAL) or 0)
        except Exception as e:
            out["redis_error"] = str(e)
    with _fallback_lock:
        out["live_calls_global_fallback"] = _fallback_global
        out["fallback_tenant_slots"] = dict(_fallback_tenant)
    return out
