"""Live price lookup from client server before product cards are sent."""
from __future__ import annotations

import logging
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy.orm import Session

from app.models.product import Product
from app.models.product_project import ProductProject

logger = logging.getLogger(__name__)

_PRICE_TIMEOUT = 1.5


def _price_sync_tz(tenant: Any = None) -> ZoneInfo:
    """Store timezone for daily price freshness."""
    from app.services.store_locale import store_timezone

    return store_timezone(tenant)


def _price_sync_calendar_date(dt: datetime | None = None, tenant: Any = None) -> date:
    """Calendar date in the store timezone used for daily price freshness."""
    ref = dt or datetime.utcnow()
    if ref.tzinfo is None:
        ref = ref.replace(tzinfo=ZoneInfo("UTC"))
    return ref.astimezone(_price_sync_tz(tenant)).date()


def is_price_synced_today(
    price_synced_at: datetime | None, tenant: Any = None
) -> bool:
    """Whether a price was refreshed today in the store's own timezone.

    A store in Karachi rolls over to a new day well before a UTC deployment does,
    so the tenant's timezone decides when yesterday's price goes stale.
    """
    if price_synced_at is None:
        return False
    return _price_sync_calendar_date(price_synced_at, tenant) == _price_sync_calendar_date(
        None, tenant
    )


def mark_product_price_synced(product: Product) -> None:
    product.price_synced_at = datetime.utcnow()


def touch_price_synced_if_payload(payload: dict[str, Any], product: Product) -> None:
    if "price" in payload or "discount_price" in payload:
        mark_product_price_synced(product)


def _auth_headers(project: ProductProject) -> dict[str, str]:
    headers: dict[str, str] = {"Content-Type": "application/json"}
    auth = (project.catalog_price_api_auth or "").strip()
    if not auth:
        return headers
    token = auth[7:].strip() if auth.lower().startswith("bearer ") else auth
    headers["token"] = token
    headers["Authorization"] = f"Bearer {token}"
    return headers


# Defaults keep existing integrations working; each catalog can override them
# through ProductProject.catalog_price_api_config.
DEFAULT_PRICE_API_CONFIG: dict[str, Any] = {
    "request_id_field": "product_id",
    "numeric_ids": True,
    "response_rows_fields": ["data", "prices", "products", "items"],
    "id_fields": ["product_id", "store_product_id", "id", "sku"],
    "price_field": "price",
    "discount_price_field": "discount_price",
    "currency_field": "currency",
}


def price_api_config(project: ProductProject) -> dict[str, Any]:
    """Per-store price API contract, merged over the shared defaults."""
    config = dict(DEFAULT_PRICE_API_CONFIG)
    raw = getattr(project, "catalog_price_api_config", None)
    if isinstance(raw, dict):
        config.update({k: v for k, v in raw.items() if v not in (None, "")})
    return config


def _request_id_values(product_ids: list[str], *, numeric: bool) -> list[int | str]:
    """Unique store ids for the request body, numeric when the store expects it."""
    out: list[int | str] = []
    seen: set[str] = set()
    for raw in product_ids:
        pid = str(raw or "").strip()
        if not pid or pid in seen:
            continue
        seen.add(pid)
        if not numeric:
            out.append(pid)
            continue
        try:
            out.append(int(pid))
        except ValueError:
            out.append(pid)
    return out


def _parse_price_value(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _parse_price_response(data: Any, config: dict[str, Any]) -> list[dict[str, Any]]:
    """Pull the row list out of whatever envelope the store API returns."""
    if isinstance(data, list):
        return [row for row in data if isinstance(row, dict)]
    if not isinstance(data, dict):
        return []
    if data.get("success") is False:
        return []
    for field in config.get("response_rows_fields") or []:
        rows = data.get(field)
        if isinstance(rows, list):
            return [row for row in rows if isinstance(row, dict)]
    return []


def fetch_live_prices(
    db: Session,
    catalog_id,
    product_ids: list[str],
) -> dict[str, dict[str, Any]]:
    """Return map store_product_id -> {price, discount_price, currency}."""
    if not product_ids:
        return {}
    project = db.query(ProductProject).filter(ProductProject.id == catalog_id).first()
    if not project or not (project.catalog_price_api_url or "").strip():
        return {}

    config = price_api_config(project)
    request_ids = _request_id_values(product_ids, numeric=bool(config.get("numeric_ids", True)))
    if not request_ids:
        return {}

    url = project.catalog_price_api_url.strip()
    body = {str(config.get("request_id_field") or "product_id"): request_ids}
    try:
        with httpx.Client(timeout=_PRICE_TIMEOUT) as client:
            resp = client.post(url, json=body, headers=_auth_headers(project))
            resp.raise_for_status()
            data = resp.json()
    except Exception as exc:
        logger.warning("Live price fetch failed for catalog %s: %s", catalog_id, exc)
        return {}

    out: dict[str, dict[str, Any]] = {}
    id_fields = config.get("id_fields") or ["product_id", "id"]
    currency_field = str(config.get("currency_field") or "currency")
    for entry in _parse_price_response(data, config):
        pid = ""
        for field in id_fields:
            value = entry.get(field)
            if value not in (None, ""):
                pid = str(value).strip()
                break
        if not pid:
            continue
        item: dict[str, Any] = {"price_updated_at": datetime.utcnow().isoformat()}
        price = _parse_price_value(entry.get(str(config.get("price_field") or "price")))
        discount_price = _parse_price_value(
            entry.get(str(config.get("discount_price_field") or "discount_price"))
        )
        if price is not None:
            item["price"] = price
        if discount_price is not None:
            item["discount_price"] = discount_price
        if entry.get(currency_field):
            item["currency"] = str(entry[currency_field]).upper()
        out[pid] = item
    return out


def _normalize_live_price_map(
    live: dict[str, dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    normalized: dict[str, dict[str, Any]] = {}
    for key, value in live.items():
        sku = str(key).strip()
        if not sku:
            continue
        normalized[sku] = value
        try:
            normalized[str(int(sku))] = value
        except ValueError:
            pass
    return normalized


def _lookup_row_by_sku(rows_by_sku: dict[str, Product], sku: str) -> Product | None:
    row = rows_by_sku.get(sku)
    if row is not None:
        return row
    try:
        return rows_by_sku.get(str(int(sku)))
    except ValueError:
        return None


def _build_rows_by_sku(rows: list[Product]) -> dict[str, Product]:
    out: dict[str, Product] = {}
    for row in rows:
        sku = (row.store_product_id or "").strip()
        if not sku:
            continue
        out[sku] = row
        try:
            out[str(int(sku))] = row
        except ValueError:
            pass
    return out


def _apply_live_price_patch(product: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    copy = dict(product)
    price = patch.get("price")
    discount_price = patch.get("discount_price")
    if price is not None:
        copy["price"] = price
    if discount_price is not None:
        copy["discount_price"] = discount_price
    if (
        copy.get("price") is not None
        and copy.get("discount_price") is not None
        and float(copy["discount_price"]) >= float(copy["price"])
    ):
        copy["price"] = copy["discount_price"]
        copy["discount_price"] = None
    if patch.get("currency"):
        copy["currency"] = patch["currency"]
    copy["price_updated_at"] = patch.get("price_updated_at")
    copy["price_source"] = "live"
    return copy


def _apply_db_price_patch(product: dict[str, Any], row: Product) -> dict[str, Any]:
    copy = dict(product)
    if row.price is not None:
        copy["price"] = float(row.price)
    else:
        copy["price"] = None
    if row.discount_price is not None:
        copy["discount_price"] = float(row.discount_price)
    else:
        copy["discount_price"] = None
    if row.currency:
        copy["currency"] = row.currency
    if row.price_synced_at:
        copy["price_updated_at"] = row.price_synced_at.isoformat()
    copy["price_source"] = "db"
    return copy


def _lookup_live_patch(
    live: dict[str, dict[str, Any]],
    sku: str,
) -> dict[str, Any] | None:
    patch = live.get(sku)
    if patch is not None:
        return patch
    try:
        return live.get(str(int(sku)))
    except ValueError:
        return None


def apply_live_prices_to_products(
    db: Session,
    catalog_id,
    products: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    ids = [str(p.get("store_product_id") or "").strip() for p in products]
    ids = [i for i in ids if i]
    if not ids:
        return products

    rows = (
        db.query(Product)
        .filter(
            Product.product_project_id == catalog_id,
            Product.store_product_id.in_(ids),
        )
        .all()
    )
    rows_by_sku = _build_rows_by_sku(rows)

    from app.services.store_locale import tenant_for_catalog

    tenant = tenant_for_catalog(db, catalog_id)

    stale_ids: list[str] = []
    seen_stale: set[str] = set()
    for pid in ids:
        row = _lookup_row_by_sku(rows_by_sku, pid)
        if row and is_price_synced_today(row.price_synced_at, tenant):
            continue
        if pid not in seen_stale:
            stale_ids.append(pid)
            seen_stale.add(pid)

    live: dict[str, dict[str, Any]] = {}
    if stale_ids:
        live = _normalize_live_price_map(fetch_live_prices(db, catalog_id, stale_ids))
        if live:
            _persist_live_prices_to_db(db, catalog_id, live)

    updated: list[dict[str, Any]] = []
    for p in products:
        sku = str(p.get("store_product_id") or "").strip()
        if not sku:
            updated.append(dict(p))
            continue

        row = _lookup_row_by_sku(rows_by_sku, sku)
        patch = _lookup_live_patch(live, sku)
        if patch is not None:
            updated.append(_apply_live_price_patch(dict(p), patch))
        elif row and is_price_synced_today(row.price_synced_at, tenant):
            updated.append(_apply_db_price_patch(dict(p), row))
        else:
            updated.append(dict(p))
    return updated


def _persist_live_prices_to_db(
    db: Session,
    catalog_id,
    live: dict[str, dict[str, Any]],
) -> None:
    """Write live store prices to the products table and patch the catalog cache."""
    if not live:
        return
    from app.services.catalog_cache_service import patch_cache_product_prices

    skus = {str(k).strip() for k in live.keys() if str(k).strip()}
    if not skus:
        return

    rows = (
        db.query(Product)
        .filter(
            Product.product_project_id == catalog_id,
            Product.store_product_id.in_(list(skus)),
        )
        .all()
    )
    cache_updates: dict[str, dict[str, Any]] = {}
    synced_at = datetime.utcnow()
    for product in rows:
        sku = (product.store_product_id or "").strip()
        patch = live.get(sku)
        if patch is None:
            try:
                patch = live.get(str(int(sku)))
            except ValueError:
                patch = None
        if not patch:
            continue
        price = patch.get("price")
        discount_price = patch.get("discount_price")
        if price is not None:
            product.price = price
        if discount_price is not None:
            if product.price is not None and float(discount_price) >= float(product.price):
                product.price = discount_price
                product.discount_price = None
            else:
                product.discount_price = discount_price
        if patch.get("currency"):
            product.currency = str(patch["currency"]).upper()
        product.price_synced_at = synced_at
        db.add(product)
        cache_updates[sku] = {
            "price": float(product.price) if product.price is not None else None,
            "discount_price": float(product.discount_price) if product.discount_price is not None else None,
            "currency": product.currency,
        }
    if cache_updates:
        db.commit()
        patch_cache_product_prices(catalog_id, cache_updates)
    elif rows:
        db.commit()
