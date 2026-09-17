"""Per-language wording and trigger words for short follow-up messages.

A shopper who types just "price" or "qeemat" is asking the same thing, and the
bot should answer in the store's language. Both halves - which words trigger a
follow-up, and what the reply reads like - live here per locale instead of being
compiled into the service for every tenant.

Add a language by adding a pack. Nothing else needs to change.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache

DEFAULT_LOCALE = "en"


@dataclass(frozen=True)
class LocalePack:
    code: str
    label: str
    # Short name used when tagging training examples.
    tag: str = ""
    # Extra trigger words on top of the English ones, per follow-up kind.
    price_words: tuple[str, ...] = ()
    photo_words: tuple[str, ...] = ()
    # Words that mean "I'll take it" and words that point at an already shown
    # product ("this one", "yeh wala"). Together they mark a checkout request.
    order_words: tuple[str, ...] = ()
    demonstrative_words: tuple[str, ...] = ()
    # Words a customer uses to ask for this language ("urdu mein", "en español").
    request_words: tuple[str, ...] = ()
    # Everyday words that identify the language when nobody named it, plus any
    # script range it is written in.
    markers: tuple[str, ...] = ()
    script_ranges: tuple[str, ...] = ()
    templates: dict[str, str] = field(default_factory=dict)


_EN = LocalePack(
    code="en",
    label="English",
    tag="english",
    price_words=("price", "pricing", "cost", "rate", "rates", "amount", "how much"),
    photo_words=("pic", "pics", "picture", "pictures", "photo", "photos", "image", "images"),
    order_words=(
        "order", "buy", "purchase", "checkout", "check out", "want", "take",
        "book", "place order", "place an order",
    ),
    demonstrative_words=("this", "that", "these", "those", "it", "one"),
    request_words=("english",),
    templates={
        "language_switch": "Sure - I'll reply in English. What are you looking for?",
        "no_product": "Tell me which product you mean and I'll send price or photos.",
        "price_intro": "Here are the prices for the products I just showed:",
        "photo_intro": "Here are the product photos - see the cards below.",
        "size_intro": "For size {size}, here are options: {names}. See cards below.",
        "order_link": "Great choice! You can order {name} here: {url}",
        "order_no_link": (
            "Great choice! Tap Buy now on the {name} card below to place your order."
        ),
        "order_choose": "Which one would you like to order? {names}",
        "order_no_product": "Which product would you like to order?",
        "fallback": "How can I help?",
    },
)

_UR_ROMAN = LocalePack(
    code="ur_roman",
    label="Roman Urdu",
    tag="urdu",
    price_words=("kitne", "kitna", "qeemat", "qimat"),
    photo_words=("tasveer", "tasveeren", "photo bhejo", "pic bhejo", "dikhao", "dikha do"),
    order_words=(
        "kharidna", "kharidoon", "kharid", "lena", "le lo", "lelo", "mangwana",
        "mangwao", "order karna", "chahiye", "chaye",
    ),
    demonstrative_words=("ye", "yeh", "yehi", "isko", "is", "wo", "woh", "wala", "wali"),
    request_words=("urdu", "urdu mein", "urdu me", "roman urdu"),
    markers=("mujy", "mujhe", "chaye", "chahiye", "bhejo", "kitne", "qeemat", "tasveer", "baro"),
    script_ranges=(r"\u0600-\u06FF",),
    templates={
        "language_switch": "Ji bilkul! Ab se Roman Urdu mein baat karte hain. Bataiye kya chahiye?",
        "no_product": "Pehle koi product select karein — phir price ya photo bhej dete hain.",
        "price_intro": "Abhi jo products dikhaye thay, un ki price yeh hai:",
        "photo_intro": "Yeh rahe product photos - neeche cards check karein.",
        "size_intro": "Size {size} ke liye yeh options hain: {names}. Neeche cards dekhein.",
        "order_link": "Bohat khoob! {name} yahan se order karein: {url}",
        "order_no_link": "Bohat khoob! Neeche {name} card par Buy now dabayein.",
        "order_choose": "Kaunsa order karna hai? {names}",
        "order_no_product": "Kaunsa product order karna hai?",
        "fallback": "Main kya madad kar sakta hoon?",
    },
)

_PACKS: dict[str, LocalePack] = {pack.code: pack for pack in (_EN, _UR_ROMAN)}

# Names people actually type into a settings field.
_ALIASES = {
    "": DEFAULT_LOCALE,
    "urdu": "ur_roman",
    "roman urdu": "ur_roman",
    "roman_urdu": "ur_roman",
    "ur": "ur_roman",
    "english": "en",
    "eng": "en",
}


def normalize_locale(code: str | None) -> str:
    key = str(code or "").strip().lower().replace("-", "_")
    key = _ALIASES.get(key, key)
    return key if key in _PACKS else DEFAULT_LOCALE


def get_pack(code: str | None) -> LocalePack:
    return _PACKS[normalize_locale(code)]


def available_locales() -> list[LocalePack]:
    return list(_PACKS.values())


def label_for(code: str | None) -> str:
    """Human-readable language name.

    A store may configure a language we have no pack for; that still works for
    prompting the model, it just gets no canned follow-up wording.
    """
    raw = str(code or "").strip()
    key = raw.lower().replace("-", "_")
    resolved = _ALIASES.get(key, key)
    pack = _PACKS.get(resolved)
    return pack.label if pack else raw


@lru_cache(maxsize=32)
def _marker_re(code: str) -> re.Pattern | None:
    pack = _PACKS[code]
    parts = [rf"[{r}]" for r in pack.script_ranges]
    parts += [rf"\b{re.escape(w)}\b" for w in pack.markers]
    return re.compile("|".join(parts), re.I) if parts else None


def detect_message_locale(message: str) -> str | None:
    """Which language a message is written in, when the customer never said."""
    text = (message or "").strip()
    if not text:
        return None
    for code in _PACKS:
        pattern = _marker_re(code)
        if pattern and pattern.search(text):
            return code
    return None


def render(code: str | None, key: str, **kwargs) -> str:
    """Template for this locale, falling back to English for any gap."""
    pack = get_pack(code)
    template = pack.templates.get(key) or _EN.templates.get(key) or ""
    try:
        return template.format(**kwargs) if kwargs else template
    except (KeyError, IndexError):
        return template
