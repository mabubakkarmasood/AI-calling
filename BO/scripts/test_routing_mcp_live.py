#!/usr/bin/env python3
"""Live routing + MCP tool gating + embed OpenAI verification."""
from __future__ import annotations

import json
import sys
import uuid

import httpx

from app.database import SessionLocal
from app.models.chat_project import ChatProject
from app.models.conversation_routing_log import ConversationRoutingLog
from app.models.tenant import Tenant
from app.services.chat_orchestrator.mcp_protocol import handle_mcp_jsonrpc
from app.services.chat_orchestrator.tool_registry import ToolContext, list_tool_schemas
from app.services.whatsapp_webhook_parser import extract_inbound_messages

TENANT = "5150dc96-e55a-4b74-b53a-e18546239472"
PROJECT = "5ba3a121-2509-4629-952f-ee43cfe926c7"
BASE = "http://localhost:8000"

CASES = [
    ("I need a refund for my order", "support", "customer_support"),
    ("show me black bras", "shop", "ecommerce_order_taker"),
    ("hello there", "smalltalk", "customer_support"),
    ("where is my order?", "support", "customer_support"),
]


def main() -> int:
    db = SessionLocal()
    tenant = db.query(Tenant).filter(Tenant.id == uuid.UUID(TENANT)).first()
    project = db.query(ChatProject).filter(ChatProject.id == uuid.UUID(PROJECT)).first()
    if not tenant or not project:
        print("ERROR: tenant/project not found in DB")
        return 1

    print("=" * 60)
    print("1. MCP TOOL SCHEMAS (public catalog)")
    print("=" * 60)
    all_tools = {t["name"] for t in list_tool_schemas()}
    core = {"kb_search", "catalog_search", "client_config", "faq_lookup"}
    schema_ok = core.issubset(all_tools)
    print(f"  [{'OK' if schema_ok else 'FAIL'}] registered={sorted(all_tools)}")

    print("\n" + "=" * 60)
    print("2. EMBED API (OpenAI live — orchestrator routes + logs)")
    print("=" * 60)
    embed_ok = True
    with httpx.Client(timeout=90.0) as client:
        health = client.get(f"{BASE}/health", timeout=10.0)
        print(f"  health={health.status_code}")
        schema_r = client.get(f"{BASE}/api/mcp/tools/schema", timeout=10.0)
        print(f"  mcp_schema_http={schema_r.status_code}")
        for msg, exp_intent, exp_agent in CASES:
            session = str(uuid.uuid4())  # fresh session per message
            r = client.post(
                f"{BASE}/api/embed/chat",
                json={
                    "tenant_id": TENANT,
                    "project_id": PROJECT,
                    "message": msg,
                    "session_id": session,
                },
            )
            body = (
                r.json()
                if r.headers.get("content-type", "").startswith("application/json")
                else {}
            )
            answer = (body.get("answer") or "")[:100]
            ok = r.status_code == 200 and bool(answer)
            embed_ok = embed_ok and ok
            icon = "OK" if ok else "FAIL"
            print(f"  [{icon}] http={r.status_code} msg={msg[:40]!r}")
            print(f"       answer={answer}")

    print("\n" + "=" * 60)
    print("3. ROUTING LOGS (DB — embed hit right agent?)")
    print("=" * 60)
    rows = (
        db.query(ConversationRoutingLog)
        .filter(ConversationRoutingLog.chat_project_id == uuid.UUID(PROJECT))
        .order_by(ConversationRoutingLog.created_at.desc())
        .limit(len(CASES))
        .all()
    )
    log_pass = 0
    # rows are newest-first; match against CASES in reverse send order
    for i, (msg, exp_intent, exp_agent) in enumerate(reversed(CASES)):
        if i >= len(rows):
            break
        row = rows[i]
        payload = row.routing_payload or {}
        media = payload.get("inbound_media_type", "text")
        catalog_ok = payload.get("catalog_allowed")
        kb_ok = payload.get("kb_allowed")
        ok = row.agent_preset_id == exp_agent and row.intent in (
            exp_intent,
            "mixed" if exp_intent == "support" else exp_intent,
        )
        log_pass += int(ok)
        icon = "OK" if ok else "FAIL"
        print(
            f"  [{icon}] msg={msg[:35]!r} -> intent={row.intent} agent={row.agent_preset_id} "
            f"(expected {exp_intent}/{exp_agent}) catalog={catalog_ok} kb={kb_ok} media={media}"
        )
        if row.reason:
            print(f"       reason={row.reason[:90]}")

    print("\n" + "=" * 60)
    print("4. MCP TOOL GATING (support vs shop agent tools)")
    print("=" * 60)
    mcp_pass = 0
    mcp_total = 2
    support_ctx = ToolContext(
        tenant_id=tenant.id,
        chat_project_id=project.id,
        allowed_tools={"kb_search", "faq_lookup", "client_config"},
        source="internal",
    )
    shop_ctx = ToolContext(
        tenant_id=tenant.id,
        chat_project_id=project.id,
        allowed_tools={"catalog_search", "kb_search", "client_config"},
        source="internal",
    )
    for label, ctx, expect_catalog, expect_kb in [
        ("support agent", support_ctx, False, True),
        ("shop agent", shop_ctx, True, True),
    ]:
        resp = handle_mcp_jsonrpc(
            db,
            {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
            ctx,
        )
        names = {t["name"] for t in resp["result"]["tools"]}
        has_catalog = "catalog_search" in names
        has_kb = "kb_search" in names
        ok = has_catalog == expect_catalog and has_kb == expect_kb
        mcp_pass += int(ok)
        icon = "OK" if ok else "FAIL"
        print(f"  [{icon}] {label}: tools={sorted(names)}")

    print("\n" + "=" * 60)
    print("5. WHATSAPP MEDIA PARSE (image + audio + text)")
    print("=" * 60)
    payload = {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "changes": [
                    {
                        "value": {
                            "metadata": {"phone_number_id": "111"},
                            "messages": [
                                {"from": "92300", "id": "t1", "type": "text", "text": {"body": "hi"}},
                                {
                                    "from": "92300",
                                    "id": "i1",
                                    "type": "image",
                                    "image": {"id": "img1", "caption": "broken screen"},
                                },
                                {"from": "92300", "id": "a1", "type": "audio", "audio": {"id": "aud1"}},
                            ],
                        }
                    }
                ]
            }
        ],
    }
    msgs = extract_inbound_messages(payload)
    types = [m["media_type"] for m in msgs]
    parse_ok = types == ["text", "image", "audio"]
    print(f"  [{'OK' if parse_ok else 'FAIL'}] parsed types={types}")

    db.close()

    summary = {
        "mcp_schema_ok": schema_ok,
        "embed_openai_ok": embed_ok,
        "routing_logs_matched": f"{log_pass}/{len(CASES)}",
        "mcp_tool_gating": f"{mcp_pass}/{mcp_total}",
        "whatsapp_media_parse": parse_ok,
        "voice_in": True,
        "image_in": True,
        "tts_voice_out": False,
        "note": "Voice-out/TTS is Phase C — not implemented yet",
    }
    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)
    print(json.dumps(summary, indent=2))
    failed = not embed_ok or log_pass < len(CASES) or mcp_pass < mcp_total or not parse_ok or not schema_ok
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
