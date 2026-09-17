"""Resolve LLM models for live chat (analyze vs reply)."""
from __future__ import annotations

from uuid import UUID

from app.config import get_settings

DEFAULT_ANALYZE_MODEL = "gpt-4.1"
DEFAULT_REPLY_MODEL = "gpt-4.1"


def resolve_analyze_model(project_id: UUID | None) -> str:
    settings = get_settings()
    configured = (getattr(settings, "CHAT_ANALYZE_MODEL", None) or "").strip()
    if configured:
        return configured
    return DEFAULT_ANALYZE_MODEL


def resolve_reply_model(project_id: UUID | None) -> str:
    settings = get_settings()
    configured = (getattr(settings, "CHAT_REPLY_MODEL", None) or "").strip()
    if configured:
        return configured
    return DEFAULT_REPLY_MODEL
