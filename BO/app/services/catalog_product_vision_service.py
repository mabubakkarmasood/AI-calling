"""Batch vision indexing for catalog product images."""
from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

import httpx
from sqlalchemy.orm import Session

from app.models.product import Product

logger = logging.getLogger(__name__)

_MAX_PRODUCT_IMAGE_BYTES = 5 * 1024 * 1024


def _download_product_image(url: str) -> tuple[bytes, str]:
    target = (url or "").strip()
    if not target.lower().startswith("https://"):
        raise ValueError("Product image URL must be HTTPS")
    with httpx.Client(timeout=45.0, follow_redirects=True) as client:
        resp = client.get(target)
        resp.raise_for_status()
        content = resp.content
        if len(content) > _MAX_PRODUCT_IMAGE_BYTES:
            raise ValueError("Product image too large")
        mime = (resp.headers.get("content-type") or "image/jpeg").split(";")[0].strip()
        if not mime.startswith("image/"):
            mime = "image/jpeg"
        return content, mime


def analyze_catalog_product_image(
    image_bytes: bytes,
    *,
    mime_type: str = "image/jpeg",
    product_name: str = "",
) -> dict[str, Any]:
    """Vision pass for a catalog SKU image (product type + short description)."""
    from app.services.whatsapp_media_service import analyze_whatsapp_image

    caption = (product_name or "").strip() or "Catalog product image."
    result = analyze_whatsapp_image(image_bytes, mime_type=mime_type, caption=caption)
    terms: list[str] = []
    if result.query:
        terms.extend(re.findall(r"[a-zA-Z0-9']+", result.query.lower()))
    return {
        "description": result.description,
        "product_type": (result.query or "").strip(),
        "vision_kind": result.kind or "product",
        "search_terms": terms[:6],
        "indexed_at": datetime.now(timezone.utc).isoformat(),
    }


def index_product_image_vision(
    db: Session,
    product: Product,
    *,
    force: bool = False,
) -> dict[str, Any] | None:
    """Download product.image_url, run vision, persist on product row."""
    if product.image_vision_metadata and not force:
        return product.image_vision_metadata
    url = (product.image_url or "").strip()
    if not url:
        return None
    try:
        image_bytes, mime = _download_product_image(url)
        metadata = analyze_catalog_product_image(
            image_bytes,
            mime_type=mime,
            product_name=product.name or "",
        )
    except Exception as exc:
        logger.warning(
            "catalog product vision failed product=%s: %s",
            product.id,
            exc,
        )
        return None
    product.image_vision_metadata = metadata
    db.add(product)
    db.commit()
    db.refresh(product)
    return metadata


def index_catalog_product_images(
    db: Session,
    catalog_id: UUID,
    *,
    limit: int = 100,
    force: bool = False,
    only_missing: bool = True,
) -> dict[str, int]:
    """Batch-index product images for one catalog."""
    q = db.query(Product).filter(
        Product.product_project_id == catalog_id,
        Product.is_active == True,
        Product.image_url.isnot(None),
    )
    if only_missing and not force:
        q = q.filter(Product.image_vision_metadata.is_(None))
    rows = q.order_by(Product.sort_order, Product.created_at.desc()).limit(max(1, limit)).all()
    indexed = skipped = failed = 0
    for product in rows:
        if not (product.image_url or "").strip():
            skipped += 1
            continue
        meta = index_product_image_vision(db, product, force=force)
        if meta:
            indexed += 1
        else:
            failed += 1
    return {
        "indexed": indexed,
        "skipped": skipped,
        "failed": failed,
        "attempted": len(rows),
    }


def vision_vocabulary_for_catalog(db: Session, catalog_id: UUID) -> set[str]:
    """Search vocabulary tokens from indexed product image vision metadata."""
    rows = (
        db.query(Product.image_vision_metadata)
        .filter(
            Product.product_project_id == catalog_id,
            Product.is_active == True,
            Product.image_vision_metadata.isnot(None),
        )
        .all()
    )
    vocab: set[str] = set()
    for (meta,) in rows:
        if not isinstance(meta, dict):
            continue
        for key in ("product_type", "description"):
            blob = str(meta.get(key) or "")
            for token in re.findall(r"[a-z0-9]{3,}", blob.lower()):
                vocab.add(token)
        for token in meta.get("search_terms") or []:
            t = str(token).strip().lower()
            if len(t) >= 3:
                vocab.add(t)
    return vocab
