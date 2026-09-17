#!/usr/bin/env python3
"""Live routing verification — intent router + embed API + DB logs."""
from __future__ import annotations

import json
import sys
import uuid
from dataclasses import dataclass

import httpx

BASE = "http://localhost:8000"

# Project with catalog linked (dfg tenant)
TENANT_ID = "5150dc96-e55a-4b74-b53a-e18546239472"
PROJECT_ID = "5ba3a121-2509-4629-952f-ee43cfe926c7"

# Project without catalog (Henry Corp)
TENANT_NO_CATALOG = "63419457-1757-40f9-9291-b50999625a3e"
PROJECT_NO_CATALOG = "549ea85e-b199-4249-b4a6-5c7a58ae50a3"


@dataclass
class RoutingCase:
    message: str
    expected_intent: str
    expected_agent: str
    tenant_id: str = TENANT_ID
    project_id: str = PROJECT_ID
    label: str = ""


CASES = [
    RoutingCase("I need a refund for my order", "support", "customer_support", label="refund → support"),
    RoutingCase("where is my order?", "support", "customer_support", label="order status → support"),
    RoutingCase("show me red shoes", "shop", "ecommerce_order_taker", label="product search → shop"),
    RoutingCase("do you have black bras?", "shop", "ecommerce_order_taker", label="catalog query → shop"),
    RoutingCase("hello", "smalltalk", "customer_support", label="greeting → smalltalk/support"),
    RoutingCase(
        "I want to return this and also show me more options",
        "mixed",
        "customer_support",
        label="mixed support+shop → support",
    ),
    RoutingCase(
        "show me laptops",
        "support",
        "customer_support",
        tenant_id=TENANT_NO_CATALOG,
        project_id=PROJECT_NO_CATALOG,
        label="shop intent, no catalog → support fallback",
    ),
]


def test_intent_router_in_process() -> list[dict]:
    """Run intent router directly (no OpenAI needed)."""
    from app.database import SessionLocal
    from app.models.chat_project import ChatProject
    from app.models.tenant import Tenant
    from app.services.chat_orchestrator.intent_router import route_chat_message

    db = SessionLocal()
    results = []
    try:
        for case in CASES:
            tenant = db.query(Tenant).filter(Tenant.id == uuid.UUID(case.tenant_id)).first()
            project = db.query(ChatProject).filter(ChatProject.id == uuid.UUID(case.project_id)).first()
            if not tenant or not project:
                results.append({"case": case.label, "status": "SKIP", "error": "tenant/project not found"})
                continue
            decision = route_chat_message(
                case.message,
                tenant=tenant,
                project=project,
                db=db,
                channel="embed",
            )
            ok = (
                decision.intent.value == case.expected_intent
                and decision.agent_id.value == case.expected_agent
            )
            results.append(
                {
                    "case": case.label,
                    "message": case.message[:60],
                    "status": "PASS" if ok else "FAIL",
                    "expected": f"{case.expected_intent}/{case.expected_agent}",
                    "got": f"{decision.intent.value}/{decision.agent_id.value}",
                    "reason": decision.reason,
                    "confidence": decision.confidence,
                }
            )
    finally:
        db.close()
    return results


def test_embed_api() -> list[dict]:
    """Hit embed chat API — may fail if OpenAI credits exhausted."""
    results = []
    session = str(uuid.uuid4())
    test_messages = [
        ("I need help with my refund", "support"),
        ("show me products", "shop"),
    ]
    with httpx.Client(timeout=60.0) as client:
        for msg, expected_intent in test_messages:
            try:
                r = client.post(
                    f"{BASE}/api/embed/chat",
                    json={
                        "tenant_id": TENANT_ID,
                        "project_id": PROJECT_ID,
                        "message": msg,
                        "session_id": session,
                    },
                )
                body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
                answer = (body.get("answer") or "")[:120]
                results.append(
                    {
                        "message": msg,
                        "http": r.status_code,
                        "answer_preview": answer,
                        "expected_intent": expected_intent,
                        "conversation_id": body.get("conversation_id"),
                    }
                )
            except Exception as exc:
                results.append({"message": msg, "error": str(exc)})
    return results


def check_routing_logs() -> list[dict]:
    from app.database import SessionLocal
    from app.models.conversation_routing_log import ConversationRoutingLog

    db = SessionLocal()
    try:
        rows = (
            db.query(ConversationRoutingLog)
            .filter(ConversationRoutingLog.chat_project_id == uuid.UUID(PROJECT_ID))
            .order_by(ConversationRoutingLog.created_at.desc())
            .limit(10)
            .all()
        )
        return [
            {
                "intent": r.intent,
                "agent": r.agent_preset_id,
                "reason": r.reason,
                "preview": (r.message_preview or "")[:50],
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]
    finally:
        db.close()


def main() -> int:
    print("=" * 60)
    print("1. INTENT ROUTER (in-process, no OpenAI)")
    print("=" * 60)
    router_results = test_intent_router_in_process()
    passes = sum(1 for r in router_results if r.get("status") == "PASS")
    fails = sum(1 for r in router_results if r.get("status") == "FAIL")
    for r in router_results:
        icon = "OK" if r.get("status") == "PASS" else ("!!" if r.get("status") == "FAIL" else "--")
        print(f"  [{icon}] {r.get('case', r)}")
        if r.get("got"):
            print(f"       got={r['got']} reason={r.get('reason')}")
    print(f"\nRouter: {passes} passed, {fails} failed\n")

    print("=" * 60)
    print("2. EMBED API (live HTTP — needs OpenAI credits)")
    print("=" * 60)
    try:
        health = httpx.get(f"{BASE}/health", timeout=5.0)
        print(f"  Health: {health.status_code}")
    except Exception as e:
        print(f"  Health check failed: {e}")
        return 1

    embed_results = test_embed_api()
    for r in embed_results:
        print(f"  msg={r.get('message')!r} http={r.get('http')} answer={r.get('answer_preview', r.get('error', ''))[:80]}")

    print("\n" + "=" * 60)
    print("3. RECENT ROUTING LOGS (DB)")
    print("=" * 60)
    try:
        logs = check_routing_logs()
        if not logs:
            print("  (no routing logs yet for this project)")
        for log in logs[:5]:
            print(f"  [{log['intent']}/{log['agent']}] {log['preview']!r} — {log['reason']}")
    except Exception as e:
        print(f"  DB log check skipped: {e}")

    print("\n" + json.dumps({"router_pass": passes, "router_fail": fails}, indent=2))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
