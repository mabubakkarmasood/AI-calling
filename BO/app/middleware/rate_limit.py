"""
Pure-ASGI rate-limiting middleware (WebSocket-safe).

Unlike Starlette's BaseHTTPMiddleware, this does NOT wrap the request/response
cycle, so WebSocket upgrades (Twilio Media Stream) pass through unmodified.
"""
import logging
import time
from starlette.types import ASGIApp, Receive, Scope, Send
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.config import get_settings

logger = logging.getLogger(__name__)

_SKIP_PATHS = frozenset({
    "/health", "/ping", "/docs", "/openapi.json", "/redoc",
    "/api/health/scale",
    "/api/whatsapp/webhook",
})

# Per-path limits; minute counters are keyed per path (see __call__) so a burst of
# unrelated API calls from the same IP cannot exhaust the login/register budget.
_SENSITIVE_PATHS: dict[str, int] = {
    "/api/auth/login": 10,
    "/api/auth/register": 5,
    "/api/auth/send-verification-code": 5,
    "/api/auth/forgot-password/send-code": 5,
    "/api/auth/reset-password": 10,
    "/api/auth/complete-registration": 10,
    "/api/billing/subscribe": 10,
    "/api/billing/webhook": 60,
    "/api/billing/plans": 120,
    "/api/admin/auth/login": 10,
}

_redis_client = None
_redis_init_done = False


def _get_redis():
    global _redis_client, _redis_init_done
    if _redis_init_done:
        return _redis_client
    _redis_init_done = True
    try:
        import redis
        settings = get_settings()
        _redis_client = redis.from_url(
            settings.REDIS_URL,
            decode_responses=True,
            socket_connect_timeout=3,
            socket_timeout=3,
            retry_on_timeout=True,
        )
        _redis_client.ping()
    except Exception as e:
        logger.warning("Redis unavailable for rate limiting: %s", e)
        _redis_client = None
    return _redis_client


class RateLimitMiddleware:
    """ASGI middleware - only intercepts HTTP scope; WebSocket scope passes through."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")

        if path in _SKIP_PATHS or scope.get("method") == "OPTIONS":
            await self.app(scope, receive, send)
            return

        settings = get_settings()
        if not settings.RATE_LIMIT_ENABLED:
            await self.app(scope, receive, send)
            return

        rc = _get_redis()
        if rc is None:
            await self.app(scope, receive, send)
            return

        request = Request(scope)
        user_key = self._extract_user_key(request)

        try:
            per_minute_cap = _SENSITIVE_PATHS.get(path, settings.RATE_LIMIT_PER_MINUTE)
            # Stricter caps must use their own counter. A shared `rl:m:{user_key}` bucket
            # meant many normal API calls (401/403 storm from one browser) incremented the
            # same count as login; then the first POST /auth/login saw count > 10 and 429'd.
            if path in _SENSITIVE_PATHS:
                minute_key = f"rl:m:{user_key}:{path}"
            else:
                minute_key = f"rl:m:{user_key}"
            count = rc.incr(minute_key)
            if count == 1:
                rc.expire(minute_key, 60)
            if count > per_minute_cap:
                response = JSONResponse(
                    status_code=429,
                    content={"detail": f"Rate limit exceeded ({per_minute_cap}/min)", "retry_after": 60},
                    headers={"Retry-After": "60"},
                )
                await response(scope, receive, send)
                return

            hour_key = f"rl:h:{user_key}"
            hcount = rc.incr(hour_key)
            if hcount == 1:
                rc.expire(hour_key, 3600)
            if hcount > settings.RATE_LIMIT_PER_HOUR:
                response = JSONResponse(
                    status_code=429,
                    content={"detail": f"Rate limit exceeded ({settings.RATE_LIMIT_PER_HOUR}/hr)", "retry_after": 3600},
                    headers={"Retry-After": "3600"},
                )
                await response(scope, receive, send)
                return
        except Exception as e:
            logger.error("Rate-limit check failed (allowing request): %s", e)

        await self.app(scope, receive, send)

    @staticmethod
    def _extract_user_key(request: Request) -> str:
        auth = request.headers.get("authorization", "")
        if auth.startswith("Bearer "):
            try:
                from jose import jwt
                settings = get_settings()
                payload = jwt.decode(
                    auth[7:],
                    settings.SECRET_KEY,
                    algorithms=[settings.ALGORITHM],
                    options={"verify_signature": True, "verify_exp": False},
                )
                sub = payload.get("sub")
                if sub:
                    return f"u:{sub}"
            except Exception:
                pass
        client = request.client
        return f"ip:{client.host}" if client else "ip:unknown"
