"""Product audience normalization and title-based inference."""
from __future__ import annotations

import re

VALID_AUDIENCES = frozenset({"men", "women", "unisex", "kids"})

_AUDIENCE_ALIASES: dict[str, str] = {
    "man": "men",
    "mens": "men",
    "men's": "men",
    "male": "men",
    "boy": "kids",
    "boys": "kids",
    "girl": "kids",
    "girls": "kids",
    "child": "kids",
    "children": "kids",
    "kid": "kids",
    "woman": "women",
    "womens": "women",
    "women's": "women",
    "female": "women",
    "lady": "women",
    "ladies": "women",
    "her": "women",
    "unisex": "unisex",
    "all": "unisex",
}


def normalize_audience(value: str | None) -> str | None:
    raw = (value or "").strip().lower()
    if not raw:
        return None
    if raw in VALID_AUDIENCES:
        return raw
    return _AUDIENCE_ALIASES.get(raw)


_MEN_TITLE_RE = re.compile(
    r"\b(for men|for him|men'?s|male|homme|pour homme|for male)\b",
    re.I,
)
_WOMEN_TITLE_RE = re.compile(
    r"\b(for women|for her|women'?s|female|pour femme|femme|for ladies|ladies|for woman)\b",
    re.I,
)
_UNISEX_TITLE_RE = re.compile(r"\b(unisex|for all genders)\b", re.I)
_KIDS_TITLE_RE = re.compile(
    r"\b(for children|for kids|for child|baby|infant|toddler|for boys|for girls)\b",
    re.I,
)


def derive_audience_from_text(name: str | None, description: str | None = None) -> str | None:
    blob = f"{name or ''} {description or ''}".strip()
    if not blob:
        return None
    if _KIDS_TITLE_RE.search(blob):
        return "kids"
    if _MEN_TITLE_RE.search(blob) and not _WOMEN_TITLE_RE.search(blob):
        return "men"
    if _WOMEN_TITLE_RE.search(blob) and not _MEN_TITLE_RE.search(blob):
        return "women"
    if _MEN_TITLE_RE.search(blob) and _WOMEN_TITLE_RE.search(blob):
        return "unisex"
    if _UNISEX_TITLE_RE.search(blob):
        return "unisex"
    return None


def resolve_product_audience(
    explicit: str | None,
    name: str | None,
    description: str | None = None,
) -> str | None:
    normalized = normalize_audience(explicit)
    if normalized:
        return normalized
    return derive_audience_from_text(name, description)


def wanted_audience_from_message(message: str, search_intent: str = "") -> str | None:
    blob = f"{message or ''} {search_intent or ''}".lower()
    if re.search(r"\b(for my father|for my dad|for him|for men|men'?s)\b", blob):
        return "men"
    if re.search(
        r"\b(for her|for women|for my wife|for my girlfriend|for my mother|for my mom|women'?s)\b",
        blob,
    ):
        return "women"
    if re.search(r"\b(for kids|for children|for baby)\b", blob):
        return "kids"
    return None


def default_exclude_terms_for_audience(audience: str | None) -> list[str]:
    if audience == "women":
        return ["men", "male", "homme", "for him", "mens", "boy", "children", "kids"]
    if audience == "men":
        return ["women", "female", "femme", "for her", "ladies", "girl", "children", "kids"]
    if audience == "kids":
        return ["men", "male", "homme", "for him"]
    return []
