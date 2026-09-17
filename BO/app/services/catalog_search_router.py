"""Catalog search mode router: Alpha, Beta, Gemma.

Alpha  — customer names product word(s); deterministic match on catalog fields.
Beta   — customer describes intent/problem; LLM maps to catalog terms first.
Gemma  — query includes size, color, or numeric capacity; filter variants after Alpha/Beta recall.

Routing (first match wins):
  1. Intent / problem phrasing  -> Beta  (always run analyze LLM)
  2. Size / color / number       -> Gemma (deterministic + variant filters)
  3. Otherwise                   -> Alpha  (1–3 word product-name search)
"""
from __future__ import annotations

import re
from typing import Any

from app.services.catalog_query_plan import parse_variants_from_text

SEARCH_MODE_ALPHA = "alpha"
SEARCH_MODE_BETA = "beta"
SEARCH_MODE_GEMMA = "gemma"

_INTENT_RE = re.compile(
    r"\b(for her|for him|for my|gift|girlfriend|boyfriend|wife|husband|father|mother|"
    r"son|daughter|friend|something for|recommend|suggest|best for|good for)\b",
    re.I,
)
_PROBLEM_RE = re.compile(
    r"\b(gift|something\s+for|recommend|suggest|help\s+me|need\s+something|"
    r"looking\s+for\s+something|what\s+do\s+you\s+have\s+for|"
    r"do\s+you\s+have\s+anything|which\s+one|best\s+for|good\s+for|"
    r"what\s+should\s+i)\b",
    re.I,
)
_SYMPTOM_RE = re.compile(
    r"\b(dry|oily|acne|wrinkle|irritat|sensitive|damaged|frizzy|dull|cracked|"
    r"bleed|pain|hurt|itch|rash|burn|swollen|tired|stress)\b",
    re.I,
)
_SHOW_MORE_RE = re.compile(
    r"\b(show\s+more|more\s+options|different\s+options|other\s+options|"
    r"see\s+more|anything\s+else|other\s+choices|more\s+products)\b",
    re.I,
)
_NUMERIC_SIZE_RE = re.compile(
    r"\b(\d+\s*(?:ml|oz|g|kg|l|cm|mm|inch|inches|in)|"
    r"(?:2[8-9]|3[0-9]|4[0-8])[a-g]?)\b",
    re.I,
)
_QUESTION_OPENERS = frozenset({
    "do", "does", "did", "can", "could", "would", "should", "how", "what",
    "when", "where", "why", "who", "is", "are", "was", "will", "may",
})
_STOPWORDS = frozenset({
    "the", "a", "an", "and", "or", "for", "to", "in", "on", "at", "with",
    "me", "my", "i", "you", "we", "it", "is", "are", "do", "have", "any",
    "some", "please", "want", "need", "show", "get", "buy", "like",
})


def _content_words(message: str) -> list[str]:
    return [
        w
        for w in re.findall(r"[a-z0-9]+", (message or "").lower())
        if w not in _STOPWORDS and len(w) >= 2
    ]


def _has_variant_tokens(message: str) -> bool:
    text = (message or "").strip()
    if not text:
        return False
    color, size, cup = parse_variants_from_text(text)
    if color or size or cup:
        return True
    return bool(_NUMERIC_SIZE_RE.search(text))


def _is_intent_or_problem_query(message: str) -> bool:
    text = (message or "").strip()
    if not text:
        return False
    if _INTENT_RE.search(text) or _PROBLEM_RE.search(text):
        return True
    words = _content_words(text)
    # Symptom / need phrasing: "my lips are dry", "do you have something for dry lips"
    if _SYMPTOM_RE.search(text) and len(words) >= 3:
        return True
    if re.search(r"\bdo you have\b", text, re.I) and len(words) >= 4:
        return True
    if "?" in text and not _looks_like_bare_product_name(text):
        return True
    return False


def _looks_like_bare_product_name(message: str) -> bool:
    text = (message or "").strip()
    if not text or "?" in text:
        return False
    words = _content_words(text)
    if not words or len(words) > 5 or words[0] in _QUESTION_OPENERS:
        return False
    return True


def classify_search_mode(
    message: str,
    *,
    catalog_vocab: set[str] | None = None,
) -> str:
    """Return alpha, beta, or gemma for a shopping message."""
    text = (message or "").strip()
    if not text:
        return SEARCH_MODE_ALPHA

    # Beta: intent / problem / symptom — LLM must interpret before search.
    if _is_intent_or_problem_query(text):
        return SEARCH_MODE_BETA

    # Gemma: size, color, or numeric capacity in the query.
    if _has_variant_tokens(text):
        return SEARCH_MODE_GEMMA

    # Alpha: direct product word(s), 1–3 typical.
    return SEARCH_MODE_ALPHA


_SHOWCASE_WORDS = frozenset({
    "products", "product", "catalog", "catalogue", "shop", "menu", "inventory",
})


def _wants_product_showcase(message: str) -> bool:
    return (message or "").strip().lower() in _SHOWCASE_WORDS


def classify_search_mode_from_analysis(analysis: Any, message: str = "") -> str:
    """Derive alpha/beta/gemma from LLM analyze output (post-analyze routing)."""
    text = (message or "").strip()
    style = (getattr(analysis, "query_style", "") or "").strip().lower()
    intent = (getattr(analysis, "search_intent", "") or "").strip().lower()
    has_variant = bool(
        getattr(analysis, "variant_color", "")
        or getattr(analysis, "variant_size", "")
        or getattr(analysis, "variant_cup_size", "")
    )
    if has_variant or _has_variant_tokens(text):
        return SEARCH_MODE_GEMMA
    if style in ("problem", "browse"):
        return SEARCH_MODE_BETA
    if _is_intent_or_problem_query(text):
        return SEARCH_MODE_BETA
    if any(
        marker in intent
        for marker in ("gift", "recommend", "suggest", "problem", "symptom", " suitable as a gift")
    ):
        return SEARCH_MODE_BETA
    return SEARCH_MODE_ALPHA


def should_skip_analyze_llm(
    message: str,
    *,
    catalog_enabled: bool,
    search_mode: str,
    last_search: dict[str, Any] | None = None,
) -> bool:
    """Shopping queries always run analyze LLM; only non-catalog paths skip."""
    del message, search_mode, last_search
    return not catalog_enabled


def should_use_semantic_search(search_mode: str) -> bool:
    """Semantic embeddings only for Beta when deterministic recall may miss intent."""
    return search_mode == SEARCH_MODE_BETA


def apply_search_mode_to_analysis(analysis: Any, search_mode: str) -> None:
    """Tag analysis for downstream search + reply paths."""
    analysis.search_mode = search_mode
    if search_mode == SEARCH_MODE_BETA:
        if not (analysis.query_style or "").strip():
            analysis.query_style = "problem"
    elif search_mode == SEARCH_MODE_GEMMA:
        analysis.query_style = "product_name"
    else:
        analysis.query_style = "product_name"


def query_style_for_mode(search_mode: str) -> str:
    if search_mode == SEARCH_MODE_BETA:
        return "problem"
    if search_mode == SEARCH_MODE_GEMMA:
        return "variant"
    return "product_name"
