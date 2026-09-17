"""Public catalog product API - auth, CRUD, DB to single cache rebuild."""
from __future__ import annotations

import logging
import secrets
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.product import Product
from app.models.product_project import ProductProject
from app.services.catalog_sync_log_service import record_catalog_sync_log
from app.services.product_audience import resolve_product_audience
from app.services.product_import import normalize_color_hex, normalize_meta_keywords, strip_html_text
from app.services.catalog_price_service import mark_product_price_synced, touch_price_synced_if_payload

logger = logging.getLogger(__name__)

_SEARCH_PAYLOAD_FIELDS = frozenset({
    "name", "brand", "description", "category", "audience", "color", "size", "cup_size",
    "meta_keywords",
})


class CatalogApiError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def generate_catalog_sync_key() -> str:
    return secrets.token_urlsafe(32)


def verify_catalog_sync_auth(db: Session, catalog_id: UUID, sync_key: str) -> ProductProject:
    project = db.query(ProductProject).filter(ProductProject.id == catalog_id).first()
    if not project:
        raise CatalogApiError("Catalog not found", 404)
    stored = (project.catalog_sync_api_key or "").strip()
    provided = (sync_key or "").strip()
    if not stored or not provided or not secrets.compare_digest(stored, provided):
        raise CatalogApiError("Invalid catalog sync credentials", 401)
    return project


def _find_product_by_sku(
    db: Session,
    project: ProductProject,
    store_product_id: str,
) -> Product | None:
    sku = (store_product_id or "").strip()
    if not sku:
        return None
    return (
        db.query(Product)
        .filter(
            Product.product_project_id == project.id,
            Product.tenant_id == project.tenant_id,
            Product.store_product_id == sku,
        )
        .first()
    )


def _resolve_product_url(payload: dict[str, Any]) -> str | None:
    for key in ("product_url", "store_url"):
        if key in payload and payload[key] is not None:
            return (str(payload[key])).strip() or None
    return None


def _serialize_product(p: Product) -> dict[str, Any]:
    return {
        "id": str(p.id),
        "store_product_id": p.store_product_id,
        "name": p.name,
        "brand": (p.brand or "").strip() or None,
        "description": strip_html_text(p.description) if p.description else None,
        "image_url": p.image_url,
        "price": float(p.price) if p.price is not None else None,
        "discount_price": float(p.discount_price) if p.discount_price is not None else None,
        "currency": (p.currency or "USD").upper(),
        "category": p.category,
        "color": p.color,
        "color_hex": p.color_hex,
        "size": p.size,
        "cup_size": p.cup_size,
        "meta_keywords": p.meta_keywords,
        "audience": p.audience,
        "product_url": p.store_url,
        "is_active": bool(p.is_active),
        "sort_order": p.sort_order or 0,
    }


def rebuild_catalog_cache_from_db(
    db: Session,
    catalog_id: UUID,
    *,
    embeddings_async: bool = True,
) -> dict[str, Any]:
    from app.services.catalog_cache_service import rebuild_catalog_cache_from_db as _rebuild

    return _rebuild(db, catalog_id, embeddings_async=embeddings_async)


def schedule_catalog_cache_rebuild(catalog_id: UUID, *, debounce_seconds: float = 2.0) -> None:
    from app.services.catalog_cache_service import schedule_catalog_cache_rebuild as _schedule

    _schedule(catalog_id, debounce_seconds=debounce_seconds)


# Backward-compatible aliases
schedule_dual_cache_rebuild = schedule_catalog_cache_rebuild
rebuild_dual_cache_from_db = rebuild_catalog_cache_from_db


def _payload_affects_search(payload: dict[str, Any]) -> bool:
    return bool(_SEARCH_PAYLOAD_FIELDS.intersection(payload.keys()))


def sync_catalog_product_to_cache(
    db: Session,
    project: ProductProject,
    product: Product,
    *,
    removed: bool = False,
    action: str | None = None,
    search_fields_changed: bool | None = None,
) -> None:
    """Apply a single-product change to cache + embeddings; fall back to full rebuild if needed."""
    from app.services.catalog_cache_service import (
        cache_row_dict_from_product,
        load_catalog_cache,
        patch_catalog_cache_from_product,
    )
    from app.services.catalog_embedding_service import schedule_catalog_product_embedding_update

    catalog_id = project.id
    pid = str(product.id)

    if removed or not product.is_active:
        patched = patch_catalog_cache_from_product(db, catalog_id, product, action="remove")
        if patched:
            schedule_catalog_product_embedding_update(catalog_id, pid, remove=True)
        else:
            schedule_catalog_cache_rebuild(catalog_id)
        return

    cached = load_catalog_cache(catalog_id)
    if not cached or not cached.items:
        schedule_catalog_cache_rebuild(catalog_id)
        return

    if action is None:
        action = "update" if any(row.id == pid for row in cached.items) else "add"

    patched = patch_catalog_cache_from_product(db, catalog_id, product, action=action)
    if not patched:
        schedule_catalog_cache_rebuild(catalog_id)
        return

    reembed = search_fields_changed if search_fields_changed is not None else action == "add"
    if reembed:
        schedule_catalog_product_embedding_update(
            catalog_id,
            pid,
            row=cache_row_dict_from_product(product),
            reembed=True,
        )


def _log_api_change(
    db: Session,
    project: ProductProject,
    *,
    mode: str,
    client_ip: str | None,
    user_agent: str | None,
    ok: bool = True,
    errors: list[str] | None = None,
) -> None:
    from app.services.catalog_cache_service import load_catalog_cache

    cache = load_catalog_cache(project.id)
    count = len(cache.items) if cache else (
        db.query(Product)
        .filter(Product.product_project_id == project.id, Product.is_active == True)
        .count()
    )
    record_catalog_sync_log(
        db,
        project,
        {
            "mode": mode,
            "created": 1 if mode == "add" else 0,
            "updated": 1 if mode == "update" else 0,
            "deactivated": 1 if mode == "delete" else 0,
            "failed": 0 if ok else 1,
            "active_products": count,
            "errors": errors or [],
        },
        client_ip=client_ip,
        user_agent=user_agent,
    )
    db.commit()


def add_catalog_product(
    db: Session,
    project: ProductProject,
    payload: dict[str, Any],
    *,
    client_ip: str | None = None,
    user_agent: str | None = None,
) -> dict[str, Any]:
    sku = (payload.get("store_product_id") or "").strip()
    name = (payload.get("name") or "").strip()
    if not sku:
        raise CatalogApiError("store_product_id is required", 400)
    if not name:
        raise CatalogApiError("name is required", 400)
    if _find_product_by_sku(db, project, sku):
        raise CatalogApiError(f"Product with store_product_id '{sku}' already exists", 409)

    desc = strip_html_text(payload.get("description")) if payload.get("description") else None
    product = Product(
        tenant_id=project.tenant_id,
        product_project_id=project.id,
        name=name[:255],
        brand=(payload.get("brand") or "").strip()[:120] or None,
        description=desc,
        image_url=(payload.get("image_url") or "").strip() or None,
        price=payload.get("price"),
        discount_price=payload.get("discount_price"),
        currency=(payload.get("currency") or "USD").upper()[:10],
        category=(payload.get("category") or "").strip()[:100] or None,
        color=(payload.get("color") or "").strip()[:100] or None,
        color_hex=normalize_color_hex(payload.get("color_hex")),
        size=(payload.get("size") or "").strip()[:100] or None,
        cup_size=(payload.get("cup_size") or "").strip()[:20] or None,
        meta_keywords=normalize_meta_keywords(payload.get("meta_keywords")),
        audience=resolve_product_audience(payload.get("audience"), name, desc),
        store_url=_resolve_product_url(payload),
        store_product_id=sku[:64],
        is_active=payload.get("is_active") if payload.get("is_active") is not None else True,
        sort_order=int(payload.get("sort_order") or 0),
    )
    if payload.get("price") is not None or payload.get("discount_price") is not None:
        mark_product_price_synced(product)
    db.add(product)
    db.commit()
    db.refresh(product)

    sync_catalog_product_to_cache(db, project, product, action="add")
    _log_api_change(db, project, mode="add", client_ip=client_ip, user_agent=user_agent)
    return _serialize_product(product)


def update_catalog_product(
    db: Session,
    project: ProductProject,
    store_product_id: str,
    payload: dict[str, Any],
    *,
    client_ip: str | None = None,
    user_agent: str | None = None,
) -> dict[str, Any]:
    product = _find_product_by_sku(db, project, store_product_id)
    if not product:
        raise CatalogApiError(f"Product '{store_product_id}' not found", 404)

    search_changed = _payload_affects_search(payload)
    if "is_active" in payload and payload["is_active"] is False:
        search_changed = True

    if "name" in payload and payload["name"] is not None:
        product.name = str(payload["name"]).strip()[:255]
    if "brand" in payload:
        product.brand = (payload.get("brand") or "").strip()[:120] or None
    if "description" in payload:
        product.description = strip_html_text(payload["description"]) if payload["description"] else None
    if "image_url" in payload:
        product.image_url = (payload.get("image_url") or "").strip() or None
    if "price" in payload:
        product.price = payload["price"]
    if "discount_price" in payload:
        product.discount_price = payload["discount_price"]
    if "currency" in payload and payload["currency"]:
        product.currency = str(payload["currency"]).upper()[:10]
    if "category" in payload:
        product.category = (payload.get("category") or "").strip()[:100] or None
    if "color" in payload:
        product.color = (payload.get("color") or "").strip()[:100] or None
    if "color_hex" in payload:
        product.color_hex = normalize_color_hex(payload.get("color_hex"))
    if "size" in payload:
        product.size = (payload.get("size") or "").strip()[:100] or None
    if "cup_size" in payload:
        product.cup_size = (payload.get("cup_size") or "").strip()[:20] or None
    if "meta_keywords" in payload:
        product.meta_keywords = normalize_meta_keywords(payload.get("meta_keywords"))
    if "audience" in payload:
        product.audience = resolve_product_audience(
            payload.get("audience"), product.name, product.description
        )
    if "product_url" in payload or "store_url" in payload:
        product.store_url = _resolve_product_url(payload)
    if "is_active" in payload and payload["is_active"] is not None:
        product.is_active = bool(payload["is_active"])
    if "sort_order" in payload and payload["sort_order"] is not None:
        product.sort_order = int(payload["sort_order"])

    touch_price_synced_if_payload(payload, product)

    db.add(product)
    db.commit()
    db.refresh(product)

    sync_catalog_product_to_cache(
        db,
        project,
        product,
        action="update",
        search_fields_changed=search_changed,
    )
    _log_api_change(db, project, mode="update", client_ip=client_ip, user_agent=user_agent)
    return _serialize_product(product)


def delete_catalog_product(
    db: Session,
    project: ProductProject,
    store_product_id: str,
    *,
    soft: bool = True,
    client_ip: str | None = None,
    user_agent: str | None = None,
) -> dict[str, Any]:
    product = _find_product_by_sku(db, project, store_product_id)
    if not product:
        raise CatalogApiError(f"Product '{store_product_id}' not found", 404)

    if soft:
        product.is_active = False
        db.add(product)
        db.commit()
        db.refresh(product)
        sync_catalog_product_to_cache(db, project, product, removed=True)
    else:
        pid = str(product.id)
        db.delete(product)
        db.commit()
        from app.services.catalog_cache_service import load_catalog_cache, remove_product_from_catalog_cache
        from app.services.catalog_embedding_service import schedule_catalog_product_embedding_update

        if load_catalog_cache(project.id):
            remove_product_from_catalog_cache(project.id, pid)
            schedule_catalog_product_embedding_update(project.id, pid, remove=True)
        else:
            schedule_catalog_cache_rebuild(project.id)

    _log_api_change(db, project, mode="delete", client_ip=client_ip, user_agent=user_agent)
    return {"ok": True, "store_product_id": store_product_id, "deleted": not soft, "deactivated": soft}
