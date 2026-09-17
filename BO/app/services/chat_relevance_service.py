"""Query-product relevance scoring for analytics (0-100%)."""
from __future__ import annotations

import re
from typing import Any

_STOPWORDS = frozenset({
    "a", "an", "the", "for", "and", "or", "to", "in", "on", "at", "is", "it", "i", "me", "my",
    "we", "you", "your", "need", "want", "show", "give", "get", "some", "any", "please", "hi",
    "hello", "more", "options", "general", "use", "different", "suitable", "gift", "girlfriend",
})

def _normalize_token(token: str) -> str:
    t = token.lower().strip()
    if len(t) > 4 and t.endswith("ies"):
        return t[:-3] + "y"
    if len(t) > 5 and t.endswith("es"):
        return t[:-2]
    if len(t) > 4 and t.endswith("s") and not t.endswith("ss"):
        return t[:-1]
    return t


def _tokens(text: str) -> list[str]:
    parts = re.findall(r"[a-z0-9]+", (text or "").lower())
    out: list[str] = []
    seen: set[str] = set()
    for p in parts:
        if len(p) < 2 or p in _STOPWORDS:
            continue
        norm = _normalize_token(p)
        for candidate in (p, norm):
            if candidate not in seen:
                seen.add(candidate)
                out.append(candidate)
    return out


def _token_in_corpus(token: str, corpus: str) -> bool:
    if token in corpus:
        return True
    if len(token) >= 4:
        for word in re.findall(r"[a-z0-9]+", corpus):
            if word.startswith(token) or token.startswith(word):
                if min(len(word), len(token)) >= 4:
                    return True
    return False


def _category_boost(q_tokens: list[str], category: str, product_name: str) -> float:
    cat = (category or "").strip().lower()
    if not cat:
        return 0.0
    cat_tokens = _tokens(cat)
    corpus = f"{cat} {product_name}".lower()
    hits = sum(
        1
        for token in q_tokens
        if token in cat_tokens or _token_in_corpus(token, corpus)
    )
    if hits:
        return min(20.0, 8.0 + hits * 4.0)
    return 0.0


def score_product_relevance(
    query: str,
    product_name: str,
    *,
    category: str = "",
    search_intent: str = "",
) -> float:
    """Return 0-100 how well a product matches the customer query."""
    q_tokens = _tokens(query)
    if search_intent:
        q_tokens = list(dict.fromkeys(q_tokens + _tokens(search_intent)))
    if not q_tokens:
        return 0.0

    name_lower = (product_name or "").lower()
    cat_lower = (category or "").lower()
    corpus = f"{name_lower} {cat_lower}"

    hits = sum(1 for t in q_tokens if _token_in_corpus(t, corpus))
    token_score = (hits / len(q_tokens)) * 55.0

    name_tokens = _tokens(product_name)
    q_corpus = " ".join(q_tokens)
    reverse_hits = sum(1 for t in name_tokens[:10] if _token_in_corpus(t, q_corpus))
    name_score = min(30.0, reverse_hits * 10.0)

    cat_boost = _category_boost(q_tokens, cat_lower, name_lower)
    score = token_score + name_score + cat_boost

    return min(100.0, max(0.0, round(score, 1)))


def score_products_for_event(
    customer_body: str,
    *,
    search_intent: str | None = None,
    keywords: list[str] | None = None,
    products: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    query_parts = [customer_body or ""]
    if search_intent:
        query_parts.append(search_intent)
    if keywords:
        query_parts.extend(keywords[:5])
    query = " ".join(p for p in query_parts if p).strip()

    if not products:
        return {"avg_pct": 0.0, "top_pct": 0.0, "product_scores": []}

    product_scores: list[dict[str, Any]] = []
    for p in products:
        if not isinstance(p, dict):
            continue
        name = str(p.get("name") or p.get("title") or "").strip()
        if not name:
            continue
        pct = score_product_relevance(
            query,
            name,
            category=str(p.get("category") or ""),
            search_intent=search_intent or "",
        )
        product_scores.append({"name": name, "relevance_pct": pct})

    if not product_scores:
        return {"avg_pct": 0.0, "top_pct": 0.0, "product_scores": []}

    values = [s["relevance_pct"] for s in product_scores]
    return {
        "avg_pct": round(sum(values) / len(values), 1),
        "top_pct": max(values),
        "product_scores": product_scores,
    }
