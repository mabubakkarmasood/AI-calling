"""Expand customer messages into catalog search terms (dictionary only)."""
from __future__ import annotations

import re
from uuid import UUID

from app.services.catalog_dictionary_service import (
    _term_in_message,
    get_catalog_dictionary,
)
from app.services.catalog_query_plan import expand_type_tokens, parse_variants_from_text


def _terms_from_phrase(text: str) -> list[str]:
    out: list[str] = []
    phrase = (text or "").strip().lower()
    if not phrase:
        return out
    if " " in phrase:
        out.append(phrase)
    for word in re.findall(r"[a-z0-9]{3,}", phrase):
        out.append(word)
    return out


def _message_terms(message: str) -> list[str]:
    text = (message or "").strip().lower()
    if not text:
        return []
    color, size, cup = parse_variants_from_text(text)
    skip = {color.lower(), size.lower(), cup.lower(), "size", "in"}
    skip.discard("")
    return [
        t
        for t in re.findall(r"[a-z0-9]+", text)
        if t not in skip and len(t) >= 2
    ]


def dictionary_search_terms(message: str, catalog_id: UUID | str | None) -> list[str]:
    """When the shopper uses a sell keyword, search all related sell-side terms."""
    text = (message or "").strip()
    if not text or not catalog_id:
        return []
    sell_list = list(get_catalog_dictionary(catalog_id).get("sell_keywords") or [])
    if not sell_list:
        return []
    lower = text.lower()
    if not any(_term_in_message(kw, lower) for kw in sell_list):
        return []
    terms: list[str] = []
    seen: set[str] = set()
    for kw in sell_list:
        for term in _terms_from_phrase(str(kw)):
            key = term.casefold()
            if key not in seen:
                seen.add(key)
                terms.append(term)
    return terms


def merge_search_terms(*term_lists: list[str]) -> list[str]:
    merged: list[str] = []
    seen: set[str] = set()
    for items in term_lists:
        for raw in items:
            term = str(raw).strip().lower()
            if not term or term in seen:
                continue
            seen.add(term)
            merged.append(term)
    return merged


def expand_product_search_terms(
    message: str,
    *,
    project_id: UUID | None = None,
    catalog_id: UUID | str | None = None,
    catalog_vocab: set[str] | None = None,
    base_terms: list[str] | None = None,
) -> list[str]:
    """Search term list: message tokens + catalog dictionary sell keywords."""
    del project_id  # dictionary-only expansion; kept for call-site compatibility
    text = (message or "").strip()
    msg_terms = _message_terms(text)
    dict_terms = dictionary_search_terms(text, catalog_id)
    merged = merge_search_terms(base_terms or [], msg_terms, dict_terms)
    expanded: list[str] = []
    seen: set[str] = set()
    for token in expand_type_tokens(merged, catalog_vocab):
        key = token.casefold()
        if key not in seen:
            seen.add(key)
            expanded.append(token)
    return expanded
