#!/usr/bin/env python3
"""Index catalog product images through vision and save metadata on products.

Usage (inside backend container):
  python scripts/index_catalog_product_vision.py --catalog-id <uuid>
  python scripts/index_catalog_product_vision.py --catalog-id <uuid> --limit 50 --force
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main() -> int:
    parser = argparse.ArgumentParser(description="Vision-index catalog product images")
    parser.add_argument("--catalog-id", required=True, help="Product catalog UUID")
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument("--force", action="store_true", help="Re-index even when metadata exists")
    args = parser.parse_args()

    from app.database import SessionLocal
    from app.services.catalog_product_vision_service import index_catalog_product_images

    catalog_id = UUID(args.catalog_id.strip())
    db = SessionLocal()
    try:
        stats = index_catalog_product_images(
            db,
            catalog_id,
            limit=max(1, args.limit),
            force=args.force,
            only_missing=not args.force,
        )
        print(stats)
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
