"""Tenant catalog sync status + config for Live Catalog UI."""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.product import Product
from app.models.product_project import ProductProject
from app.services.catalog_cache_service import load_catalog_cache
from app.services.catalog_price_service import DEFAULT_PRICE_API_CONFIG, price_api_config
from app.services.catalog_sync_log_service import list_catalog_sync_logs


def _fmt_dt(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt else None


def get_catalog_live_status(db: Session, project: ProductProject) -> dict[str, Any]:
    cache = load_catalog_cache(project.id)
    db_count = (
        db.query(Product)
        .filter(Product.product_project_id == project.id, Product.is_active == True)
        .count()
    )
    product_count = len(cache.items) if cache and cache.items else db_count

    last_sync = None
    if project.catalog_sync_meta:
        try:
            last_sync = json.loads(project.catalog_sync_meta)
        except json.JSONDecodeError:
            last_sync = None

    cache_built_at = project.catalog_cache_built_at or project.catalog_last_sync_at

    return {
        "catalog_id": str(project.id),
        "sync_configured": bool(project.catalog_sync_api_key),
        "price_api_configured": bool((project.catalog_price_api_url or "").strip()),
        "integration_status": _compute_status(project, product_count),
        "last_sync_at": _fmt_dt(project.catalog_last_sync_at),
        "cache_built_at": _fmt_dt(cache_built_at),
        "rebuild_status": project.catalog_rebuild_status or "idle",
        "product_count": product_count,
        "db_product_count": db_count,
        "last_sync": last_sync or {},
        "config": {
            "catalog_price_api_url": project.catalog_price_api_url,
            "has_price_api_auth": bool((project.catalog_price_api_auth or "").strip()),
            "price_api_config": price_api_config(project),
            "price_api_config_defaults": dict(DEFAULT_PRICE_API_CONFIG),
        },
        "api_docs": {
            "add_product": "POST /api/catalog/v1/products",
            "update_product": "PUT /api/catalog/v1/products/{store_product_id}",
            "delete_product": "DELETE /api/catalog/v1/products/{store_product_id}",
            "status": "GET /api/catalog/v1/sync/status",
            "required_headers": ["X-Catalog-Id", "X-Catalog-Sync-Key", "Content-Type"],
            "required_product_fields": ["store_product_id", "name"],
            "optional_product_fields": [
                "description", "price", "discount_price", "currency", "category",
                "color", "color_hex", "size", "cup_size", "meta_keywords", "audience",
                "image_url", "store_url", "is_active", "sort_order",
            ],
        },
    }


def _compute_status(project: ProductProject, product_count: int) -> str:
    if (project.catalog_rebuild_status or "").startswith("building"):
        return "syncing"
    if (project.catalog_rebuild_status or "") == "error":
        return "error"
    if product_count == 0:
        return "never_synced"
    if not project.catalog_sync_api_key:
        return "not_configured"
    if not project.catalog_last_sync_at and product_count > 0:
        return "active"
    if project.catalog_last_sync_at:
        age_h = (datetime.utcnow() - project.catalog_last_sync_at).total_seconds() / 3600
        if age_h > 48:
            return "stale"
    return "active"


def update_catalog_live_config(
    db: Session,
    project: ProductProject,
    *,
    catalog_price_api_url: str | None = None,
    catalog_price_api_auth: str | None = None,
    clear_price_api_auth: bool = False,
    price_api_config_update: dict[str, Any] | None = None,
) -> ProductProject:
    if catalog_price_api_url is not None:
        project.catalog_price_api_url = catalog_price_api_url.strip() or None
    if catalog_price_api_auth is not None:
        project.catalog_price_api_auth = catalog_price_api_auth.strip() or None
    if clear_price_api_auth:
        project.catalog_price_api_auth = None
    if price_api_config_update is not None:
        # Store only what differs from the defaults, so a store that later
        # changes the shared defaults picks them up.
        overrides = {
            key: value
            for key, value in price_api_config_update.items()
            if key in DEFAULT_PRICE_API_CONFIG
            and value not in (None, "", [])
            and value != DEFAULT_PRICE_API_CONFIG[key]
        }
        project.catalog_price_api_config = overrides or None
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


def test_catalog_price_api(db: Session, project: ProductProject) -> dict[str, Any]:
    if not (project.catalog_price_api_url or "").strip():
        return {"ok": False, "message": "Client price server URL is not configured"}
    sample = (
        db.query(Product.store_product_id)
        .filter(
            Product.product_project_id == project.id,
            Product.is_active == True,
            Product.store_product_id.isnot(None),
        )
        .limit(1)
        .first()
    )
    if not sample or not sample[0]:
        return {
            "ok": False,
            "message": "No products with store_product_id — bulk upload CSV with product IDs first",
        }
    from app.services.catalog_price_service import fetch_live_prices

    result = fetch_live_prices(db, project.id, [sample[0]])
    if result:
        return {"ok": True, "message": f"Price API responded for {sample[0]}", "sample": result}
    return {"ok": False, "message": "Price API did not return prices (check URL, auth, or response format)"}


def test_catalog_live_setup(db: Session, catalog_id: UUID) -> dict[str, Any]:
    project = db.query(ProductProject).filter(ProductProject.id == catalog_id).first()
    if not project:
        return {"ok": False, "message": "Catalog not found"}
    if not project.catalog_sync_api_key:
        return {"ok": False, "message": "Generate a sync key first"}
    price_test = test_catalog_price_api(db, project)
    status = get_catalog_live_status(db, project)
    return {
        "ok": price_test.get("ok", False) or status.get("product_count", 0) > 0,
        "message": price_test.get("message"),
        "price_api": price_test,
        "integration_status": status.get("integration_status"),
        "product_count": status.get("product_count"),
        "cache_built_at": status.get("cache_built_at"),
    }


def get_catalog_live_history(db: Session, catalog_id: UUID, limit: int = 20) -> dict[str, Any]:
    return {"catalog_id": str(catalog_id), "logs": list_catalog_sync_logs(db, catalog_id, limit=limit)}
