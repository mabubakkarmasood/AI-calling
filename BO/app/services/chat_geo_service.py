"""IP geolocation for embed chat analytics (consent-aware)."""
from __future__ import annotations

import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)

_GEO_CACHE: dict[str, dict[str, str | None]] = {}


def _normalize_ip(ip: str | None) -> str | None:
    raw = (ip or "").strip()
    if not raw or raw in ("127.0.0.1", "::1", "localhost"):
        return None
    if "," in raw:
        raw = raw.split(",")[0].strip()
    return raw[:64] or None


def lookup_ip_geo(ip: str | None) -> dict[str, str | None]:
    """Best-effort country/region/city from client IP. Returns empty strings when unknown."""
    normalized = _normalize_ip(ip)
    if not normalized:
        return {"country_code": None, "region": None, "city": None, "client_ip": None}

    if normalized in _GEO_CACHE:
        cached = dict(_GEO_CACHE[normalized])
        cached["client_ip"] = normalized
        return cached

    result: dict[str, str | None] = {
        "country_code": None,
        "region": None,
        "city": None,
        "client_ip": normalized,
    }
    try:
        with httpx.Client(timeout=3.0) as client:
            resp = client.get(
                f"http://ip-api.com/json/{normalized}",
                params={"fields": "status,countryCode,regionName,city"},
            )
            if resp.status_code == 200:
                data = resp.json()
                if data.get("status") == "success":
                    result["country_code"] = (data.get("countryCode") or "")[:8] or None
                    result["region"] = (data.get("regionName") or "")[:64] or None
                    result["city"] = (data.get("city") or "")[:128] or None
    except Exception as exc:
        logger.debug("geo lookup failed for %s: %s", normalized, exc)

    _GEO_CACHE[normalized] = {
        "country_code": result["country_code"],
        "region": result["region"],
        "city": result["city"],
    }
    return result
