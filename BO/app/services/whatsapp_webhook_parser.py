"""Pure WhatsApp webhook payload parsing (no DB/service imports)."""
from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


def _extract_message_body(msg: dict[str, Any]) -> str:
    msg_type = msg.get("type") or ""
    if msg_type == "text":
        return ((msg.get("text") or {}).get("body") or "").strip()
    if msg_type == "interactive":
        inter = msg.get("interactive") or {}
        if inter.get("type") == "button_reply":
            return ((inter.get("button_reply") or {}).get("title") or "").strip()
        if inter.get("type") == "list_reply":
            return ((inter.get("list_reply") or {}).get("title") or "").strip()
    if msg_type == "button":
        return ((msg.get("button") or {}).get("text") or "").strip()
    if msg_type == "image":
        return ((msg.get("image") or {}).get("caption") or "").strip()
    return ""


def _extract_media_id(msg: dict[str, Any]) -> str:
    msg_type = msg.get("type") or ""
    if msg_type == "image":
        return str((msg.get("image") or {}).get("id") or "")
    if msg_type == "audio":
        return str((msg.get("audio") or {}).get("id") or "")
    return ""


def extract_inbound_messages(payload: dict[str, Any]) -> list[dict[str, str]]:
    """Parse Meta webhook into inbound message dicts (text, image, audio)."""
    out: list[dict[str, str]] = []
    if payload.get("object") != "whatsapp_business_account":
        return out
    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            value = change.get("value") or {}
            meta = value.get("metadata") or {}
            phone_number_id = str(meta.get("phone_number_id") or "")
            for msg in value.get("messages") or []:
                sender = str(msg.get("from") or "")
                msg_type = str(msg.get("type") or "")
                if not phone_number_id or not sender:
                    continue
                if msg_type in ("text", "interactive", "button", "image", "audio"):
                    out.append(
                        {
                            "phone_number_id": phone_number_id,
                            "from": sender,
                            "body": _extract_message_body(msg),
                            "message_id": str(msg.get("id") or ""),
                            "media_type": msg_type if msg_type in ("image", "audio") else "text",
                            "media_id": _extract_media_id(msg),
                        }
                    )
                else:
                    logger.info(
                        "WhatsApp inbound skipped unsupported message type=%s id=%s",
                        msg_type,
                        msg.get("id"),
                    )
    return out


def extract_inbound_text_messages(payload: dict[str, Any]) -> list[dict[str, str]]:
    """Backward-compatible wrapper - text-only entries."""
    return [m for m in extract_inbound_messages(payload) if m.get("media_type") == "text" and m.get("body")]
