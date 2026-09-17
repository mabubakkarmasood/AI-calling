#!/usr/bin/env python3
"""Exercise WhatsApp image catalog fallback (Alpha→Beta→Gemma + word-by-word) on live DB."""
from __future__ import annotations

import argparse
import copy
import logging
import sys
from pathlib import Path
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

logging.basicConfig(level=logging.WARNING)

DEFAULT_QUERIES = [
    ("sports bra", "2-word product, no variant"),
    ("hand cream", "2-word product form"),
    ("Eveline hand cream", "brand + product (catalog-grounded)"),
    ("red lipstick", "color + product → Gemma first"),
    ("hair serum", "1-word product"),
    ("white bralette", "color + lingerie (guard should apply)"),
    ("nighty", "single catalog term"),
    ("lip balm", "2-word cosmetics"),
]

# Track every search attempt
_attempt_log: list[dict] = []


def _patch_search_for_trace():
    import app.services.support_chat_service as scs

    original = scs.search_catalog_products

    def traced(db, catalog_id, message, **kwargs):
        analysis = kwargs.get("analysis")
        mode = getattr(analysis, "search_mode", "?") if analysis else "?"
        products = original(db, catalog_id, message, **kwargs)
        _attempt_log.append(
            {
                "mode": mode,
                "query": (message or "")[:80],
                "count": len(products),
                "top": (products[0].get("name") if products else ""),
            }
        )
        return products

    scs.search_catalog_products = traced
    return original


def _restore_search(original):
    import app.services.support_chat_service as scs

    scs.search_catalog_products = original


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--company", default="Molako")
    parser.add_argument("--project-id", default="")
    parser.add_argument(
        "--queries",
        nargs="*",
        default=[],
        help="Raw query strings; if omitted uses DEFAULT_QUERIES",
    )
    args = parser.parse_args()

    from app.database import SessionLocal
    from app.models.chat_project import ChatProject
    from app.models.tenant import Tenant
    from app.services.catalog_search_router import (
        apply_search_mode_to_analysis,
        classify_search_mode,
    )
    from app.services.support_chat_service import (
        QueryAnalysis,
        _enrich_query_analysis,
        _search_catalog_image_with_fallback,
        _whatsapp_image_search_mode,
    )

    db = SessionLocal()
    try:
        project = None
        if args.project_id:
            project = db.query(ChatProject).filter(ChatProject.id == args.project_id).first()
        else:
            project = (
                db.query(ChatProject)
                .filter(ChatProject.company_name.ilike(f"%{args.company.strip()}%"))
                .filter(ChatProject.use_products_enabled == True)
                .first()
            )
        if not project or not project.product_project_id:
            print("No catalog project found.")
            return 1

        tenant = db.query(Tenant).filter(Tenant.id == project.tenant_id).first()
        if not tenant:
            print("Tenant missing.")
            return 1

        catalog_id: UUID = project.product_project_id
        print(
            f"\n=== WhatsApp image fallback test ===\n"
            f"Company: {project.company_name}\n"
            f"Project: {project.id}\n"
            f"Catalog: {catalog_id}\n"
        )

        query_items = (
            [(q, "") for q in args.queries]
            if args.queries
            else DEFAULT_QUERIES
        )

        original_search = _patch_search_for_trace()
        passed = failed = 0

        try:
            for query, note in query_items:
                _attempt_log.clear()
                base_mode = classify_search_mode(query)
                analysis = QueryAnalysis(
                    search_catalog=True,
                    search_docs=False,
                    search_intent=query[:200],
                )
                image_mode = _whatsapp_image_search_mode(
                    base_mode,
                    inbound_media_type="image",
                    image_catalog_search=True,
                )
                apply_search_mode_to_analysis(analysis, image_mode)
                analysis = _enrich_query_analysis(
                    query,
                    analysis,
                    catalog_enabled=True,
                    db=db,
                    catalog_id=catalog_id,
                    project_id=project.id,
                )

                products, used, hit_query = _search_catalog_image_with_fallback(
                    db,
                    catalog_id,
                    query,
                    limit=5,
                    channel="whatsapp",
                    recent_product_ids=None,
                    refers_recent_product=False,
                    analysis=copy.deepcopy(analysis),
                    client=None,
                    rotation_exclude=None,
                    strict_rotation=False,
                    project_id=project.id,
                )

                ok = bool(products)
                passed += int(ok)
                failed += int(not ok)
                status = "HIT" if ok else "MISS"
                print(f"\n--- [{status}] {query!r} {f'({note})' if note else ''}")
                print(f"    start_mode={image_mode} final_mode={used.search_mode} hit_query={hit_query!r}")
                if products:
                    names = [p.get("name", "") for p in products[:3]]
                    print(f"    products ({len(products)}): {names}")
                print("    attempts:")
                for i, att in enumerate(_attempt_log, 1):
                    mark = " *" if att["count"] else ""
                    print(
                        f"      {i}. mode={att['mode']:<5} count={att['count']} "
                        f"query={att['query']!r}{mark}"
                    )
                    if att["count"] and att["top"]:
                        print(f"         top={att['top'][:70]!r}")
        finally:
            _restore_search(original_search)

        print(f"\n=== SUMMARY: {passed} hits / {failed} misses / {len(query_items)} queries ===\n")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
