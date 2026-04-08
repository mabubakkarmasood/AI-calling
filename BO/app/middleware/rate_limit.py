"""
Rate limiting middleware using Redis for distributed rate limiting.
Prevents API abuse and ensures fair resource usage.
"""
import time
import logging
from typing import Callable
from fastapi import Request, HTTPException, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
import redis
from app.config import get_settings

settings = get_settings()
logger = logging.getLogger(__name__)

# Initialize Redis client for rate limiting
try:
    redis_client = redis.from_url(
        settings.REDIS_URL,
        decode_responses=True,
        socket_connect_timeout=5,
        socket_timeout=5,
        retry_on_timeout=True,
    )
    redis_client.ping()  # Test connection
except Exception as e:
    logger.warning(f"Redis not available for rate limiting: {e}")
    redis_client = None


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Rate limiting middleware using Redis sliding window algorithm."""

    async def dispatch(self, request: Request, call_next: Callable):
        # Skip rate limiting for health checks, static files, and CORS preflight
        if request.url.path in ["/health", "/docs", "/openapi.json", "/redoc"]:
            return await call_next(request)

        if request.method == "OPTIONS":
            return await call_next(request)

        if not settings.RATE_LIMIT_ENABLED or not redis_client:
            return await call_next(request)

        # Get user identifier (user_id or IP address)
        # Try to get user from JWT token first
        user_id = None
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            try:
                from jose import jwt
                token = auth_header.replace("Bearer ", "")
                # Decode JWT to get user_id for rate limiting
                # We verify signature but allow expired tokens (they'll fail auth later)
                # Use module-level settings variable
                payload = jwt.decode(
                    token, 
                    settings.SECRET_KEY, 
                    algorithms=[settings.ALGORITHM],
                    options={"verify_signature": True, "verify_exp": False}
                )
                if payload and "sub" in payload:
                    user_id = f"user:{payload['sub']}"
            except Exception:
                # Token invalid/expired - use IP instead (this is normal)
                pass
        
        # Fallback to IP address if no authenticated user
        if not user_id:
            user_id = f"ip:{request.client.host}" if request.client else "ip:unknown"

        # Check rate limits
        try:
            # Per-minute limit
            minute_key = f"rate_limit:minute:{user_id}"
            minute_count = redis_client.incr(minute_key)
            if minute_count == 1:
                redis_client.expire(minute_key, 60)
            if minute_count > settings.RATE_LIMIT_PER_MINUTE:
                return JSONResponse(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    content={
                        "detail": f"Rate limit exceeded: {settings.RATE_LIMIT_PER_MINUTE} requests per minute",
                        "retry_after": 60,
                    },
                    headers={"Retry-After": "60"},
                )

            # Per-hour limit
            hour_key = f"rate_limit:hour:{user_id}"
            hour_count = redis_client.incr(hour_key)
            if hour_count == 1:
                redis_client.expire(hour_key, 3600)
            if hour_count > settings.RATE_LIMIT_PER_HOUR:
                return JSONResponse(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    content={
                        "detail": f"Rate limit exceeded: {settings.RATE_LIMIT_PER_HOUR} requests per hour",
                        "retry_after": 3600,
                    },
                    headers={"Retry-After": "3600"},
                )

        except Exception as e:
            logger.error(f"Rate limiting error: {e}")
            # If Redis fails, allow request but log error
            # In production, you might want to fail closed

        return await call_next(request)
