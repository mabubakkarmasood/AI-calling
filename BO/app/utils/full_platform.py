"""Full main-app access: DB flag on user and/or comma-separated emails in settings."""
from __future__ import annotations

from app.config import get_settings
from app.models.user import User


def email_in_full_platform_whitelist(email: str | None) -> bool:
    raw = get_settings().FULL_PLATFORM_ACCESS_EMAILS or ""
    allow = {e.strip().lower() for e in raw.split(",") if e.strip()}
    return (email or "").strip().lower() in allow


def user_has_full_platform_access(user: User) -> bool:
    if user.full_platform_access:
        return True
    return email_in_full_platform_whitelist(user.email)
