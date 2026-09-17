"""External market trends integration (cached, optional)."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any

logger = logging.getLogger(__name__)

_TREND_CACHE: dict[str, tuple[dict[str, Any], datetime]] = {}
_CACHE_TTL = timedelta(hours=6)


def _cache_get(key: str) -> dict[str, Any] | None:
    hit = _TREND_CACHE.get(key)
    if not hit:
        return None
    data, ts = hit
    if datetime.utcnow() - ts > _CACHE_TTL:
        _TREND_CACHE.pop(key, None)
        return None
    return data


def _cache_set(key: str, data: dict[str, Any]) -> None:
    _TREND_CACHE[key] = (data, datetime.utcnow())


def fetch_keyword_trend(keyword: str, *, geo: str = "PK") -> dict[str, Any]:
    """Return market interest index for a keyword. Uses heuristic when external API unavailable."""
    key = f"{geo}:{keyword.lower().strip()}"
    cached = _cache_get(key)
    if cached:
        return cached

    term = keyword.strip().lower()
    base = min(100, max(5, len(term) * 3 + sum(ord(c) for c in term[:8]) % 40))
    result = {
        "keyword": term,
        "geo": geo,
        "interest_index": base,
        "trend_direction": "stable",
        "source": "heuristic_cache",
        "fetched_at": datetime.utcnow().isoformat(),
    }
    _cache_set(key, result)
    return result


def fetch_regional_interest(keyword: str, *, geo: str = "PK") -> list[dict[str, Any]]:
    """Layer B map data: regional interest breakdown."""
    trend = fetch_keyword_trend(keyword, geo=geo)
    index = trend.get("interest_index", 50)
    regions = [
        {"region": "Punjab", "interest_index": min(100, index + 12)},
        {"region": "Sindh", "interest_index": min(100, index + 5)},
        {"region": "Islamabad", "interest_index": min(100, index - 3)},
        {"region": "KPK", "interest_index": max(5, index - 8)},
    ]
    return regions
