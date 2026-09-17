"""Backfill product.brand from shared title prefixes, then rebuild catalog cache."""
from __future__ import annotations

import argparse
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database import SessionLocal
from app.services.catalog_brand_service import backfill_brands_from_titles
from app.services.catalog_cache_service import rebuild_catalog_cache


def main() -> None:
    parser = argparse.ArgumentParser(description="Backfill product brands and rebuild catalog cache")
    parser.add_argument("--catalog-id", help="Limit to one product catalog UUID")
    parser.add_argument("--dry-run", action="store_true", help="Count updates without writing")
    args = parser.parse_args()

    catalog_id = uuid.UUID(args.catalog_id) if args.catalog_id else None
    db = SessionLocal()
    try:
        result = backfill_brands_from_titles(db, catalog_id, dry_run=args.dry_run)
        print(result)
        if args.dry_run:
            return
        if catalog_id:
            rebuild_catalog_cache(db, catalog_id, embeddings_async=True)
            print(f"Rebuilt catalog cache for {catalog_id}")
        else:
            from app.models.product import Product

            catalog_ids = {
                row[0]
                for row in db.query(Product.product_project_id)
                .filter(Product.product_project_id.isnot(None))
                .distinct()
                .all()
            }
            for cid in catalog_ids:
                rebuild_catalog_cache(db, cid, embeddings_async=True)
                print(f"Rebuilt catalog cache for {cid}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
