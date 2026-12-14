import re
import logging
from pathlib import Path
import os

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings
from functools import lru_cache

_boot_logger = logging.getLogger("app.config")


def stripe_publishable_secret_match(publishable_key: str, secret_key: str) -> bool:
    """
    True if keys are empty, or if pk_/sk_/rk_ keys appear to belong to the same Stripe account/mode.
    Mismatched pairs cause Stripe.js to return 401 on setup_intent/payment_intent confirm.
    """
    pk = (publishable_key or "").strip()
    sk = (secret_key or "").strip()
    if not pk or not sk:
        return True

    def _body_and_mode(k: str) -> tuple[str | None, str | None]:
        for prefix, mode in (
            ("pk_test_", "test"),
            ("pk_live_", "live"),
            ("sk_test_", "test"),
            ("sk_live_", "live"),
            ("rk_test_", "test"),
            ("rk_live_", "live"),
        ):
            if k.startswith(prefix):
                return k[len(prefix) :], mode
        return None, None

    bp, pk_mode = _body_and_mode(pk)
    bs, sk_mode = _body_and_mode(sk)
    if not bp or not bs or not pk_mode or not sk_mode:
        return True
    if pk_mode != sk_mode:
        return False
    # Standard Stripe API keys share the same account id prefix (typically 17 chars).
    n = min(17, len(bp), len(bs))
    if n < 12:
        return True
    return bp[:n] == bs[:n]


class Settings(BaseSettings):
    # Application
    APP_NAME: str = "Enterprise AI Calling Agent"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False
    SECRET_KEY: str = "change-me-in-production-use-a-strong-random-key"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # Database
    DATABASE_URL: str = "postgresql://postgres:postgres@localhost:5432/ai_calling"
    # Per-process pool. Total connections = (uvicorn workers + celery workers)
    # x (DB_POOL_SIZE + DB_MAX_OVERFLOW); keep it under Postgres max_connections.
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20
    DB_POOL_TIMEOUT: int = 30
    DB_STATEMENT_TIMEOUT: str = "30s"

    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"
    REDIS_CACHE_TTL: int = 300  # Cache TTL in seconds (5 minutes)
    # Campaign dialing: uses Celery when workers are online; otherwise in-process on the API server.
    CAMPAIGN_USE_CELERY: bool = True

    # Rate Limiting
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_PER_MINUTE: int = 300  # Requests per minute per user (increased for dashboard parallel calls)
    RATE_LIMIT_PER_HOUR: int = 10000  # Requests per hour per user
    
    # API Rate Limits (external services)
    TWILIO_RATE_LIMIT_PER_SECOND: int = 1  # Twilio allows ~1 call/second per account
    OPENAI_RATE_LIMIT_PER_MINUTE: int = 50  # Adjust based on your OpenAI tier
    OPENAI_RATE_LIMIT_PER_DAY: int = 10000  # Adjust based on your OpenAI tier

    # Live call capacity (Part 1 - backpressure). Counts concurrent AI-bridged media streams.
    # 0 = unlimited for that dimension. Requires Redis for accurate counts across multiple workers.
    MAX_CONCURRENT_LIVE_CALLS_GLOBAL: int = 0
    MAX_CONCURRENT_LIVE_CALLS_PER_TENANT: int = 0

    # Pinecone
    PINECONE_API_KEY: str = ""
    PINECONE_INDEX_NAME: str = "ai-calling-kb"

    # ElevenLabs (TTS for voice calls when VOICE_TTS_PROVIDER=elevenlabs)
    ELEVENLABS_API_KEY: str = ""
    VOICE_TTS_PROVIDER: str = "openai"  # openai | elevenlabs

    # OpenAI
    OPENAI_API_KEY: str = ""
    # Realtime voice (GA API - do not use OpenAI-Beta: realtime=v1)
    OPENAI_REALTIME_MODEL: str = "gpt-realtime"
    # 1.0 = default TTS speed; 0.9 ~ 10% slower (clearer on phone).
    OPENAI_REALTIME_OUTPUT_SPEED: float = 0.9
    # Server VAD: higher threshold = less reaction to background noise (0.0-1.0).
    OPENAI_REALTIME_VAD_THRESHOLD: float = 0.62
    OPENAI_REALTIME_SILENCE_DURATION_MS: int = 450
    OPENAI_REALTIME_PREFIX_PADDING_MS: int = 200
    # far_field helps phone lines with ambient noise; near_field for headset-only.
    OPENAI_REALTIME_NOISE_REDUCTION: str = "far_field"
    # Caller STT for goodbye detection and transcripts (Realtime session audio.input.transcription).
    OPENAI_REALTIME_INPUT_TRANSCRIPTION_MODEL: str = "whisper-1"
    CHAT_ANALYZE_MODEL: str = "gpt-4.1"
    CHAT_REPLY_MODEL: str = "gpt-4.1"
    # Chat KB retrieval (per-tenant/project; tune via env on each deployment)
    CHAT_KB_STRONG_SCORE: float = 0.55
    CHAT_KB_WEAK_SCORE: float = 0.20
    CHAT_KB_MAX_PASSAGES: int = 3
    CHAT_FAQ_SEMANTIC_THRESHOLD: float = 0.82
    CHAT_KB_INGEST_MODEL: str = ""  # empty → gpt-4o-mini
    CHAT_KB_PROFILE_MAX_INPUT_CHARS: int = 48000
    CHAT_KB_INGEST_SEGMENT_CHARS: int = 12000
    CHAT_KB_PROJECT_FAQ_COUNT: int = 40
    CHAT_KB_DOCUMENT_FAQ_COUNT: int = 50
    # Never let a hung OpenAI call hold a request thread open indefinitely.
    OPENAI_TIMEOUT_SECONDS: float = 30.0
    OPENAI_MAX_RETRIES: int = 2

    # Store defaults - overridable per deployment, never assume one market
    DEFAULT_STORE_TIMEZONE: str = "UTC"
    DEFAULT_STORE_CURRENCY: str = "USD"
    DEFAULT_STORE_LANGUAGE: str = ""  # "" = reply in the customer's language

    # Twilio
    TWILIO_ACCOUNT_SID: str = ""
    TWILIO_AUTH_TOKEN: str = ""
    # Outbound async AMD (voicemail detection). When off, media stream starts on answer with no AMD wait.
    TWILIO_OUTBOUND_AMD_ENABLED: bool = True
    # False (default): start media stream immediately on answer — low latency. AMD only hangs up on voicemail.
    # True: legacy — silent hold until AMD completes, then attach stream (adds ~3–8s dead air).
    TWILIO_OUTBOUND_AMD_GATE_STREAM: bool = False
    # When AMD returns "unknown", still connect the agent (some carriers never send "human").
    TWILIO_AMD_CONNECT_ON_UNKNOWN: bool = True
    # machine_start is often voicemail OR a false positive on mobile; default=False connects the AI.
    TWILIO_AMD_HANGUP_ON_MACHINE_START: bool = False
    # Outbound: do not speak until the lead says hello / any clear speech (avoids greeting mid-pickup).
    OUTBOUND_WAIT_FOR_CALLEE_SPEECH: bool = True
    # Local development only: accept provider webhooks that carry no signature.
    ALLOW_UNSIGNED_WEBHOOKS: bool = False

    # Google OAuth2
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GOOGLE_REDIRECT_URI: str = "http://localhost:8000/api/integrations/google/callback"

    # Zoho CRM OAuth2
    ZOHO_CLIENT_ID: str = ""
    ZOHO_CLIENT_SECRET: str = ""
    ZOHO_REDIRECT_URI: str = "http://localhost:8000/api/integrations/crm/zoho/callback"

    # Salesforce OAuth2
    SALESFORCE_CLIENT_ID: str = ""
    SALESFORCE_CLIENT_SECRET: str = ""
    SALESFORCE_REDIRECT_URI: str = "http://localhost:8000/api/integrations/crm/salesforce/callback"

    # HubSpot OAuth2
    HUBSPOT_CLIENT_ID: str = ""
    HUBSPOT_CLIENT_SECRET: str = ""
    HUBSPOT_REDIRECT_URI: str = "http://localhost:8000/api/integrations/crm/hubspot/callback"

    # Brevo (no OAuth, uses API key)
    # API key is stored per-tenant, no global key needed

    # Stripe
    STRIPE_SECRET_KEY: str = ""
    STRIPE_PUBLISHABLE_KEY: str = ""
    STRIPE_WEBHOOK_SECRET: str = ""

    @field_validator("STRIPE_SECRET_KEY", "STRIPE_PUBLISHABLE_KEY", "STRIPE_WEBHOOK_SECRET", mode="before")
    @classmethod
    def _strip_stripe_secrets(cls, v: object) -> str:
        if v is None:
            return ""
        s = str(v).strip()
        if s.startswith("\ufeff"):
            s = s.lstrip("\ufeff")
        return s
    # Comma-separated login emails that may assign any package without Stripe (dev / QA only).
    BILLING_BYPASS_EMAILS: str = ""
    # Email-list overrides (BILLING_BYPASS_EMAILS, FULL_PLATFORM_ACCESS_EMAILS) are
    # ignored unless this is explicitly enabled. Grant real access through the
    # admin panel or users.full_platform_access instead.
    ALLOW_EMAIL_ACCESS_OVERRIDES: bool = False

    # Frontend
    FRONTEND_URL: str = "http://localhost:5173"
    # Optional public API base for email links (e.g. https://api.example.com). If empty, derived from FRONTEND_URL.
    PUBLIC_API_URL: str = ""
    CORS_EXTRA_ORIGINS: str = ""  # Comma-separated extra origins (deprecated: use CORS_ALLOWED_ORIGINS)
    # CORS: comma-separated list. If set, used as the full list. If empty, uses FRONTEND_URL + common dev origins + CORS_EXTRA_ORIGINS
    CORS_ALLOWED_ORIGINS: str = ""
    # Optional regex (e.g. https://.+[.]trycloudflare[.]com - use [.] not \\. in .env for Docker) for quick-tunnel frontends.
    CORS_ALLOW_ORIGIN_REGEX: str = ""

    # Encryption key for storing Google tokens
    ENCRYPTION_KEY: str = "change-me-use-fernet-key"

    # Webhook
    WEBHOOK_BASE_URL: str = "http://localhost:8000"
    # Meta WhatsApp webhook verify token (hub.verify_token). Set in Meta Developer -> WhatsApp -> Configuration.
    WHATSAPP_WEBHOOK_VERIFY_TOKEN: str = ""
    # Meta App Secret used to verify X-Hub-Signature-256 on inbound webhooks.
    # Strongly recommended: without it anyone can POST fake inbound messages.
    WHATSAPP_APP_SECRET: str = ""
    # Approved Meta template for embed website "Start on WhatsApp" (business-initiated first message).
    WHATSAPP_EMBED_WELCOME_TEMPLATE: str = ""
    WHATSAPP_EMBED_WELCOME_TEMPLATE_LANGUAGE: str = "en_US"

    @model_validator(mode="after")
    def _validate_settings(self):
        """Validate critical settings at startup."""
        url = (self.WEBHOOK_BASE_URL or "").strip()
        if url and re.search(r":\d+:\d+", url):
            raise ValueError(
                f"WEBHOOK_BASE_URL is malformed: '{url}'. "
                "Use a single port, e.g. https://api.yourdomain.com or https://xxx.trycloudflare.com. "
                "Do NOT concatenate frontend (5173) and backend (8000) ports."
            )

        _insecure_defaults = {
            "change-me-in-production-use-a-strong-random-key",
            "change-me-use-fernet-key",
            "dev-secret-key-change-in-production",
            "dev-encryption-key-change-in-production",
        }
        if not self.DEBUG:
            if self.SECRET_KEY in _insecure_defaults:
                _boot_logger.critical("SECRET_KEY is using an insecure default - rotate it immediately.")
            if self.ENCRYPTION_KEY in _insecure_defaults:
                _boot_logger.critical("ENCRYPTION_KEY is using an insecure default - rotate it immediately.")

        required_at_boot = {
            "DATABASE_URL": self.DATABASE_URL,
            "SECRET_KEY": self.SECRET_KEY,
        }
        missing = [k for k, v in required_at_boot.items() if not v]
        if missing:
            raise ValueError(f"Critical environment variables missing: {', '.join(missing)}")

        optional_warnings = {
            "OPENAI_API_KEY": self.OPENAI_API_KEY,
            "TWILIO_ACCOUNT_SID": self.TWILIO_ACCOUNT_SID,
            "TWILIO_AUTH_TOKEN": self.TWILIO_AUTH_TOKEN,
            "REDIS_URL": self.REDIS_URL,
        }
        for k, v in optional_warnings.items():
            if not v:
                _boot_logger.warning("Optional but recommended variable %s is empty; related features will be disabled.", k)

        if self.STRIPE_SECRET_KEY and self.STRIPE_PUBLISHABLE_KEY:
            if not stripe_publishable_secret_match(self.STRIPE_PUBLISHABLE_KEY, self.STRIPE_SECRET_KEY):
                _boot_logger.error(
                    "STRIPE_PUBLISHABLE_KEY and STRIPE_SECRET_KEY do not look like a matching pair "
                    "(same Stripe account, same mode test/live). "
                    "Copy both from Developers -> API keys in one dashboard; Stripe.js will return 401 on confirm until fixed."
                )

        return self

    # Phone Number Auto-Provisioning
    PHONE_NUMBER_POOL_SIZE: int = 100  # How many numbers to buy at once
    PHONE_NUMBER_DEFAULT_REGION: str = "US"
    PHONE_NUMBER_RELEASE_GRACE_DAYS: int = 30  # Grace period before releasing number on cancel
    AUTO_PROVISION_ENABLED: bool = True  # Enable auto-provisioning on subscription

    # Email (SMTP or SendGrid API)
    SMTP_HOST: str = ""  # e.g., smtp.gmail.com, smtp.sendgrid.net
    SMTP_PORT: int = 587
    SMTP_USER: str = ""  # SMTP username
    SMTP_PASSWORD: str = ""  # SMTP password
    SMTP_FROM: str = ""  # From email address (defaults to SMTP_USER if not set)

    # SendGrid API (uses HTTPS, avoids SMTP port blocking on cloud VMs)
    SENDGRID_API_KEY: str = ""  # Create at sendgrid.com -> Settings -> API Keys
    SENDGRID_FROM_EMAIL: str = ""  # Verified sender, e.g. noreply@yourdomain.com

    # Gmail API (uses HTTPS, avoids SMTP port blocking)
    GMAIL_CLIENT_ID: str = ""  # From Google Cloud Console
    GMAIL_CLIENT_SECRET: str = ""
    GMAIL_REFRESH_TOKEN: str = ""  # One-time OAuth flow; see EMAIL_VERIFICATION_SETUP.md
    GMAIL_FROM_EMAIL: str = ""  # Gmail address that authorized the app

    # Monitoring
    SENTRY_DSN: str = ""
    PROMETHEUS_ENABLED: bool = True

    # Main app: comma-separated emails that get all features + no plan/onboarding gate (matches users.full_platform_access behavior)
    FULL_PLATFORM_ACCESS_EMAILS: str = ""

    # Admin Panel - first super admin (optional, for initial setup)
    ADMIN_EMAIL: str = ""
    ADMIN_PASSWORD: str = ""

    # Public website Try Live Demo (/demo) - isolated tenant; see scripts/seed_website_demo_tenant.py
    DEMO_PUBLIC_ENABLED: bool = False
    DEMO_TENANT_ID: str = ""
    # JSON maps: {"customer-support":"<uuid>", "ecommerce-order-taker":"<uuid>"}
    DEMO_CHAT_PROJECT_IDS: str = ""
    # JSON map: {"marketing-pro":"<campaign-uuid>", ...} - optional if campaigns seeded by preset
    DEMO_CAMPAIGN_IDS: str = ""
    DEMO_CHAT_RATE_LIMIT_PER_MINUTE: int = 30
    DEMO_CALL_RATE_LIMIT_PER_HOUR_IP: int = 10
    DEMO_CALL_RATE_LIMIT_PER_HOUR_PHONE: int = 3
    DEMO_WHATSAPP_RATE_LIMIT_PER_HOUR_IP: int = 30
    DEMO_WHATSAPP_RATE_LIMIT_PER_HOUR_PHONE: int = 10
    # Main app login for the isolated demo tenant (synced on API startup + seed script)
    DEMO_OWNER_EMAIL: str = ""
    DEMO_OWNER_PASSWORD: str = ""
    # Optional E.164 digits for public wa.me links (skip Meta lookup). Example: 14155551234
    DEMO_WHATSAPP_NUMBER: str = ""

    class Config:
        # Find .env file in project root
        # config.py is in backend/app/config.py, so go up 2 levels to project root
        _project_root = Path(__file__).parent.parent.parent
        _env_file = _project_root / ".env"
        
        # Try multiple locations - use the first one that exists
        if _env_file.exists():
            env_file = str(_env_file.resolve())
        elif Path(".env").exists():
            env_file = str(Path(".env").resolve())
        elif Path("../.env").exists():
            env_file = str(Path("../.env").resolve())
        else:
            env_file = str(_env_file.resolve())  # Default to project root even if doesn't exist
        
        env_file_encoding = "utf-8"
        case_sensitive = True


@lru_cache()
def get_settings() -> Settings:
    import logging
    logger = logging.getLogger(__name__)
    
    settings = Settings()
    
    # Debug logging
    env_file_path = Settings.Config.env_file
    if env_file_path:
        logger.info(f"Loading .env from: {env_file_path}")
    else:
        logger.warning("No .env file found in expected locations")
    
    # Check if Zoho credentials are loaded
    if settings.ZOHO_CLIENT_ID:
        logger.info(f"✓ Zoho Client ID loaded: {settings.ZOHO_CLIENT_ID[:15]}...")
    else:
        logger.warning("✗ Zoho Client ID is empty. Check .env file.")
    
    return settings
