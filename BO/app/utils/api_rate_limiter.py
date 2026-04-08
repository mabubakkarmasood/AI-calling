"""
Rate limiting utilities for external API calls (Twilio, OpenAI, etc.).
Prevents hitting external API rate limits and ensures fair resource usage.
"""
import time
import logging
import asyncio
from typing import Optional
from collections import defaultdict
import redis
from app.config import get_settings

settings = get_settings()
logger = logging.getLogger(__name__)

# Initialize Redis client for API rate limiting
try:
    api_limiter_client = redis.from_url(
        settings.REDIS_URL,
        decode_responses=True,
        socket_connect_timeout=5,
        socket_timeout=5,
        db=2,  # Use different DB than cache and rate limiting
    )
    api_limiter_client.ping()
except Exception as e:
    logger.warning(f"Redis not available for API rate limiting: {e}")
    api_limiter_client = None


class APIRateLimiter:
    """Rate limiter for external API calls using token bucket algorithm."""

    def __init__(self, service_name: str, requests_per_second: float, requests_per_minute: Optional[int] = None):
        self.service_name = service_name
        self.requests_per_second = requests_per_second
        self.requests_per_minute = requests_per_minute
        self.min_delay = 1.0 / requests_per_second if requests_per_second > 0 else 0
        self.last_call_time = defaultdict(float)

    async def acquire(self, tenant_id: Optional[str] = None) -> bool:
        """
        Acquire permission to make an API call.
        Returns True if allowed, False if rate limited.
        """
        if not api_limiter_client:
            # If Redis unavailable, use in-memory rate limiting (per-process)
            return self._acquire_in_memory(tenant_id)

        key_prefix = f"api_limit:{self.service_name}"
        if tenant_id:
            key_prefix += f":{tenant_id}"

        now = time.time()

        # Check per-second limit
        second_key = f"{key_prefix}:second:{int(now)}"
        second_count = api_limiter_client.incr(second_key)
        if second_count == 1:
            api_limiter_client.expire(second_key, 2)  # Expire after 2 seconds
        
        if second_count > self.requests_per_second:
            logger.warning(f"Rate limit exceeded for {self.service_name}: {second_count} requests/second")
            return False

        # Check per-minute limit if configured
        if self.requests_per_minute:
            minute_key = f"{key_prefix}:minute:{int(now / 60)}"
            minute_count = api_limiter_client.incr(minute_key)
            if minute_count == 1:
                api_limiter_client.expire(minute_key, 120)  # Expire after 2 minutes
            
            if minute_count > self.requests_per_minute:
                logger.warning(f"Rate limit exceeded for {self.service_name}: {minute_count} requests/minute")
                return False

        return True

    def _acquire_in_memory(self, tenant_id: Optional[str] = None) -> bool:
        """Fallback in-memory rate limiting (per-process, not distributed)."""
        key = f"{self.service_name}:{tenant_id or 'global'}"
        now = time.time()
        
        if now - self.last_call_time[key] < self.min_delay:
            return False
        
        self.last_call_time[key] = now
        return True

    async def wait_if_needed(self, tenant_id: Optional[str] = None):
        """Wait if necessary to respect rate limits."""
        key = f"{self.service_name}:{tenant_id or 'global'}"
        now = time.time()
        elapsed = now - self.last_call_time.get(key, 0)
        
        if elapsed < self.min_delay:
            wait_time = self.min_delay - elapsed
            await asyncio.sleep(wait_time)
        
        self.last_call_time[key] = time.time()


# Pre-configured rate limiters for external services
twilio_limiter = APIRateLimiter(
    "twilio",
    requests_per_second=settings.TWILIO_RATE_LIMIT_PER_SECOND,
    requests_per_minute=60,  # Twilio allows ~60 calls/minute
)

openai_limiter = APIRateLimiter(
    "openai",
    requests_per_second=settings.OPENAI_RATE_LIMIT_PER_MINUTE / 60.0,
    requests_per_minute=settings.OPENAI_RATE_LIMIT_PER_MINUTE,
)
