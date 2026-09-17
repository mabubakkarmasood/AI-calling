"""Persist shopping session memory on chat conversations."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.chat_conversation import ChatConversation

ROTATION_MESSAGE_WINDOW = 5
_PAGED_IDS_MAX = 500


def _selected_product_from_raw(raw: Any) -> dict[str, str]:
    if not isinstance(raw, dict) or not raw.get("id"):
        return {}
    return {"id": str(raw.get("id")), "name": str(raw.get("name") or "Product")}


@dataclass
class ShoppingContext:
    customer_message_count: int = 0
    last_search: dict[str, Any] = field(default_factory=dict)
    last_shown_products: list[dict[str, str]] = field(default_factory=list)
    shown_product_ids: list[dict[str, Any]] = field(default_factory=list)
    paged_search_key: str = ""
    paged_shown_ids: list[str] = field(default_factory=list)
    last_reply_mode: str = ""
    # The product the customer said they want, kept so "yes, order it" and any
    # later question ("is it cotton?") still know what "it" is.
    selected_product: dict[str, str] = field(default_factory=dict)
    preferred_language: str = ""  # "urdu" | "en" | ""
    hot_lead: bool = False
    hot_lead_score: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        out = {
            "customer_message_count": self.customer_message_count,
            "last_search": self.last_search,
            "last_shown_products": self.last_shown_products,
            "shown_product_ids": self.shown_product_ids,
            "paged_search_key": self.paged_search_key,
            "paged_shown_ids": self.paged_shown_ids,
            "last_reply_mode": self.last_reply_mode,
            "selected_product": self.selected_product,
            "preferred_language": self.preferred_language,
        }
        if self.hot_lead:
            out["hot_lead"] = True
            out["hot_lead_score"] = self.hot_lead_score
        return out

    @classmethod
    def from_dict(cls, raw: dict[str, Any] | None) -> ShoppingContext:
        if not raw or not isinstance(raw, dict):
            return cls()
        return cls(
            customer_message_count=int(raw.get("customer_message_count") or 0),
            last_search=dict(raw.get("last_search") or {}),
            last_shown_products=[
                {"id": str(p.get("id")), "name": str(p.get("name") or "Product")}
                for p in (raw.get("last_shown_products") or [])
                if isinstance(p, dict) and p.get("id")
            ],
            shown_product_ids=[
                {
                    "id": str(entry.get("id")),
                    "at_customer_message_index": int(entry.get("at_customer_message_index") or 0),
                }
                for entry in (raw.get("shown_product_ids") or [])
                if isinstance(entry, dict) and entry.get("id")
            ],
            paged_search_key=str(raw.get("paged_search_key") or ""),
            paged_shown_ids=[
                str(pid).strip()
                for pid in (raw.get("paged_shown_ids") or [])
                if str(pid).strip()
            ][:_PAGED_IDS_MAX],
            last_reply_mode=str(raw.get("last_reply_mode") or ""),
            selected_product=_selected_product_from_raw(raw.get("selected_product")),
            preferred_language=str(raw.get("preferred_language") or ""),
            hot_lead=bool(raw.get("hot_lead")),
            hot_lead_score=float(raw.get("hot_lead_score") or 0.0),
        )


def load_shopping_context(conversation: ChatConversation | None) -> ShoppingContext:
    if not conversation:
        return ShoppingContext()
    raw = getattr(conversation, "shopping_context", None)
    return ShoppingContext.from_dict(raw if isinstance(raw, dict) else None)


def save_shopping_context(
    db: Session,
    conversation: ChatConversation,
    ctx: ShoppingContext,
) -> None:
    conversation.shopping_context = ctx.to_dict()
    db.add(conversation)
    db.commit()


def increment_customer_message(ctx: ShoppingContext) -> ShoppingContext:
    ctx.customer_message_count += 1
    return ctx


def all_shown_product_ids(ctx: ShoppingContext) -> set[str]:
    """Every product id ever shown in this conversation (legacy / broad exclude)."""
    excluded: set[str] = set()
    for entry in ctx.shown_product_ids:
        pid = str(entry.get("id") or "").strip()
        if pid:
            excluded.add(pid)
    return excluded


def last_reply_product_ids(ctx: ShoppingContext) -> set[str]:
    """Product ids from the immediately previous reply (for show-more rotation)."""
    if ctx.last_shown_products:
        return {
            str(p.get("id") or "").strip()
            for p in ctx.last_shown_products
            if str(p.get("id") or "").strip()
        }
    if not ctx.shown_product_ids:
        return set()
    max_idx = max(
        int(entry.get("at_customer_message_index") or 0)
        for entry in ctx.shown_product_ids
    )
    if max_idx <= 0:
        return set()
    return {
        str(entry.get("id") or "").strip()
        for entry in ctx.shown_product_ids
        if int(entry.get("at_customer_message_index") or 0) == max_idx
        and str(entry.get("id") or "").strip()
    }


def rotation_exclude_ids(
    ctx: ShoppingContext,
    *,
    unless_refers_recent: bool = False,
    window: int = ROTATION_MESSAGE_WINDOW,
) -> set[str]:
    if unless_refers_recent:
        return set()
    cutoff = max(1, ctx.customer_message_count - window + 1)
    excluded: set[str] = set()
    for entry in ctx.shown_product_ids:
        idx = int(entry.get("at_customer_message_index") or 0)
        if idx >= cutoff:
            pid = str(entry.get("id") or "").strip()
            if pid:
                excluded.add(pid)
    return excluded


def paging_search_key(
    *,
    terms: list[str] | None = None,
    color: str = "",
    size: str = "",
    cup: str = "",
    category: str = "",
    intent: str = "",
) -> str:
    """Stable id for one catalog search so paging can skip already-shown SKUs."""
    norm = " ".join(
        sorted({str(t).strip().lower() for t in (terms or []) if str(t).strip()})
    )
    return "|".join(
        [
            norm,
            (color or "").strip().lower(),
            (size or "").strip().lower(),
            (cup or "").strip().lower(),
            (category or "").strip().lower(),
            (intent or "").strip().lower()[:80],
        ]
    )


def paging_exclude_ids(
    ctx: ShoppingContext,
    search_key: str,
    *,
    refers_recent: bool = False,
) -> set[str]:
    """Ids already shown for this search. Empty on a new search or 'this one' follow-up."""
    if refers_recent or not search_key:
        return set()
    if ctx.paged_search_key != search_key:
        return set()
    return {str(pid).strip() for pid in ctx.paged_shown_ids if str(pid).strip()}


def update_after_reply(
    ctx: ShoppingContext,
    *,
    analysis_dict: dict[str, Any] | None = None,
    shown_products: list[dict[str, Any]] | None = None,
    reply_mode: str = "",
    search_key: str | None = None,
    paging_cycled: bool = False,
    selected_product: dict[str, Any] | None = None,
) -> ShoppingContext:
    if reply_mode:
        ctx.last_reply_mode = reply_mode
    if selected_product is not None:
        ctx.selected_product = _selected_product_from_raw(selected_product)
    if reply_mode == "policy":
        ctx.last_search = {}
    elif analysis_dict:
        ctx.last_search = analysis_dict
    products = shown_products or []
    if products:
        ctx.last_shown_products = [
            {"id": str(p.get("id")), "name": str(p.get("name") or "Product")}
            for p in products
            if p.get("id")
        ][:10]
        for p in products:
            pid = str(p.get("id") or "").strip()
            if not pid:
                continue
            ctx.shown_product_ids.append(
                {
                    "id": pid,
                    "at_customer_message_index": ctx.customer_message_count,
                }
            )
        if len(ctx.shown_product_ids) > 50:
            ctx.shown_product_ids = ctx.shown_product_ids[-50:]
        if search_key is not None:
            if paging_cycled or ctx.paged_search_key != search_key:
                ctx.paged_search_key = search_key
                ctx.paged_shown_ids = []
            seen = set(ctx.paged_shown_ids)
            for p in products:
                pid = str(p.get("id") or "").strip()
                if pid and pid not in seen:
                    ctx.paged_shown_ids.append(pid)
                    seen.add(pid)
            if len(ctx.paged_shown_ids) > _PAGED_IDS_MAX:
                ctx.paged_shown_ids = ctx.paged_shown_ids[-_PAGED_IDS_MAX:]
    elif search_key is not None and (paging_cycled or ctx.paged_search_key != search_key):
        ctx.paged_search_key = search_key
        ctx.paged_shown_ids = []
    return ctx


def recent_products_from_context(ctx: ShoppingContext, *, limit: int = 5) -> list[dict[str, str]]:
    if ctx.last_shown_products:
        return ctx.last_shown_products[:limit]
    return []


def get_conversation(
    db: Session,
    conversation_id: UUID | None,
) -> ChatConversation | None:
    if not conversation_id:
        return None
    return db.query(ChatConversation).filter(ChatConversation.id == conversation_id).first()
