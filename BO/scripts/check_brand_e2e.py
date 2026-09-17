"""End-to-end brand field check: DB, API serialize, catalog cache."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import func, text

from app.database import SessionLocal
from app.models.product import Product
from app.models.product_project import ProductProject
from app.api.products import _serialize_product
from app.services.catalog_cache_service import (
    build_catalog_cache,
    cache_row_dict_from_product,
    load_catalog_cache,
)


def main() -> None:
    db = SessionLocal()
    try:
        col = db.execute(
            text(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name='products' AND column_name='brand'"
            )
        ).fetchall()
        print("DB column 'brand' exists:", bool(col))

        total = db.query(func.count(Product.id)).scalar() or 0
        with_brand = (
            db.query(func.count(Product.id))
            .filter(Product.brand.isnot(None), Product.brand != "")
            .scalar()
            or 0
        )
        print(f"DB products: total={total}, with_brand={with_brand}")

        if with_brand:
            for name, brand in (
                db.query(Product.name, Product.brand)
                .filter(Product.brand.isnot(None), Product.brand != "")
                .limit(3)
                .all()
            ):
                print(f"  sample: brand={brand!r} name={name[:50]!r}")

        catalog = db.query(ProductProject).first()
        if not catalog:
            print("No catalog found")
            return

        cid = catalog.id
        cat_total = (
            db.query(func.count(Product.id))
            .filter(Product.product_project_id == cid)
            .scalar()
            or 0
        )
        cat_brand = (
            db.query(func.count(Product.id))
            .filter(
                Product.product_project_id == cid,
                Product.brand.isnot(None),
                Product.brand != "",
            )
            .scalar()
            or 0
        )
        print(f"Catalog {cid}: products={cat_total}, with_brand={cat_brand}")

        p = (
            db.query(Product)
            .filter(Product.product_project_id == cid, Product.brand.isnot(None), Product.brand != "")
            .first()
        )
        if p:
            ser = _serialize_product(p)
            print("API serialize brand:", ser.get("brand"))
            embed_row = cache_row_dict_from_product(p)
            print("Embed/cache_row_dict brand:", embed_row.get("brand"))

        cache = load_catalog_cache(cid)
        if not cache:
            cache = build_catalog_cache(db, cid)
            print("Built fresh cache (was missing)")
        else:
            print(f"Cache version={cache.version}, items={len(cache.items)}")

        brand_rows = [r for r in cache.items if (r.brand or "").strip()]
        print(f"Cache rows with brand: {len(brand_rows)}/{len(cache.items)}")
        if brand_rows:
            row = brand_rows[0]
            d = cache.row_dict(0 if cache.items[0] is row else cache.items.index(row))
            # safer: first brand row index
            idx = next(i for i, r in enumerate(cache.items) if (r.brand or "").strip())
            d = cache.row_dict(idx)
            print(f"Cache row_dict brand: {d.get('brand')!r}")
            print(f"Cache profile brand_hints: {(cache.profile or {}).get('brand_hints', [])[:5]}")

        missing = (
            db.query(Product.name)
            .filter(
                Product.product_project_id == cid,
                (Product.brand.is_(None)) | (Product.brand == ""),
            )
            .limit(3)
            .all()
        )
        if missing:
            print("Products missing brand (first 3):", [n for (n,) in missing])
    finally:
        db.close()


if __name__ == "__main__":
    main()
