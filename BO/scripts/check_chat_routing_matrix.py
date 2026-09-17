"""Walk a scenario matrix through the real routing code and print the result.

No server, database or OpenAI key is needed: catalog vocabulary and entitlements
are stubbed, everything else is the code that runs in production. Use it to see
what a message routes to before shipping a routing change.

    python scripts/check_chat_routing_matrix.py
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from unittest.mock import patch
from uuid import uuid4

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.services.chat_followup_service import classify_follow_up  # noqa: E402
from app.services.chat_orchestrator.intent_router import (  # noqa: E402
    has_support_signal,
    route_chat_message,
)
from app.services.support_chat_service import (  # noqa: E402
    QueryAnalysis,
    _apply_shopping_fallback,
)
from app.services.whatsapp_media_service import (  # noqa: E402
    audio_transcript_suggests_catalog_search,
    build_whatsapp_audio_search_message,
    build_whatsapp_image_search_message,
    compact_shopper_query,
    vision_image_suggests_catalog_search,
)

CATALOG_VOCAB = {"nighty", "nighties", "bra", "lingerie", "gown", "robe"}


class FakeProject:
    def __init__(self, catalog: bool = True):
        self.id = uuid4()
        self.tenant_id = uuid4()
        self.use_products_enabled = catalog
        self.product_project_id = uuid4() if catalog else None
        self.agent_voice_preset = "customer_support"
        self.whatsapp_image_enabled = True
        self.whatsapp_voice_in_enabled = True


class FakeTenant:
    id = uuid4()
    agent_voice_preset = "customer_support"
    store_language = ""


@dataclass
class Scenario:
    label: str
    channel: str  # text | image | audio
    message: str = ""
    caption: str = ""
    vision_summary: str = ""
    vision_kind: str = ""
    expect_agent: str = ""
    expect_cards: bool = False


SCENARIOS = [
    Scenario(
        label="text: product name",
        channel="text",
        message="red nighty",
        expect_agent="ecommerce_order_taker",
        expect_cards=True,
    ),
    Scenario(
        label="text: policy question",
        channel="text",
        message="what is your return policy",
        expect_agent="customer_support",
        expect_cards=False,
    ),
    Scenario(
        label="text: support wording + product ask",
        channel="text",
        message="my strap is broken, do you have another nighty",
        expect_agent="customer_support",
        expect_cards=True,
    ),
    Scenario(
        label="text: product + policy in one message",
        channel="text",
        message="do you have black nighties and what is your return policy",
        expect_agent="customer_support",
        expect_cards=True,
    ),
    Scenario(
        label="text: order intent after cards",
        channel="text",
        message="I want this one",
        expect_agent="ecommerce_order_taker",
        expect_cards=True,
    ),
    Scenario(
        label="text: smalltalk",
        channel="text",
        message="hello",
        expect_agent="customer_support",
        expect_cards=False,
    ),
    Scenario(
        label="image: product photo, no caption",
        channel="image",
        vision_summary="Short pink satin nightdress with lace trim",
        vision_kind="product",
        expect_agent="ecommerce_order_taker",
        expect_cards=True,
    ),
    Scenario(
        label="image: damaged item photo",
        channel="image",
        vision_summary="Torn shoulder strap on a black bra, fabric frayed",
        vision_kind="support",
        expect_agent="customer_support",
        expect_cards=False,
    ),
    Scenario(
        label="image: damage photo + shop caption",
        channel="image",
        caption="do you have this one",
        vision_summary="Damaged shoulder strap on a black bra",
        vision_kind="support",
        expect_agent="customer_support",
        expect_cards=True,
    ),
    Scenario(
        label="audio: product question",
        channel="audio",
        message="do you sell nighties",
        expect_agent="ecommerce_order_taker",
        expect_cards=True,
    ),
    Scenario(
        label="audio: order status complaint",
        channel="audio",
        message="where is my order it has not arrived",
        expect_agent="customer_support",
        expect_cards=False,
    ),
]


def _media_decision(s: Scenario) -> tuple[bool, str]:
    """(catalog search wanted, text handed to the chat pipeline)."""
    if s.channel == "image":
        wants = vision_image_suggests_catalog_search(
            s.caption,
            s.vision_summary,
            catalog_linked=True,
            catalog_vocab=CATALOG_VOCAB,
            vision_kind=s.vision_kind,
        )
        compact = compact_shopper_query(
            s.vision_summary, catalog_vocab=CATALOG_VOCAB,
        )
        text = (
            build_whatsapp_image_search_message(
                s.caption, s.vision_summary, vision_query=compact,
            )
            if wants
            else (s.caption or s.vision_summary)
        )
        return wants, text
    if s.channel == "audio":
        wants = audio_transcript_suggests_catalog_search(
            s.message, catalog_linked=True, catalog_vocab=CATALOG_VOCAB,
        )
        text = build_whatsapp_audio_search_message(s.message) if wants else s.message
        return wants, text
    return False, s.message


def run() -> int:
    tenant, project = FakeTenant(), FakeProject()
    rows = []
    failures = 0

    for s in SCENARIOS:
        media_search, text = _media_decision(s)
        routing = route_chat_message(
            text, tenant=tenant, project=project, db=None, channel=
            "whatsapp" if s.channel != "text" else "embed",
        )

        # The orchestrator promotes media that turned out to be about a product.
        intent = routing.intent.value
        agent = routing.agent_id.value
        if media_search:
            media_ctx = s.vision_summary if s.channel == "image" else ""
            if has_support_signal(text) or has_support_signal(media_ctx):
                intent, agent = "mixed", "customer_support"
            else:
                intent, agent = "shop", "ecommerce_order_taker"

        follow_up = classify_follow_up(text) or "-"
        analysis = _apply_shopping_fallback(
            text,
            QueryAnalysis(
                search_catalog=intent in ("shop", "mixed"),
                search_docs=intent in ("support", "mixed"),
            ),
            catalog_enabled=True,
            routing_intent=intent,
        )
        # An order follow-up answers from the products already on screen.
        cards = bool(analysis.search_catalog) or follow_up == "order"

        ok = agent == s.expect_agent and cards == s.expect_cards
        failures += int(not ok)
        rows.append(
            (
                "OK" if ok else "FAIL",
                s.label,
                intent,
                agent,
                "catalog" if analysis.search_catalog else "",
                "kb" if analysis.search_docs else "",
                follow_up,
                "cards" if cards else "text only",
            )
        )

    widths = [max(len(str(r[i])) for r in rows) for i in range(len(rows[0]))]
    header = ("", "scenario", "intent", "agent", "catalog", "kb", "follow-up", "reply")
    widths = [max(w, len(h)) for w, h in zip(widths, header)]
    line = "  ".join(h.ljust(w) for h, w in zip(header, widths))
    print(line)
    print("-" * len(line))
    for row in rows:
        print("  ".join(str(c).ljust(w) for c, w in zip(row, widths)))
    print(f"\n{len(rows) - failures}/{len(rows)} scenarios matched expectations")
    return 1 if failures else 0


if __name__ == "__main__":
    with patch(
        "app.services.chat_orchestrator.intent_router._resolve_entitled_agents",
        lambda tenant, db: ["customer_support", "ecommerce_order_taker"],
    ), patch(
        "app.services.support_chat_service._catalog_vocabulary",
        lambda db, catalog_id: CATALOG_VOCAB,
    ), patch(
        "app.services.whatsapp_media_service._load_catalog_vocab",
        lambda db, catalog_id: CATALOG_VOCAB,
    ):
        raise SystemExit(run())
