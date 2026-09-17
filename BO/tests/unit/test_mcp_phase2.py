"""Phase 2 MCP protocol and tool registry tests."""
import uuid

import pytest

from app.services.chat_orchestrator.mcp_protocol import handle_mcp_jsonrpc
from app.services.chat_orchestrator.tool_registry import (
    ToolContext,
    list_tool_schemas,
)


class _FakeDB:
    def add(self, *_a, **_k):
        pass

    def commit(self):
        pass

    def rollback(self):
        pass


def test_list_tool_schemas_has_core_tools():
    names = {t["name"] for t in list_tool_schemas()}
    assert "kb_search" in names
    assert "catalog_search" in names
    assert "client_config" in names


def test_mcp_tools_list():
    ctx = ToolContext(
        tenant_id=uuid.uuid4(),
        allowed_tools={"kb_search", "faq_lookup", "client_config"},
        source="mcp_api",
    )
    resp = handle_mcp_jsonrpc(
        _FakeDB(),
        {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
        ctx,
    )
    assert "result" in resp
    tools = resp["result"]["tools"]
    assert all(t["name"] in ctx.allowed_tools for t in tools)
    assert "catalog_search" not in {t["name"] for t in tools}


def test_mcp_initialize():
    ctx = ToolContext(tenant_id=uuid.uuid4(), source="mcp_api")
    resp = handle_mcp_jsonrpc(
        _FakeDB(),
        {"jsonrpc": "2.0", "id": "init", "method": "initialize", "params": {}},
        ctx,
    )
    assert resp["result"]["serverInfo"]["name"] == "khuruf-agent-tools"


def test_mcp_unknown_method():
    ctx = ToolContext(tenant_id=uuid.uuid4(), source="mcp_api")
    resp = handle_mcp_jsonrpc(
        _FakeDB(),
        {"jsonrpc": "2.0", "id": 2, "method": "unknown/method", "params": {}},
        ctx,
    )
    assert "error" in resp
    assert resp["error"]["code"] == -32601


def test_invoke_tool_blocks_disallowed():
    from app.services.chat_orchestrator.tool_registry import invoke_tool

    ctx = ToolContext(
        tenant_id=uuid.uuid4(),
        allowed_tools={"kb_search"},
        source="internal",
    )
    with pytest.raises(PermissionError):
        invoke_tool(
            _FakeDB(),
            "catalog_search",
            {
                "query": "bra",
                "tenant_id": str(ctx.tenant_id),
                "chat_project_id": str(uuid.uuid4()),
            },
            ctx,
        )
