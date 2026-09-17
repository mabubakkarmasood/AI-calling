"""Seed default chat token add-on packs and remove misconfigured legacy row."""
from __future__ import annotations

import uuid
from datetime import datetime

from app.database import SessionLocal
from app.models.plan import Addon
from app.utils.provider_pricing import addon_pack_price_from_openai, load_provider_pricing

PACKS = [
    {
        "slug": "chat-tokens-10k",
        "name": "10,000 Chat Tokens",
        "description": "One-time top-up - never expires",
        "quantity": 10_000,
        "sort_order": 1,
    },
    {
        "slug": "chat-tokens-50k",
        "name": "50,000 Chat Tokens",
        "description": "One-time top-up - never expires",
        "quantity": 50_000,
        "sort_order": 2,
    },
    {
        "slug": "chat-tokens-200k",
        "name": "200,000 Chat Tokens",
        "description": "One-time top-up - never expires",
        "quantity": 200_000,
        "sort_order": 3,
    },
]

LEGACY_SLUGS = ("calls",)


def main() -> None:
    db = SessionLocal()
    try:
        customer_1k = load_provider_pricing(db).openai.customer_usd_per_1k_tokens

        removed = 0
        for slug in LEGACY_SLUGS:
            row = db.query(Addon).filter(Addon.slug == slug).first()
            if row:
                db.delete(row)
                removed += 1
                print(f"Deleted legacy add-on: {slug} ({row.feature_key})")

        created = 0
        updated = 0
        for pack in PACKS:
            price = addon_pack_price_from_openai(pack["quantity"], customer_1k)
            row = db.query(Addon).filter(Addon.slug == pack["slug"]).first()
            if row:
                row.feature_key = "embed_chat_widget"
                row.name = pack["name"]
                row.description = pack["description"]
                row.unit = "tokens"
                row.quantity = pack["quantity"]
                row.price = price
                row.is_active = True
                row.sort_order = pack["sort_order"]
                row.updated_at = datetime.utcnow()
                updated += 1
                print(f"Updated: {pack['slug']} (${price})")
            else:
                db.add(
                    Addon(
                        id=uuid.uuid4(),
                        slug=pack["slug"],
                        feature_key="embed_chat_widget",
                        name=pack["name"],
                        description=pack["description"],
                        unit="tokens",
                        quantity=pack["quantity"],
                        price=price,
                        individual_price=None,
                        is_active=True,
                        sort_order=pack["sort_order"],
                        created_at=datetime.utcnow(),
                        updated_at=datetime.utcnow(),
                    )
                )
                created += 1
                print(f"Created: {pack['slug']} (${price})")

        db.commit()
        print(f"Done. removed={removed} created={created} updated={updated} customer_1k=${customer_1k}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
