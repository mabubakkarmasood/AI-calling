"""Short-message follow-ups tied to the last shown products (price, photo, size).

Trigger words and reply wording come from locale packs, so a store replying in
Roman Urdu and a store replying in English use the same code path.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Literal

from app.services.chat_locale_packs import (
    DEFAULT_LOCALE,
    available_locales,
    get_pack,
    normalize_locale,
    render,
)

FollowUpKind = Literal["price", "photo", "size", "language", "order"]

# A bare number after products were shown means "in this size". Anything with a
# describing word next to it ("cotton 36") is a fresh search, not a follow-up -
# the follow-up path re-shows the last products and cannot filter by size.
_SIZE_ONLY_RE = re.compile(r"^(?:size\s+)?(\d{2})(?:\s*size)?[\s!.?]*$", re.I)


@dataclass
class FollowUpResult:
    kind: FollowUpKind
    text: str
    products: list[dict[str, Any]]
    reply_mode: str = "shop"


def _words_pattern(words: tuple[str, ...]) -> str:
    return "|".join(re.escape(w).replace(r"\ ", r"\s+") for w in sorted(set(words), key=len, reverse=True))


@lru_cache(maxsize=1)
def _trigger_res() -> tuple[re.Pattern, re.Pattern]:
    """Whole-message price/photo matchers built from every locale pack.

    Recognition is deliberately permissive: an English-speaking store loses
    nothing by understanding "qeemat", and a customer may well use a language
    the store has not configured. It is the *reply* that follows the store's
    language, not the recognition.
    """
    price: tuple[str, ...] = ()
    photo: tuple[str, ...] = ()
    for pack in available_locales():
        price += pack.price_words
        photo += pack.photo_words
    return (
        re.compile(rf"^(?:{_words_pattern(price)})(?:\s+please)?[\s!.?]*$", re.I),
        re.compile(rf"^(?:{_words_pattern(photo)})(?:\s+(?:please|send))?[\s!.?]*$", re.I),
    )


@lru_cache(maxsize=1)
def _language_request_res() -> tuple[tuple[str, re.Pattern], ...]:
    """Matchers for "reply in <language>", one per known locale."""
    out = []
    for pack in available_locales():
        if not pack.request_words:
            continue
        out.append(
            (pack.code, re.compile(rf"\b(?:{_words_pattern(pack.request_words)})\b", re.I))
        )
    return tuple(out)


@lru_cache(maxsize=1)
def _order_res() -> tuple[re.Pattern, re.Pattern]:
    """Matchers for "I'll take it" words and for words pointing at a shown product."""
    order: tuple[str, ...] = ()
    pointing: tuple[str, ...] = ()
    for pack in available_locales():
        order += pack.order_words
        pointing += pack.demonstrative_words
    return (
        re.compile(rf"\b(?:{_words_pattern(order)})\b", re.I),
        re.compile(rf"\b(?:{_words_pattern(pointing)})\b", re.I),
    )


@lru_cache(maxsize=1)
def _order_tokens() -> frozenset[str]:
    """Every single word that appears in an order phrase, across locales."""
    tokens: set[str] = set()
    for pack in available_locales():
        for phrase in pack.order_words:
            tokens.update(re.findall(r"[a-z]+", phrase.lower()))
    return frozenset(tokens)


# Words that carry no meaning of their own in a checkout message.
_ORDER_FILLER = frozenset({
    "i", "im", "id", "ill", "we", "please", "pls", "plz", "now", "to", "the",
    "a", "an", "my", "for", "me", "do", "you", "can", "could", "would", "how",
    "ok", "okay", "yes", "sure", "and", "hai", "hain", "ho", "karna", "karo",
    "mujhe", "mujy", "main", "ji", "bhi",
})


def _is_order_intent(message: str) -> bool:
    """True when the customer is asking to buy something already on screen.

    An order word alone is not enough: "I want a nighty" is a search, while
    "I want this" is a checkout. A variant in the message ("this in red") is
    also a search, because the customer is still narrowing down.
    """
    text = (message or "").strip()
    if not text:
        return False
    order_re, pointing_re = _order_res()
    if not order_re.search(text):
        return False

    from app.services.catalog_search_router import SEARCH_MODE_GEMMA, classify_search_mode
    from app.services.chat_orchestrator.intent_router import has_support_signal

    # "where is my order" contains an order word but is a support question.
    if has_support_signal(text):
        return False
    if classify_search_mode(text) == SEARCH_MODE_GEMMA:
        return False
    if pointing_re.search(text):
        return True
    # Bare intent: "order", "buy now", "kharidna hai" - nothing else in the message.
    order_tokens = _order_tokens()
    substantive = [
        w for w in re.findall(r"[a-z]+", text.lower()) if w not in _ORDER_FILLER
    ]
    return bool(substantive) and all(w in order_tokens for w in substantive)


def detect_language_preference(message: str) -> str | None:
    """The locale a customer is explicitly asking to be answered in."""
    text = (message or "").strip()
    if not text:
        return None
    for code, pattern in _language_request_res():
        if code != DEFAULT_LOCALE and pattern.search(text):
            return code
    return None


def classify_follow_up(message: str) -> FollowUpKind | None:
    text = (message or "").strip()
    if not text:
        return None
    if len(text.split()) <= 4 and detect_language_preference(text):
        return "language"
    price_re, photo_re = _trigger_res()
    if price_re.match(text):
        return "price"
    if photo_re.match(text):
        return "photo"
    if _SIZE_ONLY_RE.match(text):
        return "size"
    if _is_order_intent(text):
        return "order"
    return None


def _default_currency(tenant: Any = None) -> str:
    from app.services.store_locale import store_currency

    return store_currency(tenant)


def _format_price_line(product: dict[str, Any], tenant: Any = None) -> str:
    name = str(product.get("name") or "Product")
    currency = str(product.get("currency") or _default_currency(tenant)).upper()
    price = (
        product.get("discount_price")
        if product.get("discount_price") is not None
        else product.get("price")
    )
    if price is None:
        return f"• {name}"
    if product.get("discount_price") is not None and product.get("price") is not None:
        return f"• {name}: {currency} {product['discount_price']} (was {currency} {product['price']})"
    return f"• {name}: {currency} {price}"


def build_follow_up_reply(
    kind: FollowUpKind,
    products: list[dict[str, Any]],
    *,
    preferred_language: str | None = None,
    size_hint: str | None = None,
    tenant: Any = None,
) -> FollowUpResult:
    locale = normalize_locale(preferred_language)
    items = products[:5]

    if kind == "language":
        return FollowUpResult(
            kind=kind,
            text=render(locale, "language_switch"),
            products=[],
            reply_mode="chat",
        )

    if not items:
        return FollowUpResult(
            kind=kind, text=render(locale, "no_product"), products=[], reply_mode="chat"
        )

    if kind == "price":
        lines = [_format_price_line(p, tenant) for p in items]
        text = render(locale, "price_intro") + "\n" + "\n".join(lines)
        return FollowUpResult(kind=kind, text=text, products=items, reply_mode="shop")

    if kind == "photo":
        return FollowUpResult(
            kind=kind, text=render(locale, "photo_intro"), products=items, reply_mode="shop"
        )

    if kind == "size":
        names = ", ".join(str(p.get("name") or "Product") for p in items[:3])
        text = render(locale, "size_intro", size=size_hint or "", names=names)
        return FollowUpResult(kind=kind, text=text, products=items, reply_mode="shop")

    return FollowUpResult(
        kind=kind, text=render(locale, "fallback"), products=[], reply_mode="chat"
    )


def select_ordered_product(
    message: str,
    products: list[dict[str, Any]],
    *,
    previously_selected_id: str = "",
) -> dict[str, Any] | None:
    """Which of the shown products a checkout message points at, if any.

    Returns None when the customer has not narrowed it down, so the caller can
    ask instead of guessing.
    """
    if not products:
        return None
    if len(products) == 1:
        return products[0]

    tokens = {
        t for t in re.findall(r"[a-z0-9]+", (message or "").lower()) if len(t) > 2
    }
    best: dict[str, Any] | None = None
    best_score = 0
    for product in products:
        name_tokens = {
            t
            for t in re.findall(r"[a-z0-9]+", str(product.get("name") or "").lower())
            if len(t) > 2
        }
        score = len(tokens & name_tokens)
        if score > best_score:
            best, best_score = product, score
    if best is not None:
        return best

    pid = str(previously_selected_id or "").strip()
    if pid:
        for product in products:
            if str(product.get("id") or "") == pid:
                return product
    return None


def build_order_reply(
    products: list[dict[str, Any]],
    *,
    selected: dict[str, Any] | None = None,
    preferred_language: str | None = None,
    tenant: Any = None,
) -> FollowUpResult:
    """Turn "I'll take this one" into a checkout link for a specific product."""
    del tenant
    locale = normalize_locale(preferred_language)
    items = products[:5]
    if not items:
        return FollowUpResult(
            kind="order",
            text=render(locale, "order_no_product"),
            products=[],
            reply_mode="chat",
        )
    if selected is None:
        names = ", ".join(str(p.get("name") or "Product") for p in items[:3])
        return FollowUpResult(
            kind="order",
            text=render(locale, "order_choose", names=names),
            products=items,
            reply_mode="shop",
        )

    name = str(selected.get("name") or "Product")
    url = str(selected.get("checkout_url") or "").strip()
    text = (
        render(locale, "order_link", name=name, url=url)
        if url
        else render(locale, "order_no_link", name=name)
    )
    return FollowUpResult(kind="order", text=text, products=[selected], reply_mode="order")


def parse_size_hint(message: str) -> str | None:
    m = _SIZE_ONLY_RE.match((message or "").strip())
    return m.group(1) if m else None
