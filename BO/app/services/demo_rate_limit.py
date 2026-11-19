"""Rate limits for public website demo endpoints (IP + phone)."""
from __future__ import annotations

import logging
import time

from app.config import get_settings

logger = logging.getLogger(__name__)


def _redis():
    try:
        from app.utils.cache import cache_client

        return cache_client
    except Exception:
        return None


def check_demo_chat_ip_limit(client_ip: str | None) -> tuple[bool, int]:
    """Return (allowed, retry_after_seconds)."""
    client = _redis()
    if not client:
        return True, 0
    ip = (client_ip or "unknown").strip() or "unknown"
    limit = max(1, int(get_settings().DEMO_CHAT_RATE_LIMIT_PER_MINUTE))
    minute = int(time.time() // 60)
    key = f"demo:chat:ip:{ip}:{minute}"
    try:
        count = client.incr(key)
        if count == 1:
            client.expire(key, 120)
        if count > limit:
            return False, 60 - (int(time.time()) % 60)
        return True, 0
    except Exception as e:
        logger.warning("demo chat rate limit error: %s", e)
        return True, 0


def check_demo_call_limits(client_ip: str | None, phone_e164: str) -> tuple[bool, str]:
    """Return (allowed, user_message)."""
    client = _redis()
    if not client:
        return True, ""
    ip = (client_ip or "unknown").strip() or "unknown"
    phone = (phone_e164 or "").strip()
    hour = int(time.time() // 3600)
    per_ip = max(1, int(get_settings().DEMO_CALL_RATE_LIMIT_PER_HOUR_IP))
    per_phone = max(1, int(get_settings().DEMO_CALL_RATE_LIMIT_PER_HOUR_PHONE))

    try:
        ip_key = f"demo:call:ip:{ip}:{hour}"
        ip_count = client.incr(ip_key)
        if ip_count == 1:
            client.expire(ip_key, 7200)
        if ip_count > per_ip:
            return False, "Too many demo calls from your network. Please try again later."

        if phone:
            ph_key = f"demo:call:phone:{phone}:{hour}"
            ph_count = client.incr(ph_key)
            if ph_count == 1:
                client.expire(ph_key, 7200)
            if ph_count > per_phone:
                return False, "This number has reached the demo call limit. Please try again later."
        return True, ""
    except Exception as e:
        logger.warning("demo call rate limit error: %s", e)
        return True, ""


def check_demo_whatsapp_limits(client_ip: str | None, phone_e164: str) -> tuple[bool, str]:
    """Separate bucket from voice demo calls (same IP testing both should not block WhatsApp)."""
    client = _redis()
    if not client:
        return True, ""
    ip = (client_ip or "unknown").strip() or "unknown"
    phone = (phone_e164 or "").strip()
    hour = int(time.time() // 3600)
    per_ip = max(1, int(get_settings().DEMO_WHATSAPP_RATE_LIMIT_PER_HOUR_IP))
    per_phone = max(1, int(get_settings().DEMO_WHATSAPP_RATE_LIMIT_PER_HOUR_PHONE))

    try:
        ip_key = f"demo:whatsapp:ip:{ip}:{hour}"
        ip_count = client.incr(ip_key)
        if ip_count == 1:
            client.expire(ip_key, 7200)
        if ip_count > per_ip:
            return (
                False,
                "Too many WhatsApp demo requests from your network. Please try again in about an hour.",
            )

        if phone:
            ph_key = f"demo:whatsapp:phone:{phone}:{hour}"
            ph_count = client.incr(ph_key)
            if ph_count == 1:
                client.expire(ph_key, 7200)
            if ph_count > per_phone:
                return (
                    False,
                    "This number has reached the WhatsApp demo limit. Please try again later.",
                )
        return True, ""
    except Exception as e:
        logger.warning("demo whatsapp rate limit error: %s", e)
        return True, ""
