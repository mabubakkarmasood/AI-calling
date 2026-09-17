"""One place to resolve a store's currency, timezone and reply language.

Order of preference: the tenant's own setting, then the deployment default from
DEFAULT_STORE_*, then a neutral fallback. Tenants that never configure anything
behave exactly as they did when the deployment default was the only source.
"""
from __future__ import annotations

import logging
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

FALLBACK_CURRENCY = "USD"
FALLBACK_TIMEZONE = "UTC"


def _attr(tenant: Any, name: str) -> str:
    return str(getattr(tenant, name, None) or "").strip()


def _setting(name: str) -> str:
    # Imported per call so tests can patch app.config.get_settings.
    from app.config import get_settings

    return str(getattr(get_settings(), name, "") or "").strip()


def store_currency(tenant: Any = None) -> str:
    """The currency this store prices in.

    A store that set its country but not its currency still gets the right one.
    """
    from app.services.currency_service import currency_for_country

    value = (
        _attr(tenant, "store_currency")
        or currency_for_country(store_country(tenant))
        or _setting("DEFAULT_STORE_CURRENCY")
    )
    return (value or FALLBACK_CURRENCY).upper()


def store_timezone_name(tenant: Any = None) -> str:
    return (
        _attr(tenant, "store_timezone")
        or _setting("DEFAULT_STORE_TIMEZONE")
        or FALLBACK_TIMEZONE
    )


def store_timezone(tenant: Any = None) -> ZoneInfo:
    name = store_timezone_name(tenant)
    try:
        return ZoneInfo(name)
    except Exception:
        logger.warning("Unknown store timezone %r, using %s", name, FALLBACK_TIMEZONE)
        return ZoneInfo(FALLBACK_TIMEZONE)


def store_country(tenant: Any = None) -> str:
    """ISO alpha-2 the store operates in, used for prices and phone numbers."""
    return (
        _attr(tenant, "product_display_country")
        or _attr(tenant, "billing_address_country")
    ).upper()


def store_language(tenant: Any = None) -> str:
    """Reply language code, or "" meaning "mirror whatever the customer writes"."""
    return _attr(tenant, "store_language") or _setting("DEFAULT_STORE_LANGUAGE")


def tenant_for_catalog(db: Session, catalog_id: UUID | str | None) -> Any:
    """Best-effort tenant lookup from a catalog id, for call sites that lack one."""
    if not catalog_id:
        return None
    try:
        from app.models.product_project import ProductProject
        from app.models.tenant import Tenant

        return (
            db.query(Tenant)
            .join(ProductProject, ProductProject.tenant_id == Tenant.id)
            .filter(ProductProject.id == catalog_id)
            .first()
        )
    except Exception:
        logger.debug("tenant lookup for catalog %s failed", catalog_id, exc_info=True)
        return None
