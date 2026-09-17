"""Eval set: catalog vs policy routing and product hit checks."""
from __future__ import annotations

import json
from pathlib import Path
from uuid import uuid4

from app.models.product import Product
from app.services.support_chat_service import (
    QueryAnalysis,
    _apply_shopping_fallback,
    search_catalog_products,
)
from tests.unit.test_support_chat_products import _FakeDB

EVAL_PATH = Path(__file__).resolve().parents[1] / "eval" / "catalog_search_eval.json"
_EVAL_STOP = frozenset({
    "something", "for", "the", "a", "an", "do", "you", "have", "me", "show",
    "looking", "and", "what", "is", "your", "as", "to", "of", "in", "this",
})


def _load_eval() -> dict:
    return json.loads(EVAL_PATH.read_text(encoding="utf-8"))


def _products_from_eval(catalog_id, rows: list[dict]) -> list[Product]:
    tenant_id = uuid4()
    out: list[Product] = []
    for row in rows:
        out.append(
            Product(
                id=uuid4(),
                tenant_id=tenant_id,
                product_project_id=catalog_id,
                name=row["name"],
                brand=row.get("brand"),
                category=row.get("category"),
                color=row.get("color") or None,
                size=row.get("size") or None,
                audience=row.get("audience") or None,
                meta_keywords=row.get("meta_keywords") or None,
                description=row.get("description") or row.get("meta_keywords") or None,
                is_active=True,
            )
        )
    return out


def test_eval_set_has_at_least_fifty_cases():
    data = _load_eval()
    assert len(data["cases"]) >= 50
    assert len(data["catalog"]) >= 8


def test_eval_set_catalog_and_policy_routes_and_hits():
    data = _load_eval()
    catalog_id = uuid4()
    products = _products_from_eval(catalog_id, data["catalog"])
    db = _FakeDB(products)
    failures: list[str] = []

    for case in data["cases"]:
        query = case["query"]
        analysis = _apply_shopping_fallback(
            query,
            QueryAnalysis(search_catalog=False, search_docs=False),
            catalog_enabled=True,
        )
        route = case["route"]
        if route == "policy":
            if analysis.search_catalog or not analysis.search_docs:
                failures.append(f"{case['id']} policy route failed for {query!r}")
            continue
        if route == "mixed":
            if not (analysis.search_catalog and analysis.search_docs):
                failures.append(f"{case['id']} mixed route failed for {query!r}")
        elif route == "catalog":
            if not analysis.search_catalog or analysis.search_docs:
                failures.append(f"{case['id']} catalog route failed for {query!r}")
        needle = case.get("expect_name_contains")
        if not needle:
            continue
        terms = [
            w for w in query.lower().split()
            if len(w) > 1 and w not in _EVAL_STOP
        ]
        search = QueryAnalysis(
            search_catalog=True,
            product_search_terms=terms,
            beta_search_terms=terms,
            query_style="problem",
            variant_color=case.get("color") or "",
            variant_size=case.get("size") or "",
        )
        hits = search_catalog_products(
            db,
            catalog_id,
            query,
            search_terms=search.product_search_terms,
            analysis=search,
        )
        names = " ".join(p.get("name") or "" for p in hits)
        if needle.lower() not in names.lower():
            failures.append(
                f"{case['id']} expected {needle!r} in results for {query!r}, got {names!r}"
            )

    assert not failures, "\n".join(failures)
