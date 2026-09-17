#!/usr/bin/env python3
"""One-off ops: rebuild catalog cache, upload policy KB."""
from __future__ import annotations

import uuid

from app.database import SessionLocal
from app.services.catalog_cache_service import rebuild_catalog_cache
from app.services.knowledge_base import KnowledgeBaseService

TENANT = "5150dc96-e55a-4b74-b53a-e18546239472"
PROJECT = "882c2c0e-b97b-4a31-873a-23b16cb6cc9a"
CATALOG = "1b1fe14b-587f-44da-98b6-f15b181f185f"

POLICY_CHUNKS = [
    (
        "Return Policy: Customers may return unused items within 30 days of delivery "
        "for a full refund. Items must be in original packaging and unused condition. "
        "Refunds are processed within 5-7 business days after we receive the returned item."
    ),
    (
        "Shipping Policy: Standard shipping takes 3-5 business days within Pakistan. "
        "Free shipping is available on qualifying orders. Express shipping (1-2 business days) "
        "may be available at checkout depending on your location."
    ),
    (
        "Contact: For return or shipping questions not covered here, please contact our "
        "support team during business hours and we will assist you."
    ),
]


def main() -> None:
    db = SessionLocal()
    try:
        cache = rebuild_catalog_cache(db, uuid.UUID(CATALOG))
        print(
            f"Cache rebuilt: {len(cache.items)} products, "
            f"{len(cache.categories)} categories"
        )
    finally:
        db.close()

    kb = KnowledgeBaseService()
    doc_id = f"policy-seed-{PROJECT[:8]}"
    kb.store_document_chunks(
        tenant_id=TENANT,
        document_id=doc_id,
        chunks=POLICY_CHUNKS,
        source="store_return_shipping_policy.txt",
        knowledge_base_type="chat_support",
        chat_project_id=PROJECT,
    )
    print(f"Uploaded {len(POLICY_CHUNKS)} policy chunks to chat_support")

    results = kb.query_for_chat(
        TENANT,
        "what is your return policy?",
        top_k=3,
        knowledge_base_type="chat_support",
        chat_project_id=PROJECT,
    )
    if results:
        print(f"KB verify: {len(results)} hits, top score={results[0].score:.3f}")
        print(results[0].content[:120] + "...")
    else:
        print("KB verify: no hits")


if __name__ == "__main__":
    main()
