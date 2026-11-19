import logging
import time
import uuid

from fastapi import FastAPI, Request, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager
from starlette.types import ASGIApp, Receive, Scope, Send

from app.config import get_settings
from app.database import engine, Base
from app.api import api_router
from app.api.admin import router as admin_router

settings = get_settings()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
# Stripe SDK logs every API call at INFO (including expected 400s for stale customer ids).
logging.getLogger("stripe").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Correlation-ID middleware (pure ASGI - WebSocket safe)
# ---------------------------------------------------------------------------
class CorrelationIDMiddleware:
    """Attaches a unique request_id to every HTTP request for tracing."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] == "http":
            request_id = uuid.uuid4().hex[:12]
            scope.setdefault("state", {})
            scope["state"]["request_id"] = request_id

            async def send_with_header(message):
                if message["type"] == "http.response.start":
                    headers = list(message.get("headers", []))
                    headers.append((b"x-request-id", request_id.encode()))
                    message["headers"] = headers
                await send(message)

            await self.app(scope, receive, send_with_header)
        else:
            await self.app(scope, receive, send)


# ---------------------------------------------------------------------------
# Request logging middleware (pure ASGI - WebSocket safe)
# ---------------------------------------------------------------------------
class RequestLoggingMiddleware:
    """Logs method, path, status code, and duration for every HTTP request."""

    SKIP = frozenset({"/health", "/ping", "/docs", "/openapi.json", "/redoc"})

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        if path in self.SKIP:
            await self.app(scope, receive, send)
            return

        method = scope.get("method", "?")
        start = time.perf_counter()
        status_code = 500

        async def capture_send(message):
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message.get("status", 500)
            await send(message)

        try:
            await self.app(scope, receive, capture_send)
        finally:
            duration_ms = (time.perf_counter() - start) * 1000
            req_id = scope.get("state", {}).get("request_id", "-")
            logger.info(
                "%s %s %d %.1fms rid=%s",
                method, path, status_code, duration_ms, req_id,
            )


# ---------------------------------------------------------------------------
# Sentry (error tracking)
# ---------------------------------------------------------------------------
if settings.SENTRY_DSN:
    import sentry_sdk
    sentry_sdk.init(
        dsn=settings.SENTRY_DSN,
        traces_sample_rate=0.1,
        environment="production" if not settings.DEBUG else "development",
        release=settings.APP_VERSION,
    )
    logger.info("Sentry initialized")


# ---------------------------------------------------------------------------
# Lifespan
# ---------------------------------------------------------------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting %s v%s", settings.APP_NAME, settings.APP_VERSION)

    if settings.ADMIN_EMAIL and settings.ADMIN_PASSWORD:
        try:
            from app.database import SessionLocal
            from app.models.admin_user import AdminUser
            from app.utils.auth_utils import hash_password
            db = SessionLocal()
            if db.query(AdminUser).count() == 0:
                admin = AdminUser(
                    email=settings.ADMIN_EMAIL,
                    password_hash=hash_password(settings.ADMIN_PASSWORD),
                    full_name="Super Admin",
                    role="super_admin",
                )
                db.add(admin)
                db.commit()
                logger.info("Created initial super admin: %s", settings.ADMIN_EMAIL)
            db.close()
        except Exception as e:
            logger.warning("Could not seed admin: %s", e)

    if settings.DEMO_TENANT_ID and settings.DEMO_OWNER_EMAIL and settings.DEMO_OWNER_PASSWORD:
        try:
            from app.database import SessionLocal
            from app.services.demo_owner_sync import sync_demo_owner_user

            db = SessionLocal()
            sync_demo_owner_user(db)
            db.close()
        except Exception as e:
            logger.warning("Could not sync demo owner user: %s", e)

    try:
        from app.services.realtime_bridge import handle_twilio_stream  # noqa: F401

        logger.info("Voice realtime bridge loaded")
    except Exception as e:
        logger.error("Voice realtime bridge failed to import (check UTF-8 in prompts/realtime_bridge): %s", e)
        raise

    try:
        from app.database import SessionLocal
        from app.services.agent_profile_service import seed_platform_agent_templates

        db = SessionLocal()
        n = seed_platform_agent_templates(db)
        if n:
            logger.info("Seeded %s platform agent profile templates", n)
        db.close()
    except Exception as e:
        logger.warning("Could not seed agent profiles: %s", e)

    webhook = (settings.WEBHOOK_BASE_URL or "").lower()
    if "trycloudflare.com" in webhook or "cloudflare" in webhook:
        logger.warning(
            "WEBHOOK_BASE_URL uses Cloudflare tunnel. For Media Stream WebSockets: run "
            "cloudflared tunnel --url http://127.0.0.1:8000 (use 127.0.0.1 not localhost). "
            "See CLOUDFLARE_TUNNEL_SETUP.md"
        )
    yield
    logger.info("Shutting down...")


# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------
app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description=(
        "Enterprise AI Cold Calling Agent Platform API.\n\n"
        "## Authentication\n"
        "All tenant endpoints require a Bearer token via the `Authorization` header.\n"
        "Admin endpoints use a separate admin JWT with `type: admin`.\n\n"
        "## Rate Limiting\n"
        "API requests are rate-limited per user (or IP for unauthenticated). "
        "Sensitive endpoints (login, register) have stricter limits. "
        "429 responses include a `Retry-After` header.\n\n"
        "## Monitoring\n"
        "- `GET /health` - basic health check\n"
        "- `GET /ping` - minimal connectivity check\n"
        "- `GET /metrics` - Prometheus metrics (if enabled)\n"
        "- `GET /api/health/scale` - live call capacity snapshot\n"
    ),
    lifespan=lifespan,
)

# -- CORS --
if settings.CORS_ALLOWED_ORIGINS:
    _cors_origins = list(dict.fromkeys(o.strip() for o in settings.CORS_ALLOWED_ORIGINS.split(",") if o.strip()))
else:
    _cors_origins = [
        settings.FRONTEND_URL,
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]
    if settings.CORS_EXTRA_ORIGINS:
        _cors_origins.extend([o.strip() for o in settings.CORS_EXTRA_ORIGINS.split(",") if o.strip()])
    _cors_origins = list(dict.fromkeys(o for o in _cors_origins if o))

_cors_mw_kwargs: dict = {
    "allow_origins": _cors_origins,
    "allow_credentials": True,
    "allow_methods": ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    "allow_headers": [
        "Authorization",
        "Content-Type",
        "Accept",
        "Origin",
        "X-Requested-With",
        "Cache-Control",
        "Pragma",
    ],
    "expose_headers": ["Retry-After", "X-Request-Id"],
}
_cors_regex = (settings.CORS_ALLOW_ORIGIN_REGEX or "").strip()
if _cors_regex:
    _cors_mw_kwargs["allow_origin_regex"] = _cors_regex

app.add_middleware(CORSMiddleware, **_cors_mw_kwargs)

from app.middleware.rate_limit import RateLimitMiddleware
app.add_middleware(RateLimitMiddleware)
app.add_middleware(RequestLoggingMiddleware)
app.add_middleware(CorrelationIDMiddleware)

logger.info(
    "CORS: %d explicit origin(s)%s | Rate limiting: enabled",
    len(_cors_origins),
    f", allow_origin_regex={_cors_regex!r}" if _cors_regex else "",
)


# ---------------------------------------------------------------------------
# Exception handlers
# ---------------------------------------------------------------------------
def _add_cors_headers_to_response(response: JSONResponse, request: Request) -> JSONResponse:
    origin = request.headers.get("origin")
    if origin and origin in _cors_origins:
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Access-Control-Allow-Credentials"] = "true"
    return response


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    errors = []
    for err in exc.errors():
        errors.append({
            "field": ".".join(str(x) for x in err.get("loc", [])),
            "message": err.get("msg", ""),
            "type": err.get("type", ""),
        })
    response = JSONResponse(
        status_code=422,
        content={"detail": errors, "code": "VALIDATION_ERROR"},
    )
    return _add_cors_headers_to_response(response, request)


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    response = JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
    return _add_cors_headers_to_response(response, request)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled exception: %s", exc)
    response = JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"},
    )
    return _add_cors_headers_to_response(response, request)


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
app.include_router(api_router, prefix="/api")
app.include_router(admin_router, prefix="/api/admin", tags=["Admin"])

if settings.PROMETHEUS_ENABLED:
    try:
        from prometheus_fastapi_instrumentator import Instrumentator
        Instrumentator(
            should_ignore_untemplated=True,
            excluded_handlers=["/health", "/ping", "/metrics"],
        ).instrument(app).expose(app, endpoint="/metrics")
        logger.info("Prometheus /metrics endpoint enabled")
    except ImportError:
        logger.warning("prometheus-fastapi-instrumentator not installed; /metrics disabled")


@app.get("/")
def root():
    return {
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "docs": "/docs",
        "health": "/health",
        "scale": "/api/health/scale",
        "api": "/api",
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "version": settings.APP_VERSION,
        "app": settings.APP_NAME,
    }


@app.get("/ping")
def ping():
    """Minimal endpoint for quick connectivity check (no DB, no deps)."""
    return {"pong": True}
