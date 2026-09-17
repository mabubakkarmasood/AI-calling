"""Normalize and validate company/store domains."""
from __future__ import annotations

from urllib.parse import urlparse


class DomainValidationError(ValueError):
    pass


def normalize_domain(url: str) -> str:
    """Return canonical https://hostname (no path, no trailing slash)."""
    raw = (url or "").strip()
    if not raw:
        raise DomainValidationError("Domain is required")

    if not raw.startswith(("http://", "https://")):
        raw = f"https://{raw}"

    parsed = urlparse(raw)
    host = (parsed.netloc or parsed.path.split("/")[0] or "").lower().strip()
    if not host or "." not in host:
        raise DomainValidationError("Enter a valid domain, e.g. https://mystore.com")

    if host.startswith("www."):
        host = host[4:]

    return f"https://{host}"


def store_domain_host(store_domain: str | None) -> str:
    """Extract bare hostname from store_domain (https://host or host)."""
    if not store_domain or not str(store_domain).strip():
        return ""
    raw = str(store_domain).strip().lower()
    if "://" in raw:
        host = (urlparse(raw).netloc or "").lower()
    else:
        host = raw.split("/")[0].lower()
    return host.removeprefix("www.")
