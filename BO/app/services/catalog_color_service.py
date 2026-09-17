"""Catalog-grounded color tokens (per-store product color field)."""
from __future__ import annotations

import re
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.product import Product


def list_catalog_colors(db: Session, catalog_id: UUID) -> list[str]:
    """Distinct non-empty color values from active products in this catalog."""
    rows = (
        db.query(Product.color)
        .filter(
            Product.product_project_id == catalog_id,
            Product.is_active == True,
            Product.color.isnot(None),
        )
        .distinct()
        .all()
    )
    seen: set[str] = set()
    out: list[str] = []
    for (raw,) in rows:
        value = (raw or "").strip()
        if not value:
            continue
        key = value.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(value)
    return sorted(out, key=str.lower)


def catalog_color_token_parts(colors: list[str] | None) -> set[str]:
    parts: set[str] = set()
    for color in colors or []:
        for token in re.findall(r"[a-z0-9]+", (color or "").lower()):
            if len(token) >= 2:
                parts.add(token)
    return parts
