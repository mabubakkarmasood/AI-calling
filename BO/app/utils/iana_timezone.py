"""IANA timezone helpers for appointment booking."""
from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def normalize_iana_timezone(tz: str | None, *, default: str = "UTC") -> str:
    raw = (tz or default).strip() or default
    try:
        ZoneInfo(raw)
    except ZoneInfoNotFoundError as e:
        raise ValueError(f"Unknown timezone: {raw}") from e
    return raw


def business_now(tz_name: str) -> datetime:
    tz = ZoneInfo(normalize_iana_timezone(tz_name))
    return datetime.now(tz)


def business_today_iso(tz_name: str) -> str:
    return business_now(tz_name).date().isoformat()


def localize_naive_wall_time(dt: datetime, tz_name: str) -> datetime:
    """Treat naive datetime as wall time in the project timezone."""
    tz = ZoneInfo(normalize_iana_timezone(tz_name))
    if dt.tzinfo is None:
        return dt.replace(tzinfo=tz)
    return dt.astimezone(tz)


def is_past_in_business_tz(start: datetime, tz_name: str) -> bool:
    start_local = localize_naive_wall_time(start, tz_name)
    now_local = business_now(tz_name)
    return start_local <= now_local


def rfc3339_in_timezone(dt: datetime, tz_name: str) -> str:
    """RFC3339 for Google Calendar API queries."""
    return localize_naive_wall_time(dt, tz_name).isoformat()
