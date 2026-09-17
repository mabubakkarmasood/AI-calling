"""MCP JSON-RPC 2.0 protocol handler (tools/list, tools/call)."""
from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.services.chat_orchestrator.tool_registry import ToolContext, invoke_tool, list_tool_schemas


class McpProtocolError(Exception):
    def __init__(self, code: int, message: str, data: Any | None = None):
        self.code = code
        self.message = message
        self.data = data
        super().__init__(message)


def handle_mcp_jsonrpc(
    db: Session,
    payload: dict[str, Any],
    ctx: ToolContext,
) -> dict[str, Any]:
    """Handle a single JSON-RPC request. Returns JSON-RPC response object."""
    req_id = payload.get("id")
    method = payload.get("method")
    params = payload.get("params") or {}

    try:
        if method == "initialize":
            result = {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "khuruf-agent-tools", "version": "1.0.0"},
            }
        elif method == "tools/list":
            allowed = ctx.allowed_tools
            tools = list_tool_schemas()
            if allowed:
                tools = [t for t in tools if t["name"] in allowed]
            result = {"tools": tools}
        elif method == "tools/call":
            tool_name = params.get("name") or params.get("tool")
            arguments = params.get("arguments") or {}
            content = invoke_tool(db, str(tool_name), arguments, ctx)
            result = {
                "content": [{"type": "text", "text": _stringify_content(content)}],
                "isError": False,
            }
        elif method == "ping":
            result = {}
        else:
            raise McpProtocolError(-32601, f"Method not found: {method}")

        return {"jsonrpc": "2.0", "id": req_id, "result": result}
    except PermissionError as exc:
        return _error_response(req_id, -32003, str(exc))
    except ValueError as exc:
        return _error_response(req_id, -32602, str(exc))
    except McpProtocolError as exc:
        return _error_response(req_id, exc.code, exc.message, exc.data)
    except Exception as exc:
        return _error_response(req_id, -32603, str(exc)[:500])


def _error_response(req_id: Any, code: int, message: str, data: Any | None = None) -> dict[str, Any]:
    err: dict[str, Any] = {"code": code, "message": message}
    if data is not None:
        err["data"] = data
    return {"jsonrpc": "2.0", "id": req_id, "error": err}


def _stringify_content(content: Any) -> str:
    if isinstance(content, str):
        return content
    import json

    try:
        return json.dumps(content, default=str)
    except Exception:
        return str(content)
