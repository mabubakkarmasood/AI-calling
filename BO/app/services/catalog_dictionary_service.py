"""Per-catalog search dictionary: sell keywords and except niches."""
from __future__ import annotations

import json
import logging
import re
from copy import deepcopy
from typing import Any
from uuid import UUID

logger = logging.getLogger(__name__)

_DEFAULT: dict[str, Any] = {
    "sell_keywords": [],
    "except_keywords": [],
}

_cache: dict[str, dict[str, Any]] = {}


def _load_file(path) -> dict[str, Any]:
    if not path or not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception as exc:
        logger.warning("Failed to load catalog dictionary %s: %s", path, exc)
        return {}


def _normalize_keyword_list(raw: Any) -> list[str]:
    """Comma/newline separated catalog keywords. Legacy dict mappings are flattened."""
    items: list[str] = []
    if isinstance(raw, list):
        for val in raw:
            text = str(val).strip()
            if text:
                items.append(text)
    elif isinstance(raw, dict):
        for key, vals in raw.items():
            term = str(key).strip()
            if term:
                items.append(term)
            if isinstance(vals, list):
                items.extend(str(v).strip() for v in vals if str(v).strip())
            elif vals and str(vals).strip():
                items.append(str(vals).strip())
    elif isinstance(raw, str):
        items.extend(p.strip() for p in re.split(r"[,;\n]+", raw) if p.strip())
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        key = item.casefold()
        if key not in seen:
            seen.add(key)
            out.append(item)
    return out


def _normalize_except_keywords(raw: Any) -> list[str]:
    if isinstance(raw, list):
        items = [str(v).strip().lower() for v in raw if str(v).strip()]
    elif isinstance(raw, dict):
        items = [str(k).strip().lower() for k in raw.keys() if str(k).strip()]
    elif isinstance(raw, str):
        items = [p.strip().lower() for p in re.split(r"[,;\n]+", raw) if p.strip()]
    else:
        items = []
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def normalize_dictionary(data: dict[str, Any] | None) -> dict[str, Any]:
    src = data or {}
    sell = _normalize_keyword_list(src.get("sell_keywords"))
    # Legacy phrase_rewrites are merged into sell keywords.
    for term in _normalize_keyword_list(src.get("phrase_rewrites")):
        if term.casefold() not in {s.casefold() for s in sell}:
            sell.append(term)
    return {
        "sell_keywords": sell,
        "except_keywords": _normalize_except_keywords(src.get("except_keywords")),
    }


def get_catalog_dictionary(catalog_id: UUID | str | None) -> dict[str, Any]:
    if not catalog_id:
        return deepcopy(_DEFAULT)
    key = str(catalog_id)
    if key in _cache:
        return deepcopy(_cache[key])

    from app.services.catalog_dictionary_storage import dictionary_project_file

    loaded = _load_file(dictionary_project_file(UUID(key)))
    merged = normalize_dictionary({**_DEFAULT, **loaded})
    _cache[key] = merged
    return deepcopy(merged)


def invalidate_dictionary_cache(catalog_id: UUID | str | None = None) -> None:
    if catalog_id is None:
        _cache.clear()
        return
    _cache.pop(str(catalog_id), None)


def save_catalog_dictionary(catalog_id: UUID, data: dict[str, Any]) -> dict[str, Any]:
    from app.services.catalog_dictionary_storage import write_dictionary_file

    normalized = normalize_dictionary(data)
    write_dictionary_file(
        catalog_id,
        json.dumps(normalized, ensure_ascii=True, indent=2),
    )
    _cache[str(catalog_id)] = normalized
    return deepcopy(normalized)


def _term_in_message(term: str, message_lower: str) -> bool:
    tl = (term or "").strip().lower()
    if not tl or not message_lower:
        return False
    if " " in tl:
        return tl in message_lower
    return bool(re.search(rf"(?<![a-z0-9]){re.escape(tl)}(?![a-z0-9])", message_lower))


def dictionary_vocabulary(catalog_id: UUID | str | None) -> set[str]:
    """All sell-side terms from the dictionary."""
    data = get_catalog_dictionary(catalog_id)
    vocab: set[str] = set()
    for term in data.get("sell_keywords") or []:
        text = str(term).strip().lower()
        if not text:
            continue
        vocab.add(text)
        for word in re.findall(r"[a-z0-9]{3,}", text):
            vocab.add(word)
    return vocab


def expand_message_for_catalog_search(message: str, catalog_id: UUID | str | None) -> str:
    """Append related catalog dictionary terms when the shopper uses a known sell word/phrase."""
    text = (message or "").strip()
    if not text or not catalog_id:
        return text
    data = get_catalog_dictionary(catalog_id)
    lower = text.lower()
    sell_list = list(data.get("sell_keywords") or [])

    extras: list[str] = []
    matched = any(_term_in_message(kw, lower) for kw in sell_list)
    if matched:
        for kw in sell_list:
            if not _term_in_message(kw, lower):
                extras.append(kw)
    if extras:
        return f"{text} {' '.join(extras)}".strip()
    return text


def match_except_niche(message: str, catalog_id: UUID | str | None) -> str | None:
    """Return the except niche phrase if the customer asked for something we do not sell."""
    text = (message or "").strip().lower()
    if not text or not catalog_id:
        return None
    except_list = get_catalog_dictionary(catalog_id).get("except_keywords") or []
    if not except_list:
        return None
    for niche in sorted(except_list, key=len, reverse=True):
        if niche and niche in text:
            return niche
    return None


def format_dictionary_for_llm(catalog_id: UUID | str | None) -> str:
    data = get_catalog_dictionary(catalog_id)
    lines: list[str] = []
    sell = data.get("sell_keywords") or []
    excepts = data.get("except_keywords") or []
    if sell:
        lines.append(
            "Store sell keywords (what this store sells; comma-separated): "
            + ", ".join(sell[:40])
        )
    if excepts:
        lines.append(
            "Niches this store does NOT sell (do not search catalog; tell customer politely): "
            + ", ".join(excepts[:30])
        )
    return "\n".join(lines)
