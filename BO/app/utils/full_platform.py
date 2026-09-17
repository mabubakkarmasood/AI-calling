"""Full main-app access: DB flag on user, or an explicitly enabled email override."""
from __future__ import annotations

import logging

from app.config import get_settings
from app.models.user import User

logger = logging.getLogger(__name__)


def email_overrides_enabled() -> bool:
    """Email-list access shortcuts are off unless a deployment opts in."""
    return bool(get_settings().ALLOW_EMAIL_ACCESS_OVERRIDES)


def email_in_full_platform_whitelist(email: str | None) -> bool:
    raw = get_settings().FULL_PLATFORM_ACCESS_EMAILS or ""
    allow = {e.strip().lower() for e in raw.split(",") if e.strip()}
    if not allow:
        return False
    matched = (email or "").strip().lower() in allow
    if matched and not email_overrides_enabled():
        logger.warning(
            "Ignoring FULL_PLATFORM_ACCESS_EMAILS for %s: set "
            "ALLOW_EMAIL_ACCESS_OVERRIDES=true, or set users.full_platform_access.",
            email,
        )
        return False
    return matched


def user_has_full_platform_access(user: User) -> bool:
    if user.full_platform_access:
        return True
    return email_in_full_platform_whitelist(user.email)
