import asyncio
import logging
from concurrent.futures import ThreadPoolExecutor
from fastapi import FastAPI, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager

from app.config import get_settings
from app.database import engine, Base
from app.api import api_router
from app.api.admin import router as admin_router  # sub-package with all admin modules

settings = get_settings()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

_executor = ThreadPoolExecutor(max_workers=1)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifecycle events."""
    logger.info("Starting %s v%s", settings.APP_NAME, settings.APP_VERSION)
    # Seed first admin if ADMIN_EMAIL/ADMIN_PASSWORD set and no admins exist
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
    webhook = (settings.WEBHOOK_BASE_URL or "").lower()
    if "trycloudflare.com" in webhook or "cloudflare" in webhook:
        logger.warning(
            "WEBHOOK_BASE_URL uses Cloudflare tunnel. For Media Stream WebSockets: run "
            "cloudflared tunnel --url http://127.0.0.1:8000 (use 127.0.0.1 not localhost). "
            "See CLOUDFLARE_TUNNEL_SETUP.md"
        )
    # Create tables in thread pool so slow/unreachable DB does not block startup
    loop = asyncio.get_event_loop()
    try:
        await asyncio.wait_for(
            loop.run_in_executor(_executor, lambda: Base.metadata.create_all(bind=engine)),
            timeout=15.0,
        )
        logger.info("Database tables ready")
        # Seed first admin if ADMIN_EMAIL/ADMIN_PASSWORD set and no admins exist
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
    except asyncio.TimeoutError:
        logger.warning("Database table creation timed out (DB may be slow/unreachable). App will serve; DB ops may fail.")
    except Exception as e:
        logger.warning("Database table creation failed: %s. App will serve; DB ops may fail.", e)
    yield
    _executor.shutdown(wait=False)
    logger.info("Shutting down...")


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="Enterprise AI Cold Calling Agent Platform",
    lifespan=lifespan,
)

# CORS middleware - must use explicit origins when allow_credentials=True (cannot use "*")
# Fully configurable via .env: set CORS_ALLOWED_ORIGINS to control allowed origins (comma-separated)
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
    _cors_origins = list(dict.fromkeys(o for o in _cors_origins if o))  # remove empty and duplicates

_cors_mw_kwargs: dict = {
    "allow_origins": _cors_origins,
    "allow_credentials": True,
    "allow_methods": ["*"],
    "allow_headers": ["*"],
    "expose_headers": ["*"],
}
_cors_regex = (settings.CORS_ALLOW_ORIGIN_REGEX or "").strip()
if _cors_regex:
    _cors_mw_kwargs["allow_origin_regex"] = _cors_regex

app.add_middleware(CORSMiddleware, **_cors_mw_kwargs)
logger.info(
    "CORS: %d explicit origin(s)%s",
    len(_cors_origins),
    f", allow_origin_regex={_cors_regex!r}" if _cors_regex else "",
)


def _add_cors_headers_to_response(response: JSONResponse, request: Request) -> JSONResponse:
    """Ensure CORS headers are on error responses (some error paths bypass CORS middleware)."""
    origin = request.headers.get("origin")
    if origin and origin in _cors_origins:
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Access-Control-Allow-Credentials"] = "true"
    return response


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    """Ensure CORS headers on HTTPException responses (401, 403, 404, 500, etc)."""
    response = JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
    return _add_cors_headers_to_response(response, request)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Catch unhandled exceptions and return JSON with CORS headers."""
    logger.exception("Unhandled exception: %s", exc)
    response = JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"},
    )
    return _add_cors_headers_to_response(response, request)


# NOTE: Do NOT add BaseHTTPMiddleware subclasses here — they break WebSocket connections.
# RateLimitMiddleware and VoiceRequestLogMiddleware were removed because Starlette's
# BaseHTTPMiddleware silently drops WebSocket upgrades, which prevents Twilio Media Stream.

# Include API routes
app.include_router(api_router, prefix="/api")
app.include_router(admin_router, prefix="/api/admin", tags=["Admin"])


@app.get("/")
def root():
    """Root route - useful when accessing via tunnel. Points to API docs."""
    return {
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "docs": "/docs",
        "health": "/health",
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
