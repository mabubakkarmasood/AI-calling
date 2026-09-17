"""Per chat-project rate limiting for embed/public chat endpoints."""
from __future__ import annotations

import logging
import time

logger = logging.getLogger(__name__)

_LIMIT_PER_MINUTE = 60


def _redis():
    try:
        from app.utils.cache import cache_client

        return cache_client
    except Exception:
        return None


def check_chat_project_rate_limit(project_id: str) -> tuple[bool, int]:
    """Return (allowed, retry_after_seconds)."""
    client = _redis()
    if not client:
        return True, 0

    minute = int(time.time() // 60)
    key = f"chat:rate:{project_id}:{minute}"
    try:
        count = client.incr(key)
        if count == 1:
            client.expire(key, 120)
        if count > _LIMIT_PER_MINUTE:
            return False, 60 - (int(time.time()) % 60)
        return True, 0
    except Exception as e:
        logger.warning("chat rate limit error: %s", e)
        return True, 0


def increment_chat_stats(project_id: str, *, cache_hit: bool = False, tokens_used: int = 0) -> None:
    client = _redis()
    if not client:
        return
    day = time.strftime("%Y%m%d")
    try:
        client.incr(f"chat:stats:{project_id}:{day}:messages")
        if cache_hit:
            client.incr(f"chat:stats:{project_id}:{day}:cache_hits")
        if tokens_used > 0:
            client.incrby(f"chat:stats:{project_id}:{day}:tokens", tokens_used)
    except Exception as e:
        logger.warning("chat stats increment error: %s", e)


def get_chat_project_stats(project_id: str) -> dict:
    client = _redis()
    if not client:
        return {"messages_today": 0, "cache_hits_today": 0, "tokens_today": 0, "cache_hit_rate": 0.0}
    day = time.strftime("%Y%m%d")
    try:
        messages = int(client.get(f"chat:stats:{project_id}:{day}:messages") or 0)
        hits = int(client.get(f"chat:stats:{project_id}:{day}:cache_hits") or 0)
        tokens = int(client.get(f"chat:stats:{project_id}:{day}:tokens") or 0)
        rate = (hits / messages * 100) if messages else 0.0
        return {
            "messages_today": messages,
            "cache_hits_today": hits,
            "tokens_today": tokens,
            "cache_hit_rate": round(rate, 1),
        }
    except Exception as e:
        logger.warning("chat stats read error: %s", e)
        return {"messages_today": 0, "cache_hits_today": 0, "tokens_today": 0, "cache_hit_rate": 0.0}
