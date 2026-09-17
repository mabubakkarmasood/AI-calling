#!/usr/bin/env python3
"""Test WhatsApp image → vision → catalog search routing logic."""
from __future__ import annotations

import json
import sys
import uuid
from dataclasses import dataclass

import httpx

from app.services.chat_orchestrator.intent_router import route_chat_message
from app.services.whatsapp_media_service import (
    build_whatsapp_image_search_message,
    vision_image_suggests_catalog_search,
)

TENANT = "5150dc96-e55a-4b74-b53a-e18546239472"
PROJECT = "5ba3a121-2509-4629-952f-ee43cfe926c7"
BASE = "http://localhost:8000"


@dataclass
class ImageScenario:
    label: str
    caption: str
    vision_summary: str
    catalog_linked: bool
    expect_search: bool
    expect_agent: str | None  # after building search message + route


SCENARIOS = [
    ImageScenario(
        "Product photo, no caption",
        "",
        "Red leather handbag with gold clasp and brand label visible on tag",
        True,
        True,
        "ecommerce_order_taker",
    ),
    ImageScenario(
        "Product photo + shop caption",
        "Do you have this in medium?",
        "Black Nike sports bra, size M on tag",
        True,
        True,
        "ecommerce_order_taker",
    ),
    ImageScenario(
        "Damage photo, no caption",
        "",
        "Cracked phone screen with visible fracture, customer damage photo",
        True,
        False,
        "customer_support",
    ),
    ImageScenario(
        "Receipt photo",
        "",
        "Store receipt screenshot showing order #12345 and total amount",
        True,
        False,
        "customer_support",
    ),
    ImageScenario(
        "Product photo but no catalog",
        "",
        "Red dress, floral pattern, size M",
        False,
        False,
        "customer_support",
    ),
    ImageScenario(
        "Refund caption only (support)",
        "I need a refund for this order",
        "Brown cardboard shipping box on doorstep",
        True,
        False,
        "customer_support",
    ),
    ImageScenario(
        "Vision product + user confirms later (simulated caption)",
        "Yes that's the one, size L",
        "Blue denim jacket with silver buttons",
        True,
        True,
        "ecommerce_order_taker",
    ),
]


def test_classification_matrix() -> tuple[int, int]:
    print("=" * 60)
    print("1. VISION → CATALOG SEARCH CLASSIFICATION")
    print("=" * 60)
    passed = failed = 0
    for s in SCENARIOS:
        got = vision_image_suggests_catalog_search(
            s.caption, s.vision_summary, catalog_linked=s.catalog_linked
        )
        ok = got == s.expect_search
        passed += int(ok)
        failed += int(not ok)
        icon = "OK" if ok else "FAIL"
        msg = build_whatsapp_image_search_message(s.caption, s.vision_summary) if got else (
            s.caption.strip() or "The customer shared a product photo without a caption."
        )
        print(f"  [{icon}] {s.label}")
        print(f"       expect_search={s.expect_search} got={got}")
        print(f"       chat_message={msg[:90]!r}")
    return passed, failed


def test_intent_router_on_built_messages() -> tuple[int, int]:
    from app.database import SessionLocal
    from app.models.chat_project import ChatProject
    from app.models.tenant import Tenant

    print("\n" + "=" * 60)
    print("2. INTENT ROUTER ON BUILT IMAGE MESSAGES")
    print("=" * 60)
    db = SessionLocal()
    tenant = db.query(Tenant).filter(Tenant.id == uuid.UUID(TENANT)).first()
    project = db.query(ChatProject).filter(ChatProject.id == uuid.UUID(PROJECT)).first()
    passed = failed = 0
    if not tenant or not project:
        print("  SKIP: tenant/project not in DB")
        db.close()
        return 0, len(SCENARIOS)

    for s in SCENARIOS:
        if not s.catalog_linked and s.expect_agent:
            proj = project
        else:
            proj = project
        use_search = vision_image_suggests_catalog_search(
            s.caption, s.vision_summary, catalog_linked=s.catalog_linked
        )
        if use_search:
            message = build_whatsapp_image_search_message(s.caption, s.vision_summary)
        else:
            message = s.caption.strip() or "Customer sent a photo."

        if not s.catalog_linked:
            # simulate project without catalog
            class _NoCatalog:
                use_products_enabled = False
                product_project_id = None
                id = project.id
                agent_voice_preset = getattr(project, "agent_voice_preset", None)

            route_project = _NoCatalog()
        else:
            route_project = project

        try:
            decision = route_chat_message(
                message,
                tenant=tenant,
                project=route_project,
                db=db,
                channel="whatsapp",
            )
            agent = decision.agent_id.value
            if s.expect_agent:
                ok = agent == s.expect_agent
            else:
                ok = True
            passed += int(ok)
            failed += int(not ok)
            icon = "OK" if ok else "FAIL"
            print(
                f"  [{icon}] {s.label}: agent={agent} "
                f"(expected {s.expect_agent}) intent={decision.intent.value} "
                f"catalog={decision.catalog_allowed}"
            )
        except Exception as exc:
            failed += 1
            print(f"  [FAIL] {s.label}: {exc}")

    db.close()
    return passed, failed


def test_embed_live_for_shop_image() -> bool:
    print("\n" + "=" * 60)
    print("3. LIVE EMBED — simulated product image search text")
    print("=" * 60)
    caption = "Do you have this?"
    vision = "Red handbag with gold clasp, leather, brand label visible"
    search_text = build_whatsapp_image_search_message(caption, vision)
    print(f"  search_text={search_text[:100]!r}")
    try:
        with httpx.Client(timeout=90.0) as client:
            r = client.post(
                f"{BASE}/api/embed/chat",
                json={
                    "tenant_id": TENANT,
                    "project_id": PROJECT,
                    "message": search_text,
                    "session_id": str(uuid.uuid4()),
                },
            )
            body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
            answer = (body.get("answer") or "")[:120]
            products = len(body.get("products") or [])
            ok = r.status_code == 200 and bool(answer)
            print(f"  [{'OK' if ok else 'FAIL'}] http={r.status_code} products={products}")
            print(f"       answer={answer}")
            return ok
    except Exception as exc:
        print(f"  [FAIL] {exc}")
        return False


def test_routing_log_after_live() -> bool:
    from app.database import SessionLocal
    from app.models.conversation_routing_log import ConversationRoutingLog

    print("\n" + "=" * 60)
    print("4. ROUTING LOG — last embed used shop agent?")
    print("=" * 60)
    db = SessionLocal()
    row = (
        db.query(ConversationRoutingLog)
        .filter(ConversationRoutingLog.chat_project_id == uuid.UUID(PROJECT))
        .order_by(ConversationRoutingLog.created_at.desc())
        .first()
    )
    db.close()
    if not row:
        print("  [??] no routing log")
        return False
    ok = row.agent_preset_id == "ecommerce_order_taker" and row.intent in ("shop", "mixed")
    print(
        f"  [{'OK' if ok else 'FAIL'}] intent={row.intent} agent={row.agent_preset_id} "
        f"preview={(row.message_preview or '')[:60]!r}"
    )
    return ok


def main() -> int:
    c_pass, c_fail = test_classification_matrix()
    r_pass, r_fail = test_intent_router_on_built_messages()
    embed_ok = test_embed_live_for_shop_image()
    log_ok = test_routing_log_after_live()

    summary = {
        "classification_pass": c_pass,
        "classification_fail": c_fail,
        "classification_total": len(SCENARIOS),
        "router_pass": r_pass,
        "router_fail": r_fail,
        "embed_live_ok": embed_ok,
        "routing_log_shop": log_ok,
    }
    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)
    print(json.dumps(summary, indent=2))

    all_ok = (
        c_fail == 0
        and r_fail == 0
        and embed_ok
        and log_ok
    )
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
