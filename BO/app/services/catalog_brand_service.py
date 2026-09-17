"""Catalog brand helpers for search and LLM analyze (per-tenant, no hardcoded lists)."""
from __future__ import annotations

import re
from uuid import UUID

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.models.product import Product


def list_catalog_brands(db: Session, catalog_id: UUID, *, limit: int = 200) -> list[str]:
    rows = (
        db.query(Product.brand)
        .filter(
            Product.product_project_id == catalog_id,
            Product.is_active == True,
            Product.brand.isnot(None),
            Product.brand != "",
        )
        .distinct()
        .order_by(Product.brand)
        .limit(limit)
        .all()
    )
    out: list[str] = []
    seen: set[str] = set()
    for (brand,) in rows:
        b = (brand or "").strip()
        if not b:
            continue
        key = b.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(b)
    return out


def brand_counts(db: Session, catalog_id: UUID, *, limit: int = 30) -> list[tuple[str, int]]:
    rows = (
        db.query(Product.brand, func.count(Product.id))
        .filter(
            Product.product_project_id == catalog_id,
            Product.is_active == True,
            Product.brand.isnot(None),
            Product.brand != "",
        )
        .group_by(Product.brand)
        .order_by(func.count(Product.id).desc(), Product.brand)
        .limit(limit)
        .all()
    )
    return [(str(b).strip(), int(c)) for b, c in rows if b and str(b).strip()]


def _title_token_ok(token: str) -> bool:
    return len(token) >= 2 and bool(token.replace("-", "").isalpha())


def _infer_brand_from_title(
    name: str,
    *,
    one_token_counts: dict[str, int],
    two_token_counts: dict[str, int],
    min_products_per_brand: int,
) -> str | None:
    parts = [p.strip() for p in (name or "").split() if p.strip()]
    if not parts:
        return None
    if len(parts) >= 2:
        two = f"{parts[0]} {parts[1]}"
        if _title_token_ok(parts[0]) and _title_token_ok(parts[1]):
            key2 = two.lower()
            if two_token_counts.get(key2, 0) >= min_products_per_brand:
                return two
    first = parts[0]
    if not _title_token_ok(first):
        return None
    key = first.lower()
    if one_token_counts.get(key, 0) >= min_products_per_brand:
        return first
    return None


def backfill_brands_from_titles(
    db: Session,
    catalog_id: UUID | None = None,
    *,
    dry_run: bool = False,
    min_products_per_brand: int = 2,
) -> dict[str, int]:
    """Infer brand from shared title prefixes when brand column is empty."""
    q = db.query(Product).filter(
        Product.is_active == True,
        or_(Product.brand.is_(None), Product.brand == ""),
    )
    if catalog_id:
        q = q.filter(Product.product_project_id == catalog_id)
    products = q.all()
    one_token_counts: dict[str, int] = {}
    two_token_counts: dict[str, int] = {}
    for product in products:
        name = (product.name or "").strip()
        if not name:
            continue
        parts = [p.strip() for p in name.split() if p.strip()]
        if not parts:
            continue
        first = parts[0]
        if _title_token_ok(first):
            one_token_counts[first.lower()] = one_token_counts.get(first.lower(), 0) + 1
        if len(parts) >= 2 and _title_token_ok(first) and _title_token_ok(parts[1]):
            two = f"{first} {parts[1]}"
            two_token_counts[two.lower()] = two_token_counts.get(two.lower(), 0) + 1

    updated = 0
    for product in products:
        brand = _infer_brand_from_title(
            product.name or "",
            one_token_counts=one_token_counts,
            two_token_counts=two_token_counts,
            min_products_per_brand=min_products_per_brand,
        )
        if not brand:
            continue
        if not dry_run:
            product.brand = brand
        updated += 1
    if not dry_run and updated:
        db.commit()
    return {"updated": updated, "scanned": len(products)}


def extract_brands_from_message(message: str, known_brands: list[str]) -> list[str]:
    """Match catalog brand names mentioned in customer text (longest names first)."""
    text = (message or "").lower()
    if not text or not known_brands:
        return []
    found: list[str] = []
    seen: set[str] = set()
    for brand in sorted(known_brands, key=lambda b: len(b), reverse=True):
        b = brand.strip()
        if not b:
            continue
        key = b.lower()
        if key in seen:
            continue
        if re.search(rf"\b{re.escape(key)}\b", text):
            found.append(b)
            seen.add(key)
    return found
