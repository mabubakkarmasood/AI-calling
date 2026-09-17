"""MCP tool API — JSON-RPC + token management (Phase 2)."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Header
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.chat_project import ChatProject
from app.models.user import User
from app.services.chat_orchestrator.mcp_protocol import handle_mcp_jsonrpc
from app.services.chat_orchestrator.tool_registry import ToolContext, list_tool_schemas
from app.services.mcp_tool_token_service import (
    create_mcp_tool_token,
    list_mcp_tool_tokens,
    revoke_mcp_tool_token,
    validate_mcp_tool_token,
)
from app.utils.auth_utils import get_current_user

router = APIRouter()


class McpJsonRpcRequest(BaseModel):
    jsonrpc: str = "2.0"
    id: int | str | None = None
    method: str
    params: dict[str, Any] = Field(default_factory=dict)


class CreateMcpTokenRequest(BaseModel):
    name: str
    chat_project_id: UUID | None = None
    allowed_tools: list[str] = Field(
        default_factory=lambda: ["kb_search", "faq_lookup", "client_config"]
    )
    expires_days: int | None = 365


def _bearer_token(authorization: str | None) -> str | None:
    if not authorization:
        return None
    parts = authorization.split(" ", 1)
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return parts[1].strip()
    return None


def _ctx_from_mcp_token(db: Session, raw_token: str) -> ToolContext:
    row = validate_mcp_tool_token(db, raw_token)
    if not row:
        raise HTTPException(status_code=401, detail="Invalid or expired MCP token")
    return ToolContext(
        tenant_id=row.tenant_id,
        chat_project_id=row.chat_project_id,
        allowed_tools=set(row.allowed_tools or []),
        source="mcp_api",
    )


@router.get("/tools/schema")
def get_tool_schemas():
    """Public MCP tool schemas (no auth required)."""
    return {"tools": list_tool_schemas()}


@router.post("/rpc")
def mcp_jsonrpc(
    body: McpJsonRpcRequest,
    authorization: str | None = Header(None),
    db: Session = Depends(get_db),
):
    """MCP-compatible JSON-RPC endpoint (Bearer mcp_* token required)."""
    token = _bearer_token(authorization)
    if not token:
        raise HTTPException(status_code=401, detail="Bearer MCP token required")
    ctx = _ctx_from_mcp_token(db, token)
    return handle_mcp_jsonrpc(db, body.model_dump(), ctx)


@router.post("/tokens")
def create_token(
    body: CreateMcpTokenRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if body.chat_project_id:
        project = (
            db.query(ChatProject)
            .filter(
                ChatProject.id == body.chat_project_id,
                ChatProject.tenant_id == user.tenant_id,
            )
            .first()
        )
        if not project:
            raise HTTPException(status_code=404, detail="Chat project not found")
    raw, row = create_mcp_tool_token(
        db,
        tenant_id=user.tenant_id,
        chat_project_id=body.chat_project_id,
        name=body.name,
        allowed_tools=body.allowed_tools,
        created_by_user_id=user.id,
        expires_days=body.expires_days,
    )
    return {
        "token": raw,
        "id": str(row.id),
        "token_prefix": row.token_prefix,
        "allowed_tools": row.allowed_tools,
        "expires_at": row.expires_at.isoformat() if row.expires_at else None,
        "message": "Store this token securely; it will not be shown again.",
    }


@router.get("/tokens")
def list_tokens(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"tokens": list_mcp_tool_tokens(db, user.tenant_id)}


@router.delete("/tokens/{token_id}")
def delete_token(
    token_id: UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not revoke_mcp_tool_token(db, token_id, user.tenant_id):
        raise HTTPException(status_code=404, detail="Token not found")
    return {"ok": True}
