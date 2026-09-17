"""Scoped bearer tokens for MCP tool API."""
from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session

from app.models.mcp_tool_token import McpToolToken

TOKEN_PREFIX = "mcp_"


def _hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def create_mcp_tool_token(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    chat_project_id: uuid.UUID | None,
    name: str,
    allowed_tools: list[str],
    created_by_user_id: uuid.UUID | None = None,
    expires_days: int | None = 365,
) -> tuple[str, McpToolToken]:
    """Returns (raw_token_once, db_row). Raw token is shown only at creation."""
    raw = TOKEN_PREFIX + secrets.token_urlsafe(32)
    prefix = raw[:12]
    row = McpToolToken(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        chat_project_id=chat_project_id,
        name=name.strip()[:120],
        token_prefix=prefix,
        token_hash=_hash_token(raw),
        allowed_tools=allowed_tools,
        created_by_user_id=created_by_user_id,
        expires_at=(
            datetime.utcnow() + timedelta(days=expires_days) if expires_days else None
        ),
        is_active=True,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return raw, row


def validate_mcp_tool_token(db: Session, raw_token: str) -> McpToolToken | None:
    token = (raw_token or "").strip()
    if not token.startswith(TOKEN_PREFIX) or len(token) < 20:
        return None
    prefix = token[:12]
    row = (
        db.query(McpToolToken)
        .filter(
            McpToolToken.token_prefix == prefix,
            McpToolToken.is_active.is_(True),
        )
        .first()
    )
    if not row:
        return None
    if row.token_hash != _hash_token(token):
        return None
    if row.expires_at and row.expires_at < datetime.utcnow():
        return None
    row.last_used_at = datetime.utcnow()
    db.add(row)
    db.commit()
    return row


def revoke_mcp_tool_token(db: Session, token_id: uuid.UUID, tenant_id: uuid.UUID) -> bool:
    row = (
        db.query(McpToolToken)
        .filter(McpToolToken.id == token_id, McpToolToken.tenant_id == tenant_id)
        .first()
    )
    if not row:
        return False
    row.is_active = False
    db.add(row)
    db.commit()
    return True


def list_mcp_tool_tokens(db: Session, tenant_id: uuid.UUID) -> list[dict[str, Any]]:
    rows = (
        db.query(McpToolToken)
        .filter(McpToolToken.tenant_id == tenant_id)
        .order_by(McpToolToken.created_at.desc())
        .all()
    )
    return [
        {
            "id": str(r.id),
            "name": r.name,
            "token_prefix": r.token_prefix,
            "chat_project_id": str(r.chat_project_id) if r.chat_project_id else None,
            "allowed_tools": r.allowed_tools or [],
            "expires_at": r.expires_at.isoformat() if r.expires_at else None,
            "last_used_at": r.last_used_at.isoformat() if r.last_used_at else None,
            "is_active": r.is_active,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]
