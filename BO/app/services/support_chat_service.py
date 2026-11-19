"""Shared AI support chat logic for embed widget and WhatsApp inbound."""
from __future__ import annotations

import copy
import json
import logging
import re
from dataclasses import dataclass, field
from typing import Any, Optional
from uuid import UUID

from sqlalchemy import and_, case, or_
from sqlalchemy.orm import Session

from app.models.chat_conversation import ChatConversation, ChatMessage
from app.models.chat_project import ChatProject
from app.models.product import Product
from app.models.product_project import ProductProject
from app.models.tenant import Tenant
from app.services.catalog_cache_service import expand_search_tokens, token_variants
from app.services.catalog_query_plan import (
    KNOWN_COLORS as _KNOWN_COLORS,
    cup_in_title,
    expand_type_tokens,
    parse_variants_from_text,
    size_in_title,
    type_tokens_equivalent,
)
from app.services.product_import import strip_html_text
from app.services.product_audience import (
    default_exclude_terms_for_audience,
    wanted_audience_from_message,
)

logger = logging.getLogger(__name__)

_GREETING_RE = re.compile(
    r"^(hi+|hello+|hey+|hiya|good\s+(morning|afternoon|evening))[\s!.?]*$",
    re.I,
)
_SMALLTALK_RE = re.compile(
    r"^(thanks?|thank\s+you|thx|ty|ok(?:ay)?|cool|great|nice|perfect|"
    r"got\s+it|sounds\s+good|awesome|cheers|bye|goodbye|see\s+you|"
    r"take\s+care|appreciate\s+it|much\s+appreciated|no\s+problem|"
    r"welcome|you\s+too|likewise|"
    r"how\s+are\s+you|how\s+r\s+u|what'?s\s+up|whats\s+up|sup)[\s!.?]*$",
    re.I,
)
_NUDGE_SMALLTALK_RE = re.compile(
    r"^(thanks?|thank\s+you|thx|ty|ok(?:ay)?|cool|great|nice|perfect|"
    r"got\s+it|sounds\s+good|awesome|cheers|appreciate\s+it|"
    r"much\s+appreciated|no\s+problem|welcome|you\s+too|likewise)[\s!.?]*$",
    re.I,
)
_FAREWELL_SMALLTALK_RE = re.compile(
    r"^(bye|goodbye|see\s+you|take\s+care)[\s!.?]*$",
    re.I,
)


@dataclass
class SupportChatReply:
    text: str
    products: list[dict[str, Any]] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    cache_hit: bool = False
    tokens_used: int = 0
    analysis_snapshot: dict[str, Any] | None = field(default=None, repr=False)
    reply_mode: str = "chat"
    live_agent_form_required: bool = False

    def __post_init__(self) -> None:
        if self.tokens_used == 0 and (self.input_tokens or self.output_tokens or self.cache_hit):
            from app.services.chat_token_service import CACHE_TOKEN_COST

            self.tokens_used = self.input_tokens + self.output_tokens + (
                CACHE_TOKEN_COST if self.cache_hit else 0
            )


@dataclass
class QueryAnalysis:
    """LLM step 1: what the customer needs."""
    search_docs: bool = False
    search_catalog: bool = False
    product_search_terms: list[str] = field(default_factory=list)
    docs_query: str = ""
    refers_recent_product: bool = False
    showcase_all_products: bool = False
    category_filter: str = ""
    price_min: float | None = None
    price_max: float | None = None
    variant_color: str = ""
    variant_size: str = ""
    variant_cup_size: str = ""
    search_intent: str = ""
    exclude_title_terms: list[str] = field(default_factory=list)
    alpha_search_terms: list[str] = field(default_factory=list)
    beta_search_terms: list[str] = field(default_factory=list)
    beta_match_mode: str = "any"
    beta_search_phrases: list[str] = field(default_factory=list)
    is_smalltalk: bool = False
    query_style: str = ""
    search_mode: str = ""  # alpha | beta | gemma


_RECALL_CANDIDATE_LIMIT = 80
_SQL_CANDIDATE_SCAN = 500
_BROAD_RESULT_LIMIT = 10
_CACHE_CANDIDATE_MAX = 200
_CARD_INTRO_REPLY = (
    "Here are some options that match what you're looking for! "
    "Tap a product below for details."
)
_SHOP_INTRO_FALLBACKS = (
    "I found a few that should fit what you asked for - take a look below!",
    "These look like a good match for you - tap any card for details.",
    "Here are some picks based on what you said - let me know if you want something different.",
)


def _fallback_shop_intro(message: str) -> str:
    """Last-resort short intro when guardrails reject the LLM draft."""
    text = (message or "").strip()
    idx = sum(ord(c) for c in text[:48]) % len(_SHOP_INTRO_FALLBACKS)
    return _SHOP_INTRO_FALLBACKS[idx]


def _effective_price(price: float | None, discount_price: float | None = None) -> float | None:
    """Sale price when discount is lower than list; otherwise list price."""
    if discount_price is not None and discount_price > 0:
        if price is None or discount_price < price:
            return float(discount_price)
    if price is not None:
        return float(price)
    return None


def _sql_effective_product_price():
    return case(
        (
            and_(
                Product.discount_price.isnot(None),
                or_(Product.price.is_(None), Product.discount_price < Product.price),
            ),
            Product.discount_price,
        ),
        else_=Product.price,
    )


_KB_EMPTY_POLICY_REPLY = (
    "I don't want to give you the wrong details on that one. Could you tell me a "
    "little more, or type *live agent* and someone from the team will confirm it "
    "for you right away?"
)
# Below this the knowledge base returned a fragment, not an answer.
_KB_MIN_CONTENT_CHARS = 40
# A confident passage is used on its own; if nothing clears that bar the best
# near-miss is still better than telling the customer we know nothing.
def _kb_strong_score() -> float:
    from app.config import get_settings

    return float(get_settings().CHAT_KB_STRONG_SCORE or 0.55)


def _kb_weak_score() -> float:
    from app.config import get_settings

    return float(get_settings().CHAT_KB_WEAK_SCORE or 0.20)


def _kb_max_passages() -> int:
    from app.config import get_settings

    return max(1, int(get_settings().CHAT_KB_MAX_PASSAGES or 3))
_DEFAULT_RESULT_LIMIT = 5
_POLICY_CLAIM_RE = re.compile(
    r"\b(\d+\s*-?\s*day|\d+\s*days|refund|money\s+back|return\s+policy|"
    r"free\s+return|no\s+questions|warranty|exchange\s+within)\b",
    re.I,
)
_SHOW_MORE_RE = re.compile(
    r"\b(show\s+more|more\s+options|different\s+options|other\s+options|"
    r"see\s+more|anything\s+else|other\s+choices|more\s+products|"
    r"show\s+pics?|show\s+pictures?|send\s+pics?|more\s+pics?|"
    r"other\s+products|different\s+products)\b",
    re.I,
)
_VAGUE_MORE_INFO_RE = re.compile(
    r"(?:more\s+info(?:rmation)?|(?:get|need)\s+(?:more\s+)?info(?:rmation)?|"
    r"tell\s+me\s+more|can\s+i\s+get\s+(?:more\s+)?info(?:rmation)?)"
    r".*(?:\bthis\b|\bit\b|\bthat\b)|"
    r"(?:\bthis\b|\bit\b|\bthat\b).*(?:more\s+info|info(?:rmation)?)",
    re.I,
)
_VAGUE_MORE_INFO_REPLY = "Kindly tell me the product name you want."
_PRICE_ONLY_OPENER = "Happy to share prices!"
_NO_MATCH_OPENER = "I couldn't find a match for that one."
_VAGUE_FILLER_WORDS = frozenset({
    "hello", "hi", "hey", "hiya", "info", "information", "more", "please",
    "thanks", "thank", "can", "get", "need", "tell", "want", "me", "i", "on",
    "about", "what", "how", "could", "would", "may", "give", "some",
})
# Vertical-neutral shopping intent. Product nouns come from the catalog
# vocabulary instead of a hardcoded list, so any store type works.
_SHOPPING_KEYWORD_RE = re.compile(
    r"\b(gift|for\s+her|for\s+him|for\s+my|under\s+\d+|below\s+\d+|"
    r"show\s+me|looking\s+for|do\s+you\s+have|any\s+\w+\s+for|"
    r"want\s+to\s+buy|need\s+a|how\s+much|price\s+of|in\s+stock|"
    r"available\s+in|what\s+do\s+you\s+sell)\b",
    re.I,
)
_EXCLUDE_TERM_EXPANSIONS: dict[str, list[str]] = {
    "men": ["man", "mens", "men's", "male", "homme", "for him"],
    "man": ["men", "mens", "men's", "male", "homme", "for him"],
    "mens": ["men", "man", "men's", "male", "homme", "for him"],
    "male": ["men", "man", "mens", "homme", "for him"],
    "homme": ["men", "man", "mens", "male", "for him"],
    "women": ["woman", "womens", "women's", "lady", "ladies", "her", "female", "femme", "for her"],
    "woman": ["women", "womens", "women's", "lady", "ladies", "female", "femme"],
    "her": ["women", "woman", "lady", "ladies", "female", "femme", "for her"],
    "female": ["women", "woman", "lady", "ladies", "femme"],
    "children": ["child", "kids", "kid", "baby", "infant", "boy", "girl"],
    "kids": ["child", "children", "kid", "baby", "boy", "girl"],
}
_INTENT_QUERY_RE = re.compile(
    r"\b(for her|for him|for my|gift|girlfriend|boyfriend|wife|husband|father|mother|"
    r"son|daughter|friend|something for|recommend|suggest|best for|good for)\b",
    re.I,
)
_VARIANT_LABEL_TOKENS = frozenset({"size", "sz"})
_VOLUME_UNIT_TOKENS = frozenset({
    "ml", "oz", "g", "kg", "l", "millilitre", "milliliter", "litre", "liter",
})
_VOLUME_UNIT_ALIASES = {
    "millilitre": "ml",
    "milliliter": "ml",
    "litre": "l",
    "liter": "l",
}
_APPAREL_SIZE_ALIASES: dict[str, frozenset[str]] = {
    "XS": frozenset({"xs", "xsmall", "x-small", "extrasmall", "extra small"}),
    "S": frozenset({"s", "small"}),
    "M": frozenset({"m", "medium"}),
    "L": frozenset({"l", "large"}),
    "XL": frozenset({"xl", "extralarge", "extra large"}),
    "XXL": frozenset({"xxl", "2xl"}),
}

_QUERY_ANALYZE_PROMPT = """You analyze customer support messages for a store chatbot.
Return structured search filters. Read the catalog list carefully; rows may include brand, category, variants, and audience.

Return ONLY valid JSON:
- search_catalog (boolean): true for product/shopping/price/availability/recommendation requests.
- search_docs (boolean): true ONLY for policies, shipping, returns, hours, warranty, FAQ.
  Shopping-only messages MUST have search_docs false. Do not use the knowledge base for product answers.
  Set BOTH true only when the customer asks for a product AND a policy in the same message.
- search_intent (string): One sentence describing WHAT the customer wants, including audience and purpose.
  Infer from the full message, not single keywords. Examples:
  "gift for wife" -> "women's product suitable as a gift"
  "running shoes size 10" -> "men's or unisex running shoes, size 10"
  "Acme widget red" -> "red Acme widget product"
  Use "" only for non-shopping messages.
- product_search_terms (array of strings): same as beta_search_terms (kept for compatibility).
- alpha_search_terms (array of strings): BROAD recall words from catalog rows matching search_intent.
  Brand names, line names, category words from the RIGHT product rows.
- beta_search_terms (array of strings): product-type or title words for STRICT search.
  beta_match_mode controls how they combine (see below).
  Category browse -> type words from matching category titles with beta_match_mode "any".
  Specific multi-word product -> all key words with beta_match_mode "all", OR one phrase in beta_search_phrases.
- beta_match_mode (string): "any" = ANY beta term matches (product type / broad category searches).
  "all" = ALL beta terms must match (specific multi-word product). Default "any" for category browsing.
- beta_search_phrases (array, optional): multi-word AND phrases e.g. ["hair serum"], ["widget kit"].
- exclude_title_terms (array of strings): title words that DISQUALIFY a product given search_intent.
  Read the catalog: exclude audience or type mismatches (e.g. "men" when customer wants women's items).
  Empty [] when intent has no audience constraint.
- variant_size (string): a size/capacity/dimension value that exists in this catalog, else "".
- variant_cup_size (string): a secondary sizing letter, only for catalogs that use one, else "".
- variant_color (string): color if specified, else "".
- category_filter (string): optional category word from catalog, else "".
- price_min, price_max (number or null)
- docs_query (string): document search phrase or "".
- refers_recent_product (boolean): "this product", "that one", "I want it".
- showcase_all_products (boolean): true only for "show catalog", "all products".
- is_smalltalk (boolean): true for short casual chat with NO shopping or policy request.
  Examples: "thanks", "ok", "cool", "bye", "got it". false when asking about products or policies.
- query_style (string): one of "product_name", "problem", "browse", "variant_followup", "show_more", "policy", "".
  "problem" = customer describes a need or situation ("gift for my wife", "something for travel") not a product name.
  "product_name" = customer names or clearly asks for a product type.
  "browse" = general category browse ("show me shoes").
  "variant_followup" = size/color only after prior product context.
  Use search terms from THIS store's catalog profile and sample - never invent products not in the sample.

This store may sell anything: do not assume a product vertical. Judge every
message against the catalog profile, categories, meta keywords and sample rows given below.
A category the customer names is valid if it appears there, even when the
sample rows do not repeat their exact wording.
For problem, gift or "recommend something" messages: map the need onto words
that exist in this catalog (titles, brands, categories, meta keywords). Do not invent products.

Search applies: title -> meta keywords -> brand -> category, then size/color filters.
exclude_title_terms removes wrong-audience rows.
When a catalog is connected: shopping -> catalog only; policy -> knowledge base only;
mixed product+policy -> both. Never answer product questions from the knowledge base."""

@dataclass
class ReplyVerification:
    """Deterministic reply decision: final text + whether to show product cards."""
    approved: bool = True
    final_reply: str = ""
    include_product_cards: bool = True


def _catalog_show_links(db: Session, catalog_id: UUID) -> bool:
    catalog = db.query(ProductProject).filter(ProductProject.id == catalog_id).first()
    return bool(catalog and catalog.show_store_links)


def _variant_label(color: str | None, size: str | None, cup_size: str | None = None) -> str:
    parts = [p for p in [(color or "").strip(), (size or "").strip(), (cup_size or "").strip()] if p]
    return " | ".join(parts)


def _product_dict(p: Product, show_links: bool) -> dict[str, Any]:
    price = float(p.price) if p.price else None
    discount_price = float(p.discount_price) if p.discount_price else None
    currency = (p.currency or "USD").upper().strip()
    from app.services.product_audience import resolve_product_audience

    audience = resolve_product_audience(p.audience, p.name, p.description)
    item: dict[str, Any] = {
        "id": str(p.id),
        "name": p.name,
        "brand": (p.brand or "").strip() or None,
        "description": strip_html_text(p.description) if p.description else None,
        "image_url": p.image_url,
        "price": price,
        "discount_price": discount_price,
        "currency": currency,
        "audience": audience,
        "category": p.category,
        "color": (p.color or "").strip() or None,
        "color_hex": (p.color_hex or "").strip() or None,
        "size": (p.size or "").strip() or None,
        "cup_size": (p.cup_size or "").strip() or None,
        "meta_keywords": (getattr(p, "meta_keywords", None) or "").strip() or None,
    }
    if p.store_url and str(p.store_url).strip():
        item["store_url"] = str(p.store_url).strip()
    store_product_id = (p.store_product_id or "").strip()
    if store_product_id:
        item["store_product_id"] = store_product_id
    return item


def _attach_checkout_urls(
    db: Session,
    catalog_id: UUID,
    items: list[dict[str, Any]],
    *,
    channel: str | None = None,
) -> list[dict[str, Any]]:
    catalog = db.query(ProductProject).filter(ProductProject.id == catalog_id).first()
    if not catalog or not catalog.whatsapp_buy_now_enabled:
        return items

    label = (catalog.buy_now_button_label or "Buy now").strip() or "Buy now"
    for item in items:
        store_url = (item.get("store_url") or "").strip()
        if not store_url:
            pid = item.get("id")
            if not pid:
                continue
            try:
                product = db.query(Product).filter(Product.id == UUID(str(pid))).first()
            except (ValueError, TypeError):
                product = None
            if product and product.store_url and str(product.store_url).strip():
                store_url = str(product.store_url).strip()
                item["store_url"] = store_url
        if store_url:
            item["checkout_url"] = store_url
            item["buy_now_label"] = label
    return items


def _products_from_cache_ids(
    cache: Any,
    product_ids: list[str],
) -> list[dict[str, Any]]:
    """Build full product card dicts from cache rows (no per-request DB hydration)."""
    by_id = {item.id: cache.row_dict(idx) for idx, item in enumerate(cache.items)}
    return [by_id[pid] for pid in product_ids if pid in by_id]


def load_project_products(
    db: Session,
    catalog_id: UUID,
    limit: int = 10,
    *,
    channel: str | None = None,
) -> list[dict[str, Any]]:
    show_links = _catalog_show_links(db, catalog_id)
    products = (
        db.query(Product)
        .filter(Product.product_project_id == catalog_id, Product.is_active == True)
        .order_by(Product.sort_order, Product.created_at.desc())
        .limit(limit)
        .all()
    )
    items = [_product_dict(p, show_links) for p in products]
    return _attach_checkout_urls(db, catalog_id, items, channel=channel)


def _format_product_hint_row(
    name: str,
    category: str | None,
    price: float | None,
    currency: str | None,
    color: str | None,
    size: str | None,
    cup_size: str | None,
    brand: str | None = None,
) -> str:
    parts: list[str] = []
    brand_label = (brand or "").strip()
    if brand_label:
        parts.append(f"[{brand_label}]")
    parts.append(str(name).strip())
    variant = _variant_label(color, size, cup_size)
    if variant:
        parts.append(f"({variant})")
    if category and str(category).strip():
        parts.append(f"[{str(category).strip()}]")
    if price is not None:
        parts.append(f"({float(price)} {(currency or 'USD').upper()})")
    return " ".join(parts)


def _catalog_name_hints(db: Session, catalog_id: UUID, *, limit: int = 100) -> list[str]:
    rows = (
        db.query(
            Product.name,
            Product.brand,
            Product.category,
            Product.price,
            Product.currency,
            Product.color,
            Product.size,
            Product.cup_size,
        )
        .filter(Product.product_project_id == catalog_id, Product.is_active == True)
        .order_by(Product.sort_order, Product.created_at.desc())
        .limit(limit)
        .all()
    )
    hints: list[str] = []
    for name, brand, category, price, currency, color, size, cup_size in rows:
        if not name:
            continue
        hints.append(
            _format_product_hint_row(name, category, price, currency, color, size, cup_size, brand=brand)
        )
    return hints


def _catalog_hints_for_message(
    db: Session,
    catalog_id: UUID,
    message: str,
    *,
    limit: int = 50,
    analysis: QueryAnalysis | None = None,
) -> list[str]:
    """Relevant catalog sample for LLM analyze (profile-grounded, not random)."""
    from app.services.catalog_cache_service import (
        cache_rows_for_indices,
        collect_analyze_candidate_indices,
        ensure_catalog_cache,
    )

    try:
        cache = ensure_catalog_cache(db, catalog_id)
        llm_tokens = _llm_search_term_list(analysis) if analysis else []
        indices = collect_analyze_candidate_indices(
            cache,
            message=message,
            search_tokens=expand_search_tokens(llm_tokens) or None,
            category_filter=(analysis.category_filter if analysis else "") or "",
            max_candidates=min(limit, 50),
        )
        hints: list[str] = []
        seen: set[str] = set()
        for row in cache_rows_for_indices(cache, indices):
            name = (row.get("name") or "").strip()
            if not name:
                continue
            key = name.lower()
            if key in seen:
                continue
            seen.add(key)
            hint = _format_product_hint_row(
                name,
                row.get("category"),
                row.get("price"),
                row.get("currency"),
                row.get("color"),
                row.get("size"),
                row.get("cup_size"),
                brand=row.get("brand"),
            )
            desc = (row.get("description") or "").strip()
            if desc:
                hint += f" - {desc[:80]}"
            hints.append(hint)
            if len(hints) >= limit:
                return hints[:limit]
        if hints:
            return hints[:limit]
    except Exception:
        logger.debug("cache hints failed, falling back to SQL sample", exc_info=True)

    seen: set[str] = set()
    hints = []

    def _add_rows(rows) -> None:
        for name, brand, category, price, currency, color, size, cup_size in rows:
            if not name:
                continue
            key = str(name).strip().lower()
            if key in seen:
                continue
            seen.add(key)
            hints.append(
                _format_product_hint_row(name, category, price, currency, color, size, cup_size, brand=brand)
            )

    tokens = [
        t for t in re.findall(r"[a-z0-9]{3,}", (message or "").lower())
        if t not in _VARIANT_LABEL_TOKENS
    ]
    for token in tokens[:6]:
        rows = (
            db.query(
                Product.name,
                Product.brand,
                Product.category,
                Product.price,
                Product.currency,
                Product.color,
                Product.size,
                Product.cup_size,
            )
            .filter(
                Product.product_project_id == catalog_id,
                Product.is_active == True,
                or_(
                    Product.name.ilike(f"%{token}%"),
                    Product.category.ilike(f"%{token}%"),
                    Product.brand.ilike(f"%{token}%"),
                ),
            )
            .order_by(Product.sort_order, Product.created_at.desc())
            .limit(25)
            .all()
        )
        _add_rows(rows)
        if len(hints) >= limit:
            return hints[:limit]

    for hint in _catalog_name_hints(db, catalog_id, limit=min(50, limit)):
        key = hint.split("[")[0].strip().lower()
        if key not in seen:
            seen.add(key)
            hints.append(hint)
        if len(hints) >= limit:
            break
    return hints[:limit]


def _normalize_search_terms(terms: list[str] | None) -> list[str]:
    """Tokenize LLM-provided search terms only (no hardcoded word lists)."""
    _, words = _build_search_plan(terms)
    return words


def _normalize_token_key(value: str) -> str:
    return re.sub(r"[\s\-_]+", "", (value or "").lower().strip())


def _apparel_size_alias_set(value: str) -> frozenset[str]:
    key = _normalize_token_key(value)
    if not key:
        return frozenset()
    for aliases in _APPAREL_SIZE_ALIASES.values():
        if key in aliases:
            return aliases
    return frozenset({key})


def _canonical_apparel_size(value: str) -> str:
    key = _normalize_token_key(value)
    for canonical, aliases in _APPAREL_SIZE_ALIASES.items():
        if key in aliases:
            return canonical.upper()
    return (value or "").strip().upper()


def _extract_volume_size_from_message(text: str) -> str:
    m = re.search(
        r"\b(\d+(?:\.\d+)?)\s*(ml|millilitre|milliliter|oz|g|kg|l|litre|liter)\b",
        text,
        re.I,
    )
    if m:
        qty, unit = m.group(1), m.group(2).lower()
        unit = _VOLUME_UNIT_ALIASES.get(unit, unit)
        return f"{qty} {unit}"
    m2 = re.search(r"\b(\d+(?:\.\d+)?)(ml|oz|g|kg)\b", text, re.I)
    if m2:
        return f"{m2.group(1)}{m2.group(2).lower()}"
    return ""


def _size_filter_matches(filter_size: str, product: Product) -> bool:
    """Match size column (or title for volume labels like 90ml in the name)."""
    if not filter_size:
        return True
    ps = (product.size or "").strip()
    want = _apparel_size_alias_set(filter_size)
    if ps:
        have = _apparel_size_alias_set(ps)
        if want and have and want & have:
            return True
        fs = filter_size.lower().replace(" ", "")
        ps_key = ps.lower().replace(" ", "")
        if ps_key == fs:
            return True
        if _field_matches_word(filter_size, ps):
            return True
    pname = (product.name or "").strip()
    if pname and size_in_title(filter_size, pname):
        return True
    return False


def _color_filter_matches(filter_color: str, product: Product) -> bool:
    if not filter_color:
        return True
    if _word_in_title(filter_color, product.color or ""):
        return True
    return _word_in_title(filter_color, product.name or "")


def _product_variant_matches(
    product: Product,
    *,
    color: str | None,
    size: str | None,
    cup: str | None,
) -> bool:
    """True if a hydrated Product satisfies every requested variant filter."""
    if color and not _color_filter_matches(color, product):
        return False
    if size and not _size_filter_matches(size, product):
        return False
    if cup and not _cup_matches(cup, cup_size=product.cup_size, title=product.name or ""):
        return False
    return True


def _extract_apparel_size_from_message(text: str) -> str:
    m = re.search(
        r"\b(?:size|sz)\s*[:\-]?\s*"
        r"(xxl|2xl|xl|xs|x-small|extra\s+small|small|medium|large|s|m|l)\b",
        text,
        re.I,
    )
    if m:
        return _canonical_apparel_size(m.group(1))
    m2 = re.search(
        r"\b(xxl|2xl|xl|xs|small|medium|large)\b",
        text,
        re.I,
    )
    if m2:
        return _canonical_apparel_size(m2.group(1))
    return ""


def _extract_color_from_message(text: str) -> str:
    """Detect a color word from the message (multi-word colors take priority)."""
    tl = (text or "").lower()
    for color in _KNOWN_COLORS:
        if re.search(rf"(?<![a-z]){re.escape(color)}(?![a-z])", tl):
            return color
    return ""


def _heuristic_variant_from_message(message: str) -> tuple[str, str, str]:
    """Deterministic color / size / cup extraction from customer text.

    Apparel S/M/L, volume (90ml), and bra band+cup (36d / 36 D) count.
    Stray model numbers stay as title words. Cup letter D is never taken
    from inside Gold/EDP - only from a band+cup pair or a "cup D" label.
    """
    return parse_variants_from_text(message, from_title=False)


def _split_search_phrases_and_terms(raw_terms: list[str] | None) -> tuple[list[str], list[str]]:
    """Keep multi-word catalog phrases; also collect individual title tokens."""
    phrases: list[str] = []
    words: list[str] = []
    seen_phrases: set[str] = set()
    seen_words: set[str] = set()
    for raw in raw_terms or []:
        phrase = str(raw).lower().strip()
        if not phrase:
            continue
        if " " in phrase and len(phrase) >= 3 and phrase not in seen_phrases:
            seen_phrases.add(phrase)
            phrases.append(phrase)
        for token in re.findall(r"[a-z0-9]+", phrase):
            if len(token) < 2 or token in _VARIANT_LABEL_TOKENS:
                continue
            if token not in seen_words:
                seen_words.add(token)
                words.append(token)
    return phrases, words


def _normalize_name_terms(terms: list[str]) -> list[str]:
    _, words = _split_search_phrases_and_terms(terms)
    return words


def _product_title_blob(product: Product) -> str:
    return (product.name or "").lower()


def _text_excluded_by_title_terms(text: str, exclude_terms: list[str]) -> bool:
    if not exclude_terms or not text:
        return False
    for term in exclude_terms:
        t = str(term).strip().lower()
        if t and _word_in_title(t, text):
            return True
    return False


def _product_excluded_by_title_terms(product: Product, exclude_terms: list[str]) -> bool:
    """Apply LLM-provided title exclusions (audience/intent), not hardcoded lists."""
    if not exclude_terms:
        return False
    blob = _product_title_category_blob(product)
    return _text_excluded_by_title_terms(blob, exclude_terms)


def _item_excluded_by_title_terms(item: dict[str, Any], exclude_terms: list[str]) -> bool:
    blob = " ".join(filter(None, [
        str(item.get("name") or ""),
        str(item.get("category") or ""),
    ])).lower()
    return _text_excluded_by_title_terms(blob, exclude_terms)


def _product_title_category_blob(product: Product) -> str:
    return " ".join(filter(None, [product.name or "", product.category or ""])).lower()


def _word_in_title(term: str, title: str) -> bool:
    """Whole-word / phrase match in product title.

    Plural, hyphen and spacing variants are treated as the same word so
    "shoes"/"shoe" and "make-up"/"makeup" both match.
    """
    tl = (title or "").lower().strip()
    wl = (term or "").lower().strip()
    if not tl or not wl:
        return False
    haystacks = [tl]
    if "-" in tl or "." in tl:
        haystacks.append(re.sub(r"[-.]", "", tl))
    forms = token_variants(wl) or [wl]
    for form in forms:
        pattern = rf"(?<![a-z0-9]){re.escape(form)}(?![a-z0-9])"
        if any(re.search(pattern, hay, re.I) for hay in haystacks):
            return True
    # "makeup" must also match a title that spells it "make up".
    compact_forms = {f for f in forms if len(f) >= 5 and f.isalnum()}
    title_words = re.findall(r"[a-z0-9]+", tl)
    if compact_forms:
        pairs = {f"{a}{b}" for a, b in zip(title_words, title_words[1:])}
        if pairs & compact_forms:
            return True
    for form in forms:
        if len(form) < 4:
            continue
        for tw in title_words:
            if type_tokens_equivalent(form, tw):
                return True
    return False


_TITLE_TIER_BETA = 3
_TITLE_TIER_ALPHA_FIRST = 2
_TITLE_TIER_ALPHA_SECOND = 1


def _ensure_search_phrases(
    words: list[str],
    phrases: list[str],
    message: str = "",
) -> tuple[list[str], list[str]]:
    """Build combined phrase from query words when LLM omits beta_search_phrases.

    Colour words stay on the variant filter. Re-injecting them into phrases
    ("white bralette") makes candidate recall treat "white" as a product type
    and return whitening creams for a lingerie query.
    """
    from app.services.catalog_query_plan import known_color_tokens

    color_parts = known_color_tokens()
    out_phrases = list(dict.fromkeys(p for p in phrases if p))
    if len(words) >= 2:
        pair = " ".join(words[:2])
        if pair not in out_phrases:
            out_phrases.insert(0, pair)
        if len(words) > 2:
            full = " ".join(words)
            if full not in out_phrases:
                out_phrases.append(full)
    msg = (message or "").lower().strip()
    # Only a short typed query is worth turning into phrases wholesale; every
    # clause of a long caption would just be noise to match against titles.
    if " " in msg and not _message_is_descriptive_text(msg):
        for chunk in re.findall(r"[a-z0-9]+(?:\s+[a-z0-9]+)+", msg):
            stripped = " ".join(t for t in chunk.split() if t not in color_parts)
            if stripped and " " in stripped and stripped not in out_phrases and len(stripped) >= 3:
                out_phrases.append(stripped)
    cleaned: list[str] = []
    for phrase in out_phrases:
        stripped = " ".join(t for t in phrase.split() if t not in color_parts)
        if stripped and stripped not in cleaned:
            cleaned.append(stripped)
    return cleaned, words


_SEARCH_STOPWORDS = frozenset({
    "show", "me", "some", "the", "for", "you", "have", "any", "want", "need",
    "looking", "look", "please", "give", "more", "with", "and", "of", "in",
    "to", "my", "get", "buy", "under", "price", "priced", "product", "products",
    "option", "options", "something", "anything", "do", "does", "can", "could",
    "would", "your", "our", "is", "are", "there", "that", "this", "these",
        "those", "it", "one", "ones", "at", "on", "or", "a", "an", "im", "i", "we", "us", "he",
    "she", "they", "please", "hey", "hi", "hello", "about", "tell", "know",
    "see", "find", "search", "shop", "store", "available", "availability",
    "stock", "gift", "gifts", "birthday", "him", "her", "wife", "husband",
    "girlfriend", "boyfriend", "mom", "dad", "sister", "brother",
    # Generic shopping filler - never a product type in any vertical.
    "shopping", "purchase", "order", "good", "better", "best", "nice",
    "cheap", "cheaper", "cheapest", "affordable", "quality", "kindly",
    "recommend", "recommendation", "recommendations", "suggest", "suggestion",
    "suggestions", "sell", "sells", "selling", "stuff", "thing", "things",
    "item", "items",
    "much", "many", "just", "also", "am", "was", "will", "let", "sir",
    "madam", "bro", "plz", "pls", "thanks", "thank",
})


# A shopper names a product in a few words ("red satin nighty size L"). Longer
# input is dictated, pasted or machine-written text - an image caption, a
# paragraph - and its filler words match unrelated products, so the analyze
# model's extracted terms describe the query better than the raw tokens do.
_MAX_QUERY_CONTENT_WORDS = 6


def _message_content_words(message: str) -> list[str]:
    return [
        token
        for token in re.findall(r"[a-z0-9]+", (message or "").lower())
        if token not in _SEARCH_STOPWORDS
    ]


def _message_is_descriptive_text(message: str) -> bool:
    """True for caption or paragraph input rather than a typed product phrase."""
    return len(_message_content_words(message)) > _MAX_QUERY_CONTENT_WORDS


def _search_tokens_for_message(
    message: str,
    analysis: QueryAnalysis | None,
) -> list[str]:
    """Tokens to search on: the message itself, or its distilled terms if long."""
    if _message_is_descriptive_text(message) and analysis is not None:
        terms = analysis.product_search_terms or analysis.beta_search_terms
        if terms:
            return re.findall(r"[a-z0-9]+", " ".join(str(t) for t in terms).lower())
    return re.findall(r"[a-z0-9]+", (message or "").lower())


# "I have a problem / help me choose" phrasing, with no vertical-specific
# symptoms - the catalog vocabulary decides what counts as a named product.
_PROBLEM_QUERY_RE = re.compile(
    r"\b(gift|something\s+for|recommend|suggest|help\s+me|need\s+something|"
    r"looking\s+for\s+something|what\s+do\s+you\s+have\s+for|"
    r"do\s+you\s+have\s+anything|which\s+one|best\s+for|good\s+for|"
    r"what\s+should\s+i)\b",
    re.I,
)


def _names_catalog_product(text: str, catalog_vocab: set[str] | None) -> bool:
    """True when the message names something the store actually sells."""
    if not catalog_vocab:
        return False
    words = re.findall(r"[a-z0-9]{3,}", (text or "").lower())
    for word in words:
        if word in _SEARCH_STOPWORDS:
            continue
        for variant in token_variants(word):
            if variant in catalog_vocab:
                return True
            if any(type_tokens_equivalent(variant, item) for item in catalog_vocab):
                return True
    return False


def _is_problem_style_query(
    message: str,
    analysis: QueryAnalysis | None,
    *,
    catalog_vocab: set[str] | None = None,
) -> bool:
    if analysis:
        style = (analysis.query_style or "").strip().lower()
        if style in ("problem", "browse", "gift"):
            return True
        if style == "product_name":
            return False
    text = (message or "").strip()
    if not text:
        return False
    # Gift / audience phrasing stays problem-style even when a catalog type
    # word is also present ("perfume for girlfriend").
    if _INTENT_QUERY_RE.search(text):
        return True
    if _names_catalog_product(text, catalog_vocab):
        return False
    return bool(_PROBLEM_QUERY_RE.search(text))


def _strict_catalog_title_search(
    message: str,
    analysis: QueryAnalysis | None,
    *,
    catalog_vocab: set[str] | None = None,
) -> bool:
    """Named product / show-more: require a title beta match, no soft fallbacks."""
    text = (message or "").strip()
    if text and _INTENT_QUERY_RE.search(text):
        return False
    if analysis:
        style = (analysis.query_style or "").strip().lower()
        if style in ("problem", "browse", "gift"):
            return False
        if style in ("product_name", "show_more"):
            return True
    return not _is_problem_style_query(
        message, analysis, catalog_vocab=catalog_vocab,
    )


def _llm_search_term_list(analysis: QueryAnalysis | None) -> list[str]:
    if not analysis:
        return []
    terms = [
        str(t).strip().lower()
        for t in (
            analysis.beta_search_terms
            or analysis.product_search_terms
            or analysis.alpha_search_terms
            or []
        )
        if str(t).strip()
    ]
    cf = (analysis.category_filter or "").strip().lower()
    if cf and cf not in terms:
        terms.append(cf)
    return list(dict.fromkeys(terms))


def _resolve_search_words(
    message: str,
    analysis: QueryAnalysis | None,
    *,
    color: str | None,
    size: str | None,
    cup: str | None,
    force_llm_terms: bool = False,
    catalog_vocab: set[str] | None = None,
) -> tuple[list[str], list[str]]:
    """Pick search terms: LLM/catalog terms for problem queries; message words for explicit product names."""
    llm_terms = _llm_search_term_list(analysis)
    llm_phrases = [
        str(p).strip().lower()
        for p in (analysis.beta_search_phrases if analysis else []) or []
        if str(p).strip()
    ]
    llm_words = _name_terms_for_variant_search(
        llm_terms, color=color, size=size, cup=cup,
    )

    use_llm = (
        force_llm_terms
        or _is_problem_style_query(message, analysis, catalog_vocab=catalog_vocab)
        or _message_is_descriptive_text(message)
    )
    if use_llm and llm_words:
        return _ensure_search_phrases(llm_words, llm_phrases, message)

    kept = _message_content_words(message)
    msg_words = _name_terms_for_variant_search(kept, color=color, size=size, cup=cup)
    if msg_words:
        return _ensure_search_phrases(msg_words, llm_phrases, message)
    if llm_words:
        return _ensure_search_phrases(llm_words, llm_phrases, message)
    return _ensure_search_phrases([], [], message)


def _strict_search_words(
    message: str,
    analysis: QueryAnalysis | None,
    *,
    color: str | None,
    size: str | None,
    cup: str | None,
) -> tuple[list[str], list[str]]:
    """Deterministic search terms - routes problem queries to LLM/catalog terms."""
    return _resolve_search_words(
        message, analysis, color=color, size=size, cup=cup,
    )


def _title_search_tier(title: str, phrases: list[str], words: list[str]) -> int:
    """
    Alpha/beta title tiers (title only):
    3 beta  - phrase in title OR all query words as whole words
    2 alpha - first query word in title (second not required)
    1 alpha - later query word(s) in title when beta/first-word rules did not apply per product
    """
    name = (title or "").lower().strip()
    if not name:
        return 0
    words = [w.lower() for w in words if w and len(w) >= 1]
    phrases = [p.lower() for p in phrases if p]
    if not words:
        return 0

    for phrase in phrases:
        if phrase and _word_in_title(phrase, name):
            return _TITLE_TIER_BETA

    if len(words) >= 2 and all(_word_in_title(w, name) for w in words):
        return _TITLE_TIER_BETA

    if len(words) == 1 and _word_in_title(words[0], name):
        return _TITLE_TIER_BETA

    if len(words) >= 2:
        if _word_in_title(words[0], name):
            return _TITLE_TIER_ALPHA_FIRST
        for w in words[1:]:
            if _word_in_title(w, name):
                return _TITLE_TIER_ALPHA_SECOND

    return 0


def _category_matches_term(term: str, category: str) -> bool:
    """Whole-word category match with simple plural (shoe <-> Shoes)."""
    cl = (category or "").lower().strip()
    wl = (term or "").lower().strip()
    if not cl or not wl:
        return False
    if _word_in_title(wl, cl):
        return True
    if cl == wl + "s" or cl == wl + "es":
        return True
    if wl == cl + "s" or wl == cl + "es":
        return True
    return False


def _category_search_tier(category: str, words: list[str]) -> int:
    """Category browse match (e.g. "makeup" -> category Makeup).

    Works for multi-word queries too: every query word matching the category
    ranks higher than only some of them. Category-only matches stay at alpha
    tier so products with the word in their TITLE always outrank them.
    """
    if not words or not (category or "").strip():
        return 0
    matched = sum(1 for w in words if _category_matches_term(w, category))
    if not matched:
        return 0
    if matched == len(words):
        return _TITLE_TIER_ALPHA_FIRST
    return _TITLE_TIER_ALPHA_SECOND


def _product_search_tier(
    title: str,
    phrases: list[str],
    words: list[str],
    *,
    brand: str = "",
    size: str = "",
    meta_keywords: str = "",
    description: str = "",
) -> int:
    """Rank a hit: title, then brand, then size, then meta keywords, then description."""
    title_tier = _title_search_tier(title, phrases, words)
    if title_tier:
        return title_tier + 40
    brand_tier = _title_search_tier(brand or "", phrases, words)
    if brand_tier:
        return brand_tier + 20
    size_tier = _title_search_tier(size or "", phrases, words)
    if size_tier:
        return size_tier + 10
    meta_tier = _title_search_tier(meta_keywords or "", phrases, words)
    if meta_tier:
        return meta_tier + 5
    desc_tier = _title_search_tier(description or "", phrases, words)
    if desc_tier:
        return desc_tier
    return 0


def _filter_by_best_title_tier(
    rows: list[Any],
    phrases: list[str],
    words: list[str],
    *,
    get_title: Any,
    get_brand: Any | None = None,
    get_size: Any | None = None,
    get_meta_keywords: Any | None = None,
    get_description: Any | None = None,
) -> list[Any]:
    """Keep only rows at the best matching field (title > brand > size > meta keywords > description)."""
    if not rows or not words:
        return rows
    tiers = [
        _product_search_tier(
            get_title(row),
            phrases,
            words,
            brand=get_brand(row) if get_brand else "",
            size=get_size(row) if get_size else "",
            meta_keywords=get_meta_keywords(row) if get_meta_keywords else "",
            description=get_description(row) if get_description else "",
        )
        for row in rows
    ]
    best = max(tiers)
    if best == 0:
        return rows
    return [row for row, tier in zip(rows, tiers) if tier == best]


def _term_in_text(term: str, text: str) -> bool:
    tl = term.lower().strip()
    if not tl or not text:
        return False
    compact = text.replace(" ", "")
    tl_compact = tl.replace(" ", "")
    if tl_compact and tl_compact in compact:
        return True
    return bool(re.search(rf"(?<![a-z0-9]){re.escape(tl)}(?![a-z0-9])", text, re.I))


def _title_match_rank(
    product: Product,
    words: list[str],
    phrases: list[str],
) -> int:
    """Higher score = closer title match (alpha/beta tiers)."""
    return _title_match_score(product.name or "", phrases, words)


def _term_matches_product_blob(term: str, blob: str) -> bool:
    return _term_in_text(term, blob)


def _product_text_blob(product: Product) -> str:
    parts = [product.brand or "", product.name or "", product.category or ""]
    if product.description:
        parts.append(strip_html_text(product.description))
    return " ".join(parts).lower()


def _product_matches_name_terms(
    product: Product,
    name_terms: list[str],
    *,
    name_phrases: list[str] | None = None,
) -> bool:
    if not name_terms and not name_phrases:
        return True
    words = _normalize_name_terms(name_terms)
    phrases = name_phrases or []
    phrases, words = _ensure_search_phrases(words, phrases)
    return _title_search_tier(product.name or "", phrases, words) > 0


def _catalog_uses_cup_sizes(cache: Any) -> bool:
    """True when the catalog stores a secondary size dimension.

    Fails closed: if we cannot tell, do not apply a secondary-size filter.
    """
    try:
        return bool((cache.profile or {}).get("cup_sizes"))
    except Exception:
        logger.debug("secondary-size profile lookup failed", exc_info=True)
        return False


def _catalog_allows_secondary_size(db: Session, catalog_id: UUID) -> bool:
    from app.services.catalog_cache_service import ensure_catalog_cache

    try:
        return _catalog_uses_cup_sizes(ensure_catalog_cache(db, catalog_id))
    except Exception:
        logger.debug("secondary-size gate lookup failed", exc_info=True)
        return False


def _catalog_vocabulary(db: Session, catalog_id: UUID | None) -> set[str]:
    """Words this store sells, used instead of hardcoded per-vertical keywords."""
    if not catalog_id:
        return set()
    from app.services.catalog_cache_service import get_catalog_vocabulary

    try:
        vocab = get_catalog_vocabulary(catalog_id, db=db)
    except Exception:
        logger.debug("catalog vocabulary lookup failed", exc_info=True)
        vocab = set()
    if db is not None:
        try:
            from app.services.catalog_product_vision_service import vision_vocabulary_for_catalog

            vocab |= vision_vocabulary_for_catalog(db, catalog_id)
        except Exception:
            logger.debug("catalog vision vocabulary merge failed", exc_info=True)
    return vocab


def _catalog_colors(db: Session, catalog_id: UUID | None) -> list[str]:
    if not db or not catalog_id:
        return []
    try:
        from app.services.catalog_color_service import list_catalog_colors

        return list_catalog_colors(db, catalog_id)
    except Exception:
        logger.debug("catalog color lookup failed", exc_info=True)
        return []


def _catalog_product_type_vocabulary(db: Session, catalog_id: UUID | None) -> set[str]:
    """Product-type tokens from this catalog profile (names/categories), not marketing filler."""
    if not db or not catalog_id:
        return set()
    try:
        from app.services.catalog_cache_service import get_catalog_profile

        profile = get_catalog_profile(catalog_id, db=db)
        vocab: set[str] = set()
        for raw in profile.get("product_type_vocabulary") or []:
            for word in re.findall(r"[a-z0-9]{3,}", str(raw).lower()):
                vocab.add(word)
                vocab.update(token_variants(word))
        return vocab
    except Exception:
        logger.debug("catalog product type vocabulary lookup failed", exc_info=True)
        return set()


def _load_image_distilled_query(db: Session, customer_message_id: UUID | None) -> str:
    if not customer_message_id:
        return ""
    try:
        msg = db.get(ChatMessage, customer_message_id)
        if not msg or not msg.media_metadata:
            return ""
        return str((msg.media_metadata or {}).get("distilled_query") or "").strip()
    except Exception:
        logger.debug("image distilled_query lookup failed", exc_info=True)
        return ""


def _resolve_variant_filters(
    analysis: QueryAnalysis | None,
    message: str,
    *,
    allow_secondary_size: bool = True,
) -> tuple[str | None, str | None, str | None]:
    """Variant filters from LLM analysis; heuristics fill color/size/cup gaps.

    Cup from the message is kept even when the catalog's cup_size column is
    empty - titles like "Nighty Set - Red" / "Bra 36D" are still filterable.
    """
    color = size = cup = None
    if analysis:
        color = (analysis.variant_color or "").strip() or None
        size = (analysis.variant_size or "").strip() or None
        cup = (analysis.variant_cup_size or "").strip() or None
    hc, hs, hp = _heuristic_variant_from_message(message)
    color = color or hc or None
    size = size or hs or None
    cup = cup or hp or None
    if color:
        from app.services.catalog_query_plan import ambiguous_color_is_product_form

        if ambiguous_color_is_product_form(color, message):
            color = None
            if analysis:
                analysis.variant_color = ""
    return color, size, cup


def _is_variant_token(token: str, *, color: str | None, size: str | None, cup: str | None) -> bool:
    tl = token.lower().strip()
    if not tl:
        return True
    if tl in _VARIANT_LABEL_TOKENS:
        return True
    if tl in _VOLUME_UNIT_TOKENS:
        return True
    if size and tl in _normalize_token_key(size):
        return True
    if cup and tl == cup.lower():
        return True
    if color:
        color_l = color.lower()
        if tl == color_l or tl in color_l.split():
            return True
    if size and cup:
        glued = f"{_normalize_token_key(size)}{cup.lower()}"
        if tl == glued:
            return True
    if re.fullmatch(r"(?:2[8-9]|3[0-9]|4[0-8])[a-g]", tl):
        return True
    if _apparel_size_alias_set(tl) != frozenset({_normalize_token_key(tl)}):
        return True
    return False


def _resolved_product_search_terms(
    analysis: QueryAnalysis | None,
    message: str,
    search_terms: list[str] | None,
    *,
    color: str | None,
    size: str | None,
    cup: str | None,
) -> tuple[list[str], list[str]]:
    """Return (title phrases, title words) with variant tokens stripped."""
    if analysis and analysis.product_search_terms:
        source = analysis.product_search_terms
    elif search_terms:
        source = search_terms
    else:
        source = _derive_name_terms(message, search_terms, color=color, size=size, cup=cup)

    phrases, words = _split_search_phrases_and_terms(source)
    filtered_words = _name_terms_for_variant_search(words or source, color=color, size=size, cup=cup)
    filtered_phrases: list[str] = []
    for phrase in phrases:
        tokens = re.findall(r"[a-z0-9]+", phrase)
        if not tokens:
            continue
        if any(not _is_variant_token(t, color=color, size=size, cup=cup) for t in tokens):
            filtered_phrases.append(phrase)
    return filtered_phrases, filtered_words


def _name_terms_from_analysis(analysis: QueryAnalysis | None) -> list[str]:
    """Product name terms from LLM only (no raw message tokenization)."""
    if not analysis:
        return []
    color, size, cup = _resolve_variant_filters(analysis, "")
    return _name_terms_for_variant_search(
        analysis.product_search_terms,
        color=color,
        size=size,
        cup=cup,
    )


def _derive_name_terms(
    message: str,
    search_terms: list[str] | None,
    *,
    color: str | None,
    size: str | None,
    cup: str | None,
) -> list[str]:
    """Product terms from LLM search_terms; message fallback only if terms empty."""
    terms = _name_terms_for_variant_search(
        search_terms, color=color, size=size, cup=cup,
    )
    if terms:
        return terms
    return _name_terms_for_variant_search(
        re.findall(r"[a-z0-9]+", (message or "").lower()),
        color=color,
        size=size,
        cup=cup,
    )


def _name_terms_for_variant_search(
    search_terms: list[str] | None,
    *,
    color: str | None,
    size: str | None,
    cup: str | None,
) -> list[str]:
    """Title/category terms only - exclude size, cup, color, and filler tokens."""
    terms: list[str] = []
    seen: set[str] = set()
    for raw in search_terms or []:
        phrase = str(raw).lower().strip()
        if not phrase:
            continue
        for token in re.findall(r"[a-z0-9]+", phrase):
            if _is_variant_token(token, color=color, size=size, cup=cup):
                continue
            if token in _VARIANT_LABEL_TOKENS:
                continue
            if len(token) >= 2 and token not in seen:
                seen.add(token)
                terms.append(token)
    return terms


def _apply_beta_type_filters(
    query,
    words: list[str],
    phrases: list[str] | None = None,
    *,
    match_mode: str = "any",
):
    """Beta SQL filter: OR for product-type (any), AND for specific multi-word (all)."""
    phrase_list = phrases or []
    if match_mode == "any" and words:
        clauses = []
        for term in words:
            pat = f"%{term}%"
            clauses.extend([
                Product.name.ilike(pat),
                Product.category.ilike(pat),
                Product.brand.ilike(pat),
            ])
        query = query.filter(or_(*clauses))
    elif words:
        for term in words:
            pat = f"%{term}%"
            query = query.filter(or_(
                Product.name.ilike(pat),
                Product.category.ilike(pat),
                Product.brand.ilike(pat),
            ))
    for phrase in phrase_list:
        pat = f"%{phrase}%"
        query = query.filter(or_(
            Product.name.ilike(pat),
            Product.category.ilike(pat),
            Product.brand.ilike(pat),
        ))
    return query


def _product_matches_beta_terms(
    product: Product,
    words: list[str],
    phrases: list[str] | None,
    *,
    match_mode: str = "any",
) -> bool:
    phrases = phrases or []
    phrases, words = _ensure_search_phrases(words, phrases)
    return _title_search_tier(product.name or "", phrases, words) >= _TITLE_TIER_BETA


def _apply_name_term_filters(query, name_terms: list[str], name_phrases: list[str] | None = None):
    """Filter by product title and category only (not description). AND across terms."""
    words = _normalize_name_terms(name_terms)
    phrases = name_phrases or []
    if not words and not phrases:
        return query
    name_q = query
    for term in words:
        pat = f"%{term}%"
        name_q = name_q.filter(or_(
            Product.name.ilike(pat),
            Product.category.ilike(pat),
            Product.brand.ilike(pat),
        ))
    for phrase in phrases:
        pat = f"%{phrase}%"
        name_q = name_q.filter(or_(
            Product.name.ilike(pat),
            Product.category.ilike(pat),
            Product.brand.ilike(pat),
        ))
    return name_q


def _sequential_product_search(
    query,
    *,
    name_terms: list[str],
    name_phrases: list[str] | None = None,
    color: str | None,
    size: str | None,
    cup_size: str | None,
    exclude_title_terms: list[str] | None = None,
    limit: int,
    beta_match_mode: str = "all",
    use_beta_or: bool = False,
) -> list[Product]:
    """Beta strict search: title match, then size, color, cup."""
    phrases, words = _split_search_phrases_and_terms(name_terms)
    if name_phrases:
        phrases = list(dict.fromkeys([*name_phrases, *phrases]))
    if use_beta_or:
        name_q = _apply_beta_type_filters(query, words, phrases, match_mode=beta_match_mode)
        return _scan_variant_matches(
            name_q,
            words=words,
            phrases=phrases,
            match_fn=lambda p: _product_matches_beta_terms(
                p, words, phrases, match_mode=beta_match_mode,
            ),
            color=color,
            size=size,
            cup_size=cup_size,
            exclude_title_terms=exclude_title_terms,
            limit=limit,
        )
    name_q = _apply_name_term_filters(query, name_terms, name_phrases)
    return _scan_variant_matches(
        name_q,
        words=words,
        phrases=phrases,
        match_fn=lambda p: _product_matches_name_terms(p, name_terms, name_phrases=phrases),
        color=color,
        size=size,
        cup_size=cup_size,
        exclude_title_terms=exclude_title_terms,
        limit=limit,
    )


def _scan_variant_matches(
    query,
    *,
    words: list[str],
    phrases: list[str],
    match_fn,
    color: str | None,
    size: str | None,
    cup_size: str | None,
    exclude_title_terms: list[str] | None,
    limit: int,
) -> list[Product]:
    exclusions = exclude_title_terms or []
    phrases, words = _ensure_search_phrases(words, phrases)
    candidates = query.order_by(Product.sort_order, Product.created_at.desc()).limit(_SQL_CANDIDATE_SCAN).all()
    scored: list[tuple[int, Product]] = []
    for p in candidates:
        if _product_excluded_by_title_terms(p, exclusions):
            continue
        if _product_search_tier(
            p.name or "",
            phrases,
            words,
            brand=p.brand or "",
            size=f"{p.size or ''} {p.cup_size or ''}".strip(),
            description=p.description or "",
        ) <= 0:
            continue
        if size and not _size_filter_matches(size, p):
            continue
        if color and not _color_filter_matches(color, p):
            continue
        if cup_size and not _field_matches_word(cup_size, p.cup_size):
            continue
        rank = _title_match_rank(p, words, phrases)
        scored.append((rank, p))
    scored = _filter_by_best_title_tier(
        scored,
        phrases,
        words,
        get_title=lambda row: row[1].name or "",
        get_brand=lambda row: row[1].brand or "",
        get_size=lambda row: f"{row[1].size or ''} {row[1].cup_size or ''}".strip(),
        get_meta_keywords=lambda row: row[1].meta_keywords or "",
        get_description=lambda row: row[1].description or "",
    )
    scored.sort(key=lambda x: x[0], reverse=True)
    return [p for _, p in scored[:limit]]


def _strict_variant_search(
    query,
    *,
    name_terms: list[str],
    name_phrases: list[str] | None = None,
    color: str | None,
    size: str | None,
    cup_size: str | None,
    exclude_title_terms: list[str] | None = None,
    limit: int,
) -> list[Product]:
    """Legacy AND matcher; prefer _sequential_product_search."""
    phrases, words = _split_search_phrases_and_terms(name_terms)
    if name_phrases:
        phrases = list(dict.fromkeys([*name_phrases, *phrases]))
    name_q = _apply_name_term_filters(query, name_terms, name_phrases)
    return _scan_variant_matches(
        name_q,
        words=words,
        phrases=phrases,
        match_fn=lambda p: _product_matches_name_terms(p, name_terms, name_phrases=phrases),
        color=color,
        size=size,
        cup_size=cup_size,
        exclude_title_terms=exclude_title_terms,
        limit=limit,
    )


def _product_matches_any_term(
    product: Product,
    terms: list[str],
    *,
    name_phrases: list[str] | None = None,
) -> bool:
    """Alpha recall: at least one term or phrase in title or category."""
    if not terms and not name_phrases:
        return True
    blob = _product_title_category_blob(product)
    words = _normalize_name_terms(terms)
    if words and any(_term_in_text(w, blob) for w in words):
        return True
    for phrase in name_phrases or []:
        if _term_in_text(phrase, blob):
            return True
    return False


def _alpha_recall_search(
    query,
    *,
    name_terms: list[str],
    name_phrases: list[str] | None = None,
    color: str | None,
    size: str | None,
    cup_size: str | None,
    exclude_title_terms: list[str] | None = None,
    limit: int,
) -> list[Product]:
    """Broad recall: any alpha term in title/category, then variant filters."""
    phrases, words = _split_search_phrases_and_terms(name_terms)
    if name_phrases:
        phrases = list(dict.fromkeys([*name_phrases, *phrases]))
    exclusions = exclude_title_terms or []

    name_q = _apply_beta_type_filters(query, words, phrases, match_mode="any")
    return _scan_variant_matches(
        name_q,
        words=words,
        phrases=phrases,
        match_fn=lambda p: _product_matches_any_term(p, name_terms, name_phrases=phrases),
        color=color,
        size=size,
        cup_size=cup_size,
        exclude_title_terms=exclude_title_terms,
        limit=limit,
    )


def _resolve_alpha_beta_terms(
    analysis: QueryAnalysis | None,
    message: str,
    search_terms: list[str] | None,
    *,
    color: str | None,
    size: str | None,
    cup: str | None,
) -> tuple[list[str], list[str], list[str], list[str]]:
    """Return (alpha_phrases, alpha_words, beta_phrases, beta_words)."""
    beta_source: list[str] = []
    alpha_source: list[str] = []
    if analysis:
        beta_source = list(analysis.beta_search_terms or analysis.product_search_terms or [])
        alpha_source = list(analysis.alpha_search_terms or [])
    elif search_terms:
        beta_source = list(search_terms)

    if not beta_source:
        _, beta_words = _resolved_product_search_terms(
            analysis, message, search_terms, color=color, size=size, cup=cup,
        )
        beta_source = beta_words
    if not alpha_source:
        alpha_source = list(beta_source)

    alpha_phrases, alpha_words = _split_search_phrases_and_terms(alpha_source)
    beta_phrases, beta_words = _split_search_phrases_and_terms(beta_source)
    if analysis and analysis.beta_search_phrases:
        beta_phrases = list(dict.fromkeys([
            *[p.lower() for p in analysis.beta_search_phrases if p],
            *beta_phrases,
        ]))
    beta_words = _name_terms_for_variant_search(
        beta_words or beta_source, color=color, size=size, cup=cup,
    )
    alpha_words = _name_terms_for_variant_search(
        alpha_words or alpha_source, color=color, size=size, cup=cup,
    )
    return alpha_phrases, alpha_words, beta_phrases, beta_words


def _resolve_beta_match_mode(
    analysis: QueryAnalysis | None,
    beta_phrases: list[str],
    beta_words: list[str],
) -> str:
    if analysis and analysis.beta_match_mode in ("any", "all"):
        return analysis.beta_match_mode
    if beta_phrases:
        return "all"
    if len(beta_words) >= 2:
        return "all"
    return "any"


def _search_result_limit(analysis: QueryAnalysis | None, message: str) -> int:
    """Return up to 5 product cards for shop search."""
    del analysis, message
    return _DEFAULT_RESULT_LIMIT


def _build_search_plan(search_terms: list[str] | None) -> tuple[list[str], list[str]]:
    phrases: list[str] = []
    words: list[str] = []
    seen_phrases: set[str] = set()
    seen_words: set[str] = set()
    for raw in search_terms or []:
        if not raw:
            continue
        phrase = str(raw).lower().strip()
        if len(phrase) >= 2 and " " in phrase and phrase not in seen_phrases:
            seen_phrases.add(phrase)
            phrases.append(phrase)
        for token in re.findall(r"[a-z0-9]+", phrase):
            if token in seen_words:
                continue
            if len(token) >= 2:
                seen_words.add(token)
                words.append(token)
    return phrases, words


def _title_match_score(
    name: str,
    phrases: list[str],
    words: list[str],
    *,
    category: str = "",
    description: str = "",
) -> int:
    """Score by title / brand / size / description tier (higher = better)."""
    tier = _product_search_tier(
        name, phrases, words, description=description,
    )
    if tier == 0:
        return 0
    score = tier * 100
    name_lower = (name or "").lower()
    score += sum(15 for w in words if _word_in_title(w, name_lower))
    for phrase in phrases:
        if phrase and _word_in_title(phrase, name_lower):
            score += 20 + len(phrase)
    return score


def _expand_exclude_title_terms(terms: list[str]) -> list[str]:
    expanded: list[str] = []
    seen: set[str] = set()
    for term in terms or []:
        t = str(term).strip().lower()
        if not t:
            continue
        for candidate in [t, *(_EXCLUDE_TERM_EXPANSIONS.get(t) or [])]:
            if candidate and candidate not in seen:
                seen.add(candidate)
                expanded.append(candidate)
    return expanded


def _extract_brands_from_message(
    message: str,
    *,
    db: Session | None = None,
    catalog_id: UUID | None = None,
) -> list[str]:
    from app.services.catalog_brand_service import extract_brands_from_message, list_catalog_brands

    if db is not None and catalog_id is not None:
        known = list_catalog_brands(db, catalog_id)
        return extract_brands_from_message(message, known)
    return []


_QUESTION_OPENERS = frozenset({
    "do", "does", "did", "can", "could", "would", "should", "how", "what",
    "when", "where", "why", "who", "is", "are", "was", "will", "may",
})


def _looks_like_bare_product_query(text: str) -> bool:
    """Short content-word message with no question framing, e.g. "red lipstick".

    Vertical-neutral stand-in for a product-noun list: works for "office chair"
    and "iphone 13" as well as cosmetics.
    """
    if "?" in text:
        return False
    words = re.findall(r"[a-z0-9]+", text.lower())
    if not words or len(words) > 5 or words[0] in _QUESTION_OPENERS:
        return False
    return any(
        w not in _SEARCH_STOPWORDS and w not in _VAGUE_FILLER_WORDS and len(w) >= 3
        for w in words
    )


def _message_looks_like_shopping(
    message: str,
    *,
    catalog_vocab: set[str] | None = None,
) -> bool:
    text = (message or "").strip()
    if not text:
        return False
    if _is_policy_only_request(text, catalog_vocab=catalog_vocab):
        return False
    if _SHOW_MORE_RE.search(text):
        return True
    if _SHOPPING_KEYWORD_RE.search(text):
        return True
    if _names_catalog_product(text, catalog_vocab):
        return True
    return _looks_like_bare_product_query(text)


def _can_skip_analyze_llm(
    message: str,
    *,
    catalog_enabled: bool,
    catalog_vocab: set[str] | None = None,
    last_search: dict[str, Any] | None = None,
) -> bool:
    """True when catalog search can run without an analyze LLM call (Alpha/Gemma)."""
    from app.services.catalog_search_router import (
        classify_search_mode,
        should_skip_analyze_llm,
    )

    mode = classify_search_mode(message, catalog_vocab=catalog_vocab)
    if _message_has_policy((message or "").strip()):
        return False
    return should_skip_analyze_llm(
        message,
        catalog_enabled=catalog_enabled,
        search_mode=mode,
        last_search=last_search,
    )


def _whatsapp_image_search_mode(
    search_mode: str,
    *,
    inbound_media_type: str | None,
    image_catalog_search: bool,
) -> str:
    """WhatsApp image analyze tags Alpha; typed chat keeps its own mode."""
    from app.services.catalog_search_router import SEARCH_MODE_ALPHA

    if image_catalog_search and (inbound_media_type or "").strip().lower() == "image":
        return SEARCH_MODE_ALPHA
    return search_mode


def _image_search_tokens(message: str) -> list[str]:
    return [
        token
        for token in re.findall(r"[a-z0-9']+", (message or "").lower())
        if token not in _SEARCH_STOPWORDS and len(token) >= 2
    ]


def _image_search_query_attempts(
    message: str,
    *,
    product_type_vocab: set[str] | None = None,
    priority_tokens: list[str] | None = None,
) -> list[str]:
    """Full grounded query first, then each content word (type nouns before adjectives)."""
    from app.services.catalog_query_plan import known_color_tokens
    from app.services.whatsapp_media_service import _rank_type_before_modifier

    tokens = _image_search_tokens(message)
    ranked_tokens = _rank_type_before_modifier(
        tokens,
        color_parts=known_color_tokens(),
        product_type_vocab=product_type_vocab,
        priority_tokens=priority_tokens,
    )
    attempts: list[str] = []
    seen: set[str] = set()
    full = (message or "").strip()
    if full:
        seen.add(full.lower())
        attempts.append(full)
    for token in ranked_tokens:
        key = token.lower()
        if key not in seen:
            seen.add(key)
            attempts.append(token)
    return attempts


def _image_search_query_words(query: str) -> list[str]:
    """Content words from the query attempt used for title validation."""
    return _image_search_tokens(query)


def _product_matches_image_search_query(
    product: dict[str, Any],
    query: str,
) -> bool:
    """Every search word for this attempt must appear in the product title/name."""
    words = _image_search_query_words(query)
    if not words:
        return True
    blob = _product_search_blob(product)
    return all(_word_in_title(word, blob) for word in words)


def _validate_image_hits_by_query_words(
    products: list[dict[str, Any]],
    query: str,
) -> list[dict[str, Any]]:
    """Image-only: keep rows whose titles contain all words from this search attempt."""
    if not products:
        return []
    return [p for p in products if _product_matches_image_search_query(p, query)]


def _merge_image_product_hits(
    existing: list[dict[str, Any]],
    new: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Dedupe by product id while preserving first-seen order."""
    seen: set[str] = set()
    merged: list[dict[str, Any]] = []
    for product in existing + new:
        pid = str(product.get("id") or "").strip()
        if pid:
            if pid in seen:
                continue
            seen.add(pid)
        merged.append(product)
    return merged


def _image_query_has_variant_signals(
    message: str,
    analysis: QueryAnalysis,
    *,
    db: Session | None = None,
    catalog_id: UUID | None = None,
) -> bool:
    from app.services.catalog_search_router import _has_variant_tokens

    if _has_variant_tokens(message):
        return True
    if analysis.variant_color or analysis.variant_size or analysis.variant_cup_size:
        return True
    return bool(_extract_brands_from_message(message, db=db, catalog_id=catalog_id))


def _analysis_for_image_search_attempt(
    base: QueryAnalysis,
    *,
    mode: str,
    query: str,
    db: Session,
    catalog_id: UUID,
    project_id: UUID | None,
    shopping_context: dict[str, Any] | None,
    routing_intent: str | None,
) -> QueryAnalysis:
    from app.services.catalog_search_router import apply_search_mode_to_analysis

    trial = copy.deepcopy(base)
    apply_search_mode_to_analysis(trial, mode)
    trial = _enrich_query_analysis(
        query,
        trial,
        shopping_context=shopping_context,
        catalog_enabled=True,
        db=db,
        catalog_id=catalog_id,
        project_id=project_id,
        routing_intent=routing_intent,
    )
    tokens = _image_search_tokens(query)
    if len(tokens) == 1:
        trial.product_search_terms = tokens
        trial.beta_search_terms = tokens
        trial.alpha_search_terms = tokens
        trial.beta_search_phrases = []
    return trial


def _search_catalog_image_with_fallback(
    db: Session,
    catalog_id: UUID,
    message: str,
    limit: int,
    *,
    channel: str | None,
    recent_product_ids: list[str] | None,
    refers_recent_product: bool,
    analysis: QueryAnalysis,
    client: Any | None,
    rotation_exclude: set[str] | None,
    strict_rotation: bool,
    project_id: UUID | None = None,
    shopping_context: dict[str, Any] | None = None,
    routing_intent: str | None = None,
    distilled_query: str = "",
) -> tuple[list[dict[str, Any]], QueryAnalysis, str]:
    """WhatsApp image only: Alpha, Beta, Gemma per query; title-validate search words."""
    from app.services.catalog_search_router import (
        SEARCH_MODE_ALPHA,
        SEARCH_MODE_BETA,
        SEARCH_MODE_GEMMA,
    )

    product_type_vocab = _catalog_product_type_vocabulary(db, catalog_id)
    priority = [
        t
        for t in re.findall(r"[a-z0-9']+", (distilled_query or "").lower())
        if t not in _SEARCH_STOPWORDS
    ]
    image_modes = [SEARCH_MODE_ALPHA, SEARCH_MODE_BETA, SEARCH_MODE_GEMMA]
    catalog_vocab = _catalog_vocabulary(db, catalog_id)

    for query in _image_search_query_attempts(
        message,
        product_type_vocab=product_type_vocab,
        priority_tokens=priority,
    ):
        merged: list[dict[str, Any]] = []
        modes_with_hits: list[str] = []
        last_trial = analysis

        for mode in image_modes:
            trial = _analysis_for_image_search_attempt(
                analysis,
                mode=mode,
                query=query,
                db=db,
                catalog_id=catalog_id,
                project_id=project_id,
                shopping_context=shopping_context,
                routing_intent=routing_intent,
            )
            if priority:
                trial.product_search_terms = list(
                    dict.fromkeys(priority + list(trial.product_search_terms or []))
                )[:6]
                trial.beta_search_terms = list(trial.product_search_terms)
            hits = search_catalog_products(
                db,
                catalog_id,
                query,
                limit=limit,
                channel=channel,
                recent_product_ids=recent_product_ids,
                search_terms=trial.product_search_terms,
                refers_recent_product=refers_recent_product,
                analysis=trial,
                client=client,
                rotation_exclude=rotation_exclude,
                strict_rotation=strict_rotation,
            )
            last_trial = trial
            if hits:
                modes_with_hits.append(mode)
                merged = _merge_image_product_hits(merged, hits)

        if not merged:
            continue

        validated = _validate_image_hits_by_query_words(merged, query)
        validated = _reject_hits_missing_query_type(
            validated,
            query,
            last_trial,
            catalog_vocab=catalog_vocab,
        )
        if validated:
            logger.info(
                "WhatsApp image catalog search hit modes=%s query=%r raw=%s valid=%s",
                ",".join(modes_with_hits),
                query[:80],
                len(merged),
                len(validated),
            )
            return validated[:limit], last_trial, query

    return [], analysis, message


def _fast_shopping_analysis(
    message: str,
    *,
    shopping_context: dict[str, Any] | None = None,
    db: Session | None = None,
    catalog_id: UUID | None = None,
    project_id: UUID | None = None,
    search_mode: str = "alpha",
) -> QueryAnalysis:
    """Deterministic catalog analysis for Alpha/Gemma (no analyze LLM)."""
    from app.services.catalog_search_router import apply_search_mode_to_analysis

    analysis = QueryAnalysis(
        search_catalog=True,
        search_docs=False,
        search_intent=(message or "").strip()[:200],
    )
    apply_search_mode_to_analysis(analysis, search_mode)
    if wants_product_showcase(message):
        analysis.showcase_all_products = True
        analysis.query_style = "browse"
        return analysis
    if _is_show_more_request(message):
        analysis.query_style = "show_more"
    return _enrich_query_analysis(
        message,
        analysis,
        shopping_context=shopping_context,
        catalog_enabled=True,
        db=db,
        catalog_id=catalog_id,
        project_id=project_id,
    )


def _is_show_more_request(message: str) -> bool:
    return bool(_SHOW_MORE_RE.search((message or "").strip()))


def _is_vague_more_info_request(
    message: str,
    *,
    catalog_vocab: set[str] | None = None,
) -> bool:
    """Vague 'more info on this' with no product name - ask what they want."""
    text = (message or "").strip()
    if not text or not _VAGUE_MORE_INFO_RE.search(text):
        return False
    if _SHOPPING_KEYWORD_RE.search(text) or _names_catalog_product(text, catalog_vocab):
        return False
    substantive = [
        t
        for t in re.findall(r"[a-z0-9]+", text.lower())
        if t not in _SEARCH_STOPWORDS
        and t not in _VAGUE_FILLER_WORDS
        and len(t) >= 2
    ]
    return len(substantive) < 1


def _is_price_only_message(message: str) -> bool:
    """Price question with no product name."""
    text = re.sub(r"[^\w\s]", " ", (message or "").strip().lower())
    words = [w for w in text.split() if w]
    if not words:
        return False
    price_words = frozenset({"price", "pricing", "cost", "rate", "rates"})
    filler = frozenset({
        "what", "the", "is", "how", "much", "a", "an", "please", "tell", "me",
        "show", "give", "want", "need", "of", "for",
    })
    substantive = [w for w in words if w not in filler]
    if not substantive:
        return False
    return all(w in price_words for w in substantive)


def _should_skip_rotation(message: str, analysis: QueryAnalysis) -> bool:
    """Skip rotation only for explicit 'this one / this product' follow-ups."""
    if not analysis.refers_recent_product:
        return False
    return refers_to_recent_product(message)


_POLICY_MARKER_RE = re.compile(
    r"\b("
    r"return policy|refund(?:s|able)?|shipping policy|delivery (?:time|policy)|"
    r"exchange policy|can i return|warranty|"
    r"shipping (?:cost|fee|time)|how long (?:does|is|for) (?:shipping|delivery|return)|"
    r"(?:store|opening)\s+hours|hours of operation|when (?:are you|do you) open"
    r")\b",
    re.I,
)


def _message_has_policy(message: str) -> bool:
    return bool(_POLICY_MARKER_RE.search((message or "").strip()))


def _message_has_explicit_shopping_intent(
    message: str,
    *,
    catalog_vocab: set[str] | None = None,
) -> bool:
    """Shopping signals that are not a bare product-name utterance."""
    text = (message or "").strip()
    if not text:
        return False
    if _SHOW_MORE_RE.search(text):
        return True
    if _SHOPPING_KEYWORD_RE.search(text):
        return True
    if _names_catalog_product(text, catalog_vocab):
        return True
    return False


def _is_policy_only_request(
    message: str,
    *,
    catalog_vocab: set[str] | None = None,
) -> bool:
    """True when the message is a policy/FAQ question with no product ask."""
    if not _message_has_policy(message):
        return False
    return not _message_has_explicit_shopping_intent(
        message, catalog_vocab=catalog_vocab
    )


def _kb_has_substance(kb_context: str) -> bool:
    return len((kb_context or "").strip()) >= 40


def _kb_has_content(kb_context: str) -> bool:
    """The knowledge base returned something worth answering from."""
    return len((kb_context or "").strip()) >= _KB_MIN_CONTENT_CHARS


def _kb_supports_policy_query(kb_context: str) -> bool:
    """KB must be non-trivial and mention policy-related topics."""
    text = (kb_context or "").strip()
    if len(text) < _KB_MIN_CONTENT_CHARS:
        return False
    lower = text.lower()
    policy_markers = (
        "return", "refund", "shipping", "delivery", "exchange", "warranty",
        "policy", "days", "cancel", "money back",
    )
    return any(marker in lower for marker in policy_markers)


def _reply_contains_invented_policy(text: str) -> bool:
    return bool(_POLICY_CLAIM_RE.search(text or ""))


def _strip_invented_policy_from_reply(text: str) -> str:
    if not _reply_contains_invented_policy(text):
        return text
    return _KB_EMPTY_POLICY_REPLY


def _apply_shopping_fallback(
    message: str,
    analysis: QueryAnalysis,
    *,
    catalog_enabled: bool,
    db: Session | None = None,
    catalog_id: UUID | None = None,
    project_id: UUID | None = None,
    routing_intent: str | None = None,
) -> QueryAnalysis:
    """Decide catalog vs knowledge-base search when a product catalog is connected.

    Shopping -> catalog. Policy -> KB. Both -> both. The orchestrator's
    routing_intent is a hint: it can turn a source on, but it never turns off a
    source the analyze model or the message itself asked for. A support-worded
    message that still names a product ("my strap tore, do you have another")
    therefore keeps catalog search instead of dead-ending in the knowledge base.
    """
    text = (message or "").strip()
    routed = (routing_intent or "").strip().lower()

    if not catalog_enabled:
        if routed in ("shop", "mixed", "support"):
            analysis.search_catalog = False
            analysis.search_docs = True
            if not (analysis.docs_query or "").strip():
                analysis.docs_query = text
        return analysis

    vocab = _catalog_vocabulary(db, catalog_id) if db is not None else None
    policy = _message_has_policy(text)
    explicit_shop = _message_has_explicit_shopping_intent(text, catalog_vocab=vocab)

    if routed == "support":
        analysis.search_docs = True
        if not (analysis.docs_query or "").strip():
            analysis.docs_query = text
        from app.services.chat_orchestrator.intent_router import has_support_signal

        # A support-routed message still gets catalog search when it asks for a
        # product ("my strap tore, do you have another nighty"). A pure policy
        # or account message does not, however the analyze model tagged it.
        support_worded = policy or has_support_signal(text)
        if not (explicit_shop or (analysis.search_catalog and not support_worded)):
            analysis.search_catalog = False
            return analysis
        analysis.search_catalog = True
        shopping = True
    elif routed == "mixed":
        analysis.search_catalog = True
        analysis.search_docs = True
        if not (analysis.docs_query or "").strip():
            analysis.docs_query = text
        shopping = True
    elif routed == "shop":
        analysis.search_catalog = True
        # The analyze model still gets a say on policy: "do you have X and can I
        # return it" is routed shop but needs the knowledge base too.
        if not (analysis.search_docs and policy):
            analysis.search_docs = False
            analysis.docs_query = ""
        elif not (analysis.docs_query or "").strip():
            analysis.docs_query = text
        shopping = True
    else:
        if policy and not explicit_shop:
            analysis.search_catalog = False
            if not analysis.search_docs:
                analysis.search_docs = True
                analysis.docs_query = text
            return analysis

        shopping = bool(
            analysis.search_catalog
            or explicit_shop
            or _looks_like_bare_product_query(text)
        )
        if not shopping:
            return analysis

        analysis.search_catalog = True
        if policy:
            analysis.search_docs = True
            if not (analysis.docs_query or "").strip():
                analysis.docs_query = text
        else:
            analysis.search_docs = False
            analysis.docs_query = ""

    if _is_show_more_request(text):
        analysis.showcase_all_products = False
        return analysis

    descriptive = _message_is_descriptive_text(text)
    vc, vs, vp = ("", "", "")
    if not descriptive:
        vc, vs, vp = _heuristic_variant_from_message(text)
    terms = _name_terms_for_variant_search(
        _search_tokens_for_message(text, analysis),
        color=vc or None,
        size=vs or None,
        cup=vp or None,
    )
    brands = _extract_brands_from_message(text, db=db, catalog_id=catalog_id)
    for brand in brands:
        if brand not in terms:
            terms.append(brand)
    if _is_show_more_request(text) and not terms:
        terms = list(analysis.product_search_terms or analysis.beta_search_terms or [])
    if terms or _looks_like_bare_product_query(text):
        from app.services.catalog_search_router import SEARCH_MODE_BETA
        from app.services.catalog_search_expansion_service import expand_product_search_terms

        mode = (analysis.search_mode or "").strip().lower()
        if mode != SEARCH_MODE_BETA:
            # A vision caption's filler words must not be merged into the term
            # list. Expand from the distilled terms only.
            expand_from = " ".join(terms) if descriptive else text
            terms = expand_product_search_terms(
            expand_from,
            project_id=project_id,
            catalog_id=catalog_id,
            catalog_vocab=vocab,
            base_terms=terms,
        )
    if terms:
        analysis.product_search_terms = terms
        analysis.beta_search_terms = terms
    if vc and not analysis.variant_color:
        analysis.variant_color = vc
    if vs and not analysis.variant_size:
        analysis.variant_size = vs
    if vp and not analysis.variant_cup_size:
        analysis.variant_cup_size = vp
    return analysis


def _apply_audience_hints(message: str, analysis: QueryAnalysis) -> QueryAnalysis:
    if not analysis.search_catalog:
        return analysis
    wanted = wanted_audience_from_message(message, analysis.search_intent)
    if not wanted:
        return analysis
    existing = {
        str(t).strip().lower()
        for t in (analysis.exclude_title_terms or [])
        if str(t).strip()
    }
    for term in default_exclude_terms_for_audience(wanted):
        if term not in existing:
            analysis.exclude_title_terms.append(term)
            existing.add(term)
    return analysis


def _should_use_semantic_search(
    analysis: QueryAnalysis | None,
    message: str,
    *,
    catalog_vocab: set[str] | None = None,
) -> bool:
    if not analysis or not analysis.search_catalog:
        return False
    mode = (analysis.search_mode or "").strip().lower()
    if mode in ("alpha", "gemma"):
        return False
    if mode == "beta":
        return True
    # Legacy analyses without search_mode: only problem-style uses embeddings.
    text = (message or "").strip()
    if _is_problem_style_query(text, analysis, catalog_vocab=catalog_vocab):
        return True
    return False


def _rerank_products_for_intent(
    client: Any,
    message: str,
    search_intent: str,
    products: list[dict[str, Any]],
    *,
    limit: int,
    model: str = "gpt-4.1",
) -> list[dict[str, Any]]:
    if len(products) <= 1:
        return products
    allowed_ids = {str(p.get("id")) for p in products if p.get("id")}
    lines = []
    for p in products[:20]:
        lines.append(
            f"- id={p.get('id')} | {p.get('name')} | audience={p.get('audience') or 'unknown'}"
            f" | category={p.get('category') or ''}"
        )
    prompt = (
        "Reorder product IDs best matching the customer intent. "
        "Return ONLY JSON: {\"product_ids\": [\"uuid\", ...]} using IDs from the list only. "
        "Do not invent IDs.\n\n"
        f"Customer message: {message}\n"
        f"Intent: {search_intent or 'shopping'}\n\n"
        "Products:\n" + "\n".join(lines)
    )
    try:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": "You rank catalog products for shopping intent. JSON only."},
                {"role": "user", "content": prompt},
            ],
            max_tokens=200,
            temperature=0,
            response_format={"type": "json_object"},
        )
        raw = response.choices[0].message.content or "{}"
        data = json.loads(raw)
        ordered = [str(x) for x in (data.get("product_ids") or []) if str(x) in allowed_ids]
        if not ordered:
            return products[:limit]
        by_id = {str(p.get("id")): p for p in products}
        reranked = [by_id[pid] for pid in ordered if pid in by_id]
        seen = set(ordered)
        for p in products:
            pid = str(p.get("id"))
            if pid not in seen:
                reranked.append(p)
        return reranked[:limit]
    except Exception:
        logger.debug("Intent rerank failed, using deterministic order", exc_info=True)
        return products[:limit]


def _pre_analyzer_filter_candidates(
    candidates: list[dict[str, Any]],
    analysis: QueryAnalysis | None,
    message: str,
    *,
    catalog_vocab: set[str] | None = None,
) -> list[dict[str, Any]]:
    exclude = _expand_exclude_title_terms(
        (analysis.exclude_title_terms if analysis else []) or []
    )
    wanted = wanted_audience_from_message(
        message,
        (analysis.search_intent if analysis else "") or "",
    )
    out: list[dict[str, Any]] = []
    for item in candidates:
        if _item_excluded_by_title_terms(item, exclude):
            continue
        if not _audience_matches_item(item, wanted):
            continue
        out.append(item)
    return out


def _resolve_variant_from_message_and_context(
    message: str,
    analysis: QueryAnalysis,
    shopping_context: dict[str, Any] | None,
) -> QueryAnalysis:
    """Carry variant from message when customer refers to a recent product."""
    if not analysis.refers_recent_product:
        return analysis
    hc, hs, hp = _heuristic_variant_from_message(message)
    if hc and not analysis.variant_color:
        analysis.variant_color = hc
    if hs and not analysis.variant_size:
        analysis.variant_size = hs
    if hp and not analysis.variant_cup_size:
        analysis.variant_cup_size = hp
    if shopping_context and shopping_context.get("last_shown_products"):
        if not analysis.product_search_terms:
            last = shopping_context.get("last_search") or {}
            prior_terms = last.get("product_search_terms") or last.get("beta_search_terms") or []
            if prior_terms:
                analysis.product_search_terms = list(prior_terms)
                analysis.beta_search_terms = list(prior_terms)
    return analysis


def _field_matches_word(word: str, field: str | None) -> bool:
    if not field:
        return False
    fl = field.lower().strip()
    wl = word.lower().strip()
    if not fl or not wl:
        return False
    return wl in fl or fl in wl


def _cup_matches(cup: str, *, cup_size: str | None, title: str = "") -> bool:
    """Match cup_size column, or a real band+cup / 'cup D' label in the title.

    The letter D inside Gold or EDP is not a cup.
    """
    if not cup:
        return True
    if _field_matches_word(cup, cup_size):
        return True
    return cup_in_title(cup, title)


def _audience_matches_item(item: dict[str, Any], wanted: str | None) -> bool:
    if not wanted:
        return True
    item_aud = (item.get("audience") or "").strip().lower()
    if not item_aud:
        return True
    if wanted == "women":
        return item_aud in ("women", "woman", "unisex")
    if wanted == "men":
        return item_aud in ("men", "man", "unisex")
    if wanted == "kids":
        return item_aud == "kids"
    return item_aud == wanted


def _variant_combo_score(p: Product, words: list[str]) -> int:
    """Multi-word AND match on variant fields (color/size/cup). Title search stays separate."""
    if len(words) < 2:
        return 0
    name_lower = (p.name or "").lower()
    for word in words:
        matched = word in name_lower
        if not matched:
            matched = any(
                _field_matches_word(word, val)
                for val in (p.color, p.size, p.cup_size, p.category)
            )
        if not matched:
            return 0
    color_hit = any(_field_matches_word(w, p.color) for w in words)
    size_hit = any(_field_matches_word(w, p.size) for w in words)
    cup_hit = any(_field_matches_word(w, p.cup_size) for w in words)
    variant_attr_hits = sum([color_hit, size_hit, cup_hit])
    if variant_attr_hits >= 2:
        return 175
    if variant_attr_hits == 1:
        return 120
    return 80


def _merge_product_candidates(*groups: list[Product]) -> list[Product]:
    seen: set[str] = set()
    out: list[Product] = []
    for group in groups:
        for p in group:
            pid = str(p.id)
            if pid in seen:
                continue
            seen.add(pid)
            out.append(p)
    return out


def _parse_query_analysis(raw: str) -> QueryAnalysis | None:
    text = (raw or "").strip()
    if not text:
        return None
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    terms = data.get("product_search_terms") or []
    if not isinstance(terms, list):
        terms = []
    terms = [str(t).strip() for t in terms if str(t).strip()]

    price_min = data.get("price_min")
    price_max = data.get("price_max")
    try:
        price_min = float(price_min) if price_min is not None else None
    except (TypeError, ValueError):
        price_min = None
    try:
        price_max = float(price_max) if price_max is not None else None
    except (TypeError, ValueError):
        price_max = None

    exclude = data.get("exclude_title_terms") or []
    if not isinstance(exclude, list):
        exclude = []
    exclude = [str(t).strip() for t in exclude if str(t).strip()]

    alpha = data.get("alpha_search_terms") or []
    if not isinstance(alpha, list):
        alpha = []
    alpha = [str(t).strip() for t in alpha if str(t).strip()]

    beta = data.get("beta_search_terms") or []
    if not isinstance(beta, list):
        beta = []
    beta = [str(t).strip() for t in beta if str(t).strip()]
    if not beta:
        beta = list(terms)

    beta_phrases = data.get("beta_search_phrases") or []
    if not isinstance(beta_phrases, list):
        beta_phrases = []
    beta_phrases = [str(t).strip() for t in beta_phrases if str(t).strip()]

    beta_mode = str(data.get("beta_match_mode") or "any").strip().lower()
    if beta_mode not in ("any", "all"):
        beta_mode = "any"

    return QueryAnalysis(
        search_docs=bool(data.get("search_docs", False)),
        search_catalog=bool(data.get("search_catalog", False)),
        product_search_terms=beta or terms,
        docs_query=str(data.get("docs_query") or "").strip(),
        refers_recent_product=bool(data.get("refers_recent_product", False)),
        showcase_all_products=bool(data.get("showcase_all_products", False)),
        category_filter=str(data.get("category_filter") or "").strip(),
        price_min=price_min,
        price_max=price_max,
        variant_color=str(data.get("variant_color") or "").strip(),
        variant_size=str(data.get("variant_size") or "").strip(),
        variant_cup_size=str(data.get("variant_cup_size") or "").strip(),
        search_intent=str(data.get("search_intent") or "").strip(),
        exclude_title_terms=exclude,
        alpha_search_terms=alpha,
        beta_search_terms=beta or terms,
        beta_match_mode=beta_mode,
        beta_search_phrases=beta_phrases,
        is_smalltalk=bool(data.get("is_smalltalk", False)),
        query_style=str(data.get("query_style") or "").strip().lower(),
    )



# Hard negatives contradict attached cards ("nothing found" + cards is a lie).
_NOT_FOUND_RE = re.compile(
    r"couldn'?t\s+find|could\s+not\s+find|can'?t\s+find|cannot\s+find|"
    r"unable\s+to\s+find|didn'?t\s+find|no\s+(?:exact\s+)?match|"
    r"we\s+don'?t\s+(?:carry|stock)",
    re.I,
)
# Softer wording ("we don't have that exact shade, but...") is deliberately not
# listed here: it is a valid partial-match answer and may ship with cards.


def _reply_says_not_found(text: str) -> bool:
    """True if the draft claims nothing was found (must not appear with cards)."""
    return bool(_NOT_FOUND_RE.search(text or ""))


def _filter_products_by_intent(
    products: list[dict[str, Any]],
    analysis: QueryAnalysis,
) -> list[dict[str, Any]]:
    """Drop only the rows the exclude terms disqualify, never the whole result set."""
    exclude = analysis.exclude_title_terms or []
    if not exclude:
        return list(products)
    return [p for p in products if not _item_excluded_by_title_terms(p, exclude)]


def _product_search_blob(product: dict[str, Any]) -> str:
    return " ".join(
        str(product.get(key) or "")
        for key in ("name", "category", "brand")
    )


def _vision_summary_from_media_context(context: str | None) -> str:
    if not context:
        return ""
    match = re.search(
        r"vision summary\):\s*(.+?)(?:\nCatalog search|\nWhatsApp|\Z)",
        context,
        re.I | re.S,
    )
    return (match.group(1).strip() if match else "").strip()


def _token_in_catalog_vocab(token: str, catalog_vocab: set[str]) -> bool:
    from app.services.catalog_cache_service import token_variants
    from app.services.catalog_query_plan import type_tokens_equivalent

    tl = (token or "").strip().lower()
    if len(tl) < 3:
        return False
    variants = set(token_variants(tl))
    if any(v in catalog_vocab for v in variants):
        return True
    return any(type_tokens_equivalent(tl, item) for item in catalog_vocab)


def _is_generic_image_anchor_token(
    token: str,
    *,
    product_type_vocab: set[str] | None,
    catalog_vocab: set[str],
) -> bool:
    """Marketing/audience tokens grounded in catalog but not product types."""
    from app.services.whatsapp_media_service import _token_matches_product_type_vocab

    tl = (token or "").strip().lower()
    if not tl or tl in _SEARCH_STOPWORDS:
        return True
    if product_type_vocab and _token_matches_product_type_vocab(tl, product_type_vocab):
        return False
    if not _token_in_catalog_vocab(tl, catalog_vocab):
        return True
    return bool(product_type_vocab)


def _extract_type_anchor_tokens(
    message: str,
    analysis: QueryAnalysis | None,
    *,
    catalog_vocab: set[str],
    catalog_colors: list[str] | None = None,
    distilled_query: str = "",
    product_type_vocab: set[str] | None = None,
) -> list[str]:
    """Product-type tokens from vision distill / analyze intent that this catalog may sell."""
    from app.services.catalog_query_plan import known_color_tokens
    from app.services.whatsapp_media_service import _token_matches_product_type_vocab

    if not catalog_vocab:
        return []

    color_parts = known_color_tokens(extra_colors=catalog_colors)
    msg_tokens = set(_message_content_words(message))

    def _collect(blob: str) -> list[str]:
        found: list[str] = []
        seen_local: set[str] = set()
        for token in re.findall(r"[a-z0-9]{3,}", (blob or "").lower()):
            if token in _SEARCH_STOPWORDS or token in color_parts or token in seen_local:
                continue
            if not _token_in_catalog_vocab(token, catalog_vocab):
                continue
            if _is_generic_image_anchor_token(
                token,
                product_type_vocab=product_type_vocab,
                catalog_vocab=catalog_vocab,
            ):
                continue
            seen_local.add(token)
            found.append(token)
        return found

    distilled_tokens = _collect(distilled_query or "")
    if distilled_tokens:
        type_distilled = [
            t for t in distilled_tokens
            if not product_type_vocab or _token_matches_product_type_vocab(t, product_type_vocab)
        ]
        if type_distilled:
            return type_distilled[:3]
        return distilled_tokens[:3]

    analyze_tokens: list[str] = []
    if analysis:
        analyze_blob = " ".join(
            [analysis.search_intent or ""]
            + [str(t) for t in (analysis.product_search_terms or [])]
            + [str(t) for t in (analysis.beta_search_terms or [])]
        )
        analyze_tokens = _collect(analyze_blob)

    if analyze_tokens:
        preferred = [t for t in analyze_tokens if t not in msg_tokens]
        if preferred:
            long_preferred = [t for t in preferred if len(t) >= 4]
            return (long_preferred or preferred)[:3]
        if len(msg_tokens) > 1:
            return analyze_tokens[:3]

    message_tokens = _collect(message or "")
    long_tokens = [t for t in message_tokens if len(t) >= 5 and t not in color_parts]
    if long_tokens:
        return long_tokens[:3]
    return message_tokens[:3]


def _reject_hits_without_type_anchor(
    products: list[dict[str, Any]],
    message: str,
    analysis: QueryAnalysis | None,
    *,
    catalog_vocab: set[str],
    catalog_colors: list[str] | None = None,
    distilled_query: str = "",
    product_type_vocab: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Drop individual hits that lack a required product-type anchor."""
    if not products or not catalog_vocab or not analysis:
        return products
    style = (analysis.query_style or "").strip().lower()
    if style in ("problem", "browse", "gift"):
        return products

    anchors = _extract_type_anchor_tokens(
        message,
        analysis,
        catalog_vocab=catalog_vocab,
        catalog_colors=catalog_colors,
        distilled_query=distilled_query,
        product_type_vocab=product_type_vocab,
    )
    if not anchors:
        return products

    kept = [
        p for p in products
        if any(_word_in_title(token, _product_search_blob(p)) for token in anchors)
    ]
    return kept


def _reject_hits_missing_query_type(
    products: list[dict[str, Any]],
    message: str,
    analysis: QueryAnalysis | None,
    *,
    catalog_vocab: set[str],
) -> list[dict[str, Any]]:
    """Drop a result set that matched only a colour/brand, not the product type.

    If the shopper named a type this catalog does not carry (bralette in a
    cosmetics store), do not return "white"/"whitening" creams. Engines are
    unchanged; this is a post-search guard.
    """
    if not products or not catalog_vocab:
        return products
    color = size = cup = None
    if analysis:
        style = (analysis.query_style or "").strip().lower()
        if style in ("problem", "browse", "gift"):
            return products
        color = (analysis.variant_color or "").strip() or None
        size = (analysis.variant_size or "").strip() or None
        cup = (analysis.variant_cup_size or "").strip() or None
    hc, hs, hp = _heuristic_variant_from_message(message)
    color = color or hc or None
    size = size or hs or None
    cup = cup or hp or None
    if color:
        from app.services.catalog_query_plan import ambiguous_color_is_product_form

        if ambiguous_color_is_product_form(color, message):
            color = None
    # Colour-only false positives: "white bralette" matching whitening cream.
    # Gift/problem queries ("perfume for her") name a type that may only appear
    # in search terms, not titles, and must not be wiped.
    if not color:
        return products
    type_words = _name_terms_for_variant_search(
        _message_content_words(message), color=color, size=size, cup=cup,
    )
    if not type_words:
        return products

    from app.services.catalog_cache_service import token_variants
    from app.services.catalog_query_plan import type_tokens_equivalent

    missing: list[str] = []
    for word in type_words:
        if len(word) < 3:
            continue
        variants = set(token_variants(word))
        if any(v in catalog_vocab for v in variants):
            continue
        if any(type_tokens_equivalent(word, item) for item in catalog_vocab):
            continue
        missing.append(word)
    if not missing:
        return products
    for token in missing:
        if not any(_word_in_title(token, _product_search_blob(p)) for p in products):
            return []
    return products


def _reply_lists_product_card_facts(text: str, products: list[dict[str, Any]]) -> bool:
    tl = (text or "").lower()
    for product in products:
        name = str(product.get("name") or "").strip()
        if len(name) >= 6:
            tokens = [t for t in re.findall(r"[a-z0-9]{4,}", name.lower()) if len(t) >= 4]
            if tokens and sum(1 for t in tokens[:4] if t in tl) >= 2:
                return True
        price = product.get("price")
        discount_price = product.get("discount_price")
        for candidate in (discount_price, price):
            if candidate is not None:
                try:
                    pv = float(candidate)
                    whole = str(int(pv))
                    if whole in tl.replace(",", ""):
                        return True
                except (TypeError, ValueError):
                    pass
    return False


def _apply_verification_guardrails(
    verification: ReplyVerification,
    *,
    draft: str,
    matched_products: list[dict[str, Any]],
    analysis: QueryAnalysis,
    kb_context: str = "",
    customer_message: str = "",
) -> ReplyVerification:
    matched_products = _filter_products_by_intent(matched_products, analysis)
    include_cards = verification.include_product_cards and bool(matched_products)
    final = (verification.final_reply or draft).strip() or draft

    # A weak knowledge base only silences the policy half of the answer. Product
    # cards come from the catalog, so they survive unless the draft invented policy.
    policy_suppressed = False
    if (
        analysis.search_docs
        and not _kb_supports_policy_query(kb_context)
        and _reply_contains_invented_policy(final)
    ):
        final = _KB_EMPTY_POLICY_REPLY
        policy_suppressed = True
        include_cards = False

    if include_cards:
        # Cards carry the verified product facts, so the draft may only add a
        # short intro. A mixed product+policy question is the exception: the
        # policy half comes from the knowledge base and must survive.
        kb_backed = analysis.search_docs and _kb_supports_policy_query(kb_context)
        unsafe_intro = _reply_says_not_found(final)
        if not kb_backed:
            unsafe_intro = unsafe_intro or (
                _reply_lists_product_card_facts(final, matched_products)
                or _reply_contains_invented_policy(final)
            )
        if unsafe_intro:
            final = _fallback_shop_intro(customer_message)

    # The search did return rows, so never answer with an empty-handed message.
    if analysis.search_catalog and matched_products and not policy_suppressed:
        if not include_cards:
            include_cards = True
        if _reply_says_not_found(final):
            final = _fallback_shop_intro(customer_message)

    return ReplyVerification(
        approved=verification.approved,
        final_reply=final,
        include_product_cards=include_cards,
    )


def _fallback_query_analysis(message: str, *, catalog_enabled: bool) -> QueryAnalysis:
    text = (message or "").strip()
    if catalog_enabled:
        vc, vs, vp = _heuristic_variant_from_message(text)
        terms = _name_terms_for_variant_search(
            re.findall(r"[a-z0-9]+", text.lower()),
            color=vc or None,
            size=vs or None,
            cup=vp or None,
        )
        return QueryAnalysis(
            search_catalog=True,
            search_docs=False,
            product_search_terms=terms,
            docs_query="",
            showcase_all_products=False,
            variant_color=vc,
            variant_size=vs,
            variant_cup_size=vp,
        )
    return QueryAnalysis(
        search_docs=True,
        search_catalog=False,
        product_search_terms=[],
        docs_query=text,
    )


def _recent_shown_products(
    db: Session,
    conversation_id: UUID,
    *,
    limit: int = 5,
) -> list[dict[str, str]]:
    rows = (
        db.query(ChatMessage)
        .filter(
            ChatMessage.conversation_id == conversation_id,
            ChatMessage.sender_type == "ai",
        )
        .order_by(ChatMessage.created_at.desc())
        .limit(12)
        .all()
    )
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for row in rows:
        products = row.products
        if not isinstance(products, list):
            continue
        for item in products:
            if not isinstance(item, dict):
                continue
            pid = str(item.get("id") or "").strip()
            name = str(item.get("name") or "").strip()
            if pid and pid not in seen:
                seen.add(pid)
                out.append({"id": pid, "name": name or "Product"})
            if len(out) >= limit:
                return out
    return out


def _recent_shown_product_ids(db: Session, conversation_id: UUID, *, limit: int = 5) -> list[str]:
    return [p["id"] for p in _recent_shown_products(db, conversation_id, limit=limit)]


def _analyze_customer_query(
    client: Any,
    message: str,
    *,
    recent_products: list[dict[str, str]],
    catalog_enabled: bool,
    catalog_hints: list[str] | None = None,
    catalog_categories: list[str] | None = None,
    catalog_profile_text: str = "",
    conversation_history: list[dict[str, str]] | None = None,
    shopping_context: dict[str, Any] | None = None,
    extra_context: str = "",
    model: str = "gpt-4.1",
) -> tuple[QueryAnalysis, int, int]:
    recent_block = ""
    if recent_products:
        names = ", ".join(f'"{p.get("name", "Product")}"' for p in recent_products[:5])
        recent_block = f"\nRecently shown products: {names}"

    session_block = ""
    if shopping_context and shopping_context.get("last_search"):
        session_block = f"\nSession last search: {json.dumps(shopping_context['last_search'], ensure_ascii=True)}"
    selected = (shopping_context or {}).get("selected_product") or {}
    if selected.get("name"):
        session_block += (
            f"\nProduct the customer already picked: \"{selected['name']}\" "
            "(treat \"it\" / \"this\" as this product)"
        )

    history_block = ""
    if conversation_history:
        lines = []
        for turn in conversation_history[-8:]:
            role = turn.get("role", "user")
            content = (turn.get("content") or "")[:400]
            if content:
                lines.append(f"{role}: {content}")
        if lines:
            history_block = "\nRecent conversation:\n" + "\n".join(lines)

    categories_block = ""
    if catalog_categories:
        categories_block = "\nCatalog categories (pick category_filter from this list):\n" + ", ".join(
            catalog_categories[:80]
        )

    profile_block = ""
    if catalog_profile_text:
        profile_block = f"\n{catalog_profile_text}\n"

    hints_block = ""
    if catalog_hints:
        hints_block = "\nRelevant catalog sample (ONLY pick terms from these rows):\n" + "\n".join(
            f"- {h}" for h in catalog_hints[:50]
        )
        hints_block += "\n(Full catalog is larger; sample above is message-relevant.)"

    extra_block = f"\n{extra_context.strip()}" if extra_context and extra_context.strip() else ""

    user_content = (
        f"Customer message: {message.strip()}{recent_block}{session_block}{history_block}"
        f"{profile_block}{categories_block}{hints_block}{extra_block}\n\n"
        f"Catalog connected: {'yes' if catalog_enabled else 'no'}"
    )
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": _QUERY_ANALYZE_PROMPT},
            {"role": "user", "content": user_content},
        ],
        max_tokens=400,
        temperature=0,
        response_format={"type": "json_object"},
    )
    usage = response.usage
    input_tokens = int(usage.prompt_tokens or 0) if usage else 0
    output_tokens = int(usage.completion_tokens or 0) if usage else 0
    parsed = _parse_query_analysis(response.choices[0].message.content or "")
    if parsed is None:
        logger.warning("query analysis parse failed, using fallback")
        return _fallback_query_analysis(message, catalog_enabled=catalog_enabled), input_tokens, output_tokens
    if catalog_enabled:
        parsed = _normalize_query_analysis(parsed)
    if not catalog_enabled:
        parsed.search_catalog = False
        parsed.showcase_all_products = False
        parsed.product_search_terms = []
        parsed.refers_recent_product = False
        parsed.category_filter = ""
        parsed.price_min = None
        parsed.price_max = None
        parsed.variant_color = ""
        parsed.variant_size = ""
        parsed.variant_cup_size = ""
        parsed.search_intent = ""
        parsed.exclude_title_terms = []
        parsed.alpha_search_terms = []
        parsed.beta_search_terms = []
        parsed.beta_search_phrases = []
        parsed.beta_match_mode = "any"
        if not parsed.search_docs:
            parsed.search_docs = True
            parsed.docs_query = message.strip()
    return parsed, input_tokens, output_tokens



def _score_product_match(
    p: Product,
    phrases: list[str],
    words: list[str],
) -> int:
    """Score by title, brand, size, meta keywords, then description."""
    name_score = _title_match_score(p.name or "", phrases, words)
    if name_score > 0:
        return _FIELD_SCORE_TITLE + name_score
    brand_score = _title_match_score(p.brand or "", phrases, words)
    if brand_score > 0:
        return _FIELD_SCORE_BRAND + brand_score
    size_score = _title_match_score(_size_text(p), phrases, words)
    if size_score > 0:
        return _FIELD_SCORE_SIZE + size_score
    meta_score = _title_match_score(p.meta_keywords or "", phrases, words)
    if meta_score > 0:
        return _FIELD_SCORE_META + meta_score
    desc_score = _title_match_score(p.description or "", phrases, words)
    if desc_score > 0:
        return _FIELD_SCORE_DESC + desc_score

    if len(words) >= 2:
        variant_score = _variant_combo_score(p, words)
        if variant_score > 0:
            return variant_score

    if len(words) == 1:
        word = words[0]
        for field in (p.color, p.size, p.cup_size):
            field_lower = (field or "").lower()
            if field_lower and word in field_lower:
                return 40

    return 0


def _normalize_query_analysis(analysis: QueryAnalysis) -> QueryAnalysis:
    """Trim and canonicalize analysis fields."""
    analysis.variant_color = (analysis.variant_color or "").strip()
    analysis.category_filter = (analysis.category_filter or "").strip()
    analysis.variant_size = (analysis.variant_size or "").strip()
    analysis.variant_cup_size = (analysis.variant_cup_size or "").strip()
    terms = [str(t).strip().lower() for t in (analysis.beta_search_terms or analysis.product_search_terms) if str(t).strip()]
    if not terms:
        terms = [str(t).strip().lower() for t in analysis.product_search_terms if str(t).strip()]
    analysis.product_search_terms = terms
    analysis.beta_search_terms = [
        str(t).strip().lower() for t in analysis.beta_search_terms if str(t).strip()
    ] or terms
    analysis.alpha_search_terms = [
        str(t).strip().lower() for t in analysis.alpha_search_terms if str(t).strip()
    ]
    analysis.search_intent = (analysis.search_intent or "").strip()
    analysis.exclude_title_terms = _expand_exclude_title_terms([
        str(t).strip().lower() for t in analysis.exclude_title_terms if str(t).strip()
    ])
    analysis.beta_search_phrases = [
        str(t).strip().lower() for t in analysis.beta_search_phrases if str(t).strip()
    ]
    mode = (analysis.beta_match_mode or "any").strip().lower()
    analysis.beta_match_mode = mode if mode in ("any", "all") else "any"
    if analysis.is_smalltalk:
        analysis.search_catalog = False
        analysis.search_docs = False
        analysis.showcase_all_products = False
        analysis.product_search_terms = []
        analysis.refers_recent_product = False
    return analysis


def _augment_search_terms_from_message(message: str, analysis: QueryAnalysis) -> QueryAnalysis:
    """Keep multi-word product terms from the customer message when LLM omits them."""
    if not analysis.search_catalog:
        return analysis
    text = (message or "").strip()
    if not text or _is_show_more_request(text) or _is_policy_only_request(text):
        return analysis
    # Long descriptive text has nothing to add here: merging its tokens would
    # bury the terms the analyze model picked out.
    if _message_is_descriptive_text(text):
        return analysis
    vc, vs, vp = _heuristic_variant_from_message(text)
    msg_terms = _name_terms_for_variant_search(
        re.findall(r"[a-z0-9]+", text.lower()),
        color=vc or None,
        size=vs or None,
        cup=vp or None,
    )
    if len(msg_terms) < 2:
        return analysis
    existing = [
        str(t).strip().lower()
        for t in (analysis.product_search_terms or analysis.beta_search_terms or [])
        if str(t).strip()
    ]
    merged = list(dict.fromkeys([*existing, *msg_terms]))
    if merged != existing:
        analysis.product_search_terms = merged
        analysis.beta_search_terms = merged
    return analysis


def _message_looks_like_question(message: str) -> bool:
    text = (message or "").strip()
    if "?" in text:
        return True
    return bool(
        re.match(
            r"^(how|what|when|where|why|who|can|could|would|should|is|are|do|does|did|will)\b",
            text,
            re.I,
        )
    )


def _should_skip_shop_intro_fast_path(
    message: str,
    *,
    routing_intent: str | None,
    has_kb: bool,
) -> bool:
    """Use full reply LLM instead of fixed intro + cards only."""
    routed = (routing_intent or "").strip().lower()
    if routed in ("support", "mixed"):
        return True
    if has_kb:
        return True
    return _message_looks_like_question(message)


def _enrich_query_analysis(
    message: str,
    analysis: QueryAnalysis,
    *,
    shopping_context: dict[str, Any] | None = None,
    catalog_enabled: bool = True,
    db: Session | None = None,
    catalog_id: UUID | None = None,
    project_id: UUID | None = None,
    routing_intent: str | None = None,
) -> QueryAnalysis:
    """Normalize LLM analysis and apply deterministic post-parse fixes."""
    analysis = _normalize_query_analysis(analysis)
    catalog_vocab = _catalog_vocabulary(db, catalog_id) if db is not None else None
    # A catalog with no secondary size dimension can still match cup from titles.
    if shopping_context and shopping_context.get("last_reply_mode") == "policy":
        if _message_looks_like_shopping(
            message, catalog_vocab=catalog_vocab
        ) and not _is_policy_only_request(message):
            analysis.search_docs = False
            analysis.docs_query = ""
    if _is_show_more_request(message) and shopping_context:
        last = shopping_context.get("last_search") or {}
        prior_terms = last.get("product_search_terms") or last.get("beta_search_terms") or []
        if prior_terms:
            analysis.search_catalog = True
            analysis.product_search_terms = list(prior_terms)
            analysis.beta_search_terms = list(prior_terms)
            if last.get("search_intent"):
                analysis.search_intent = str(last["search_intent"])
            if last.get("category_filter"):
                analysis.category_filter = str(last["category_filter"])
            if last.get("exclude_title_terms"):
                analysis.exclude_title_terms = list(last["exclude_title_terms"])
            if last.get("variant_color"):
                analysis.variant_color = str(last["variant_color"])
            if last.get("variant_size"):
                analysis.variant_size = str(last["variant_size"])
            if last.get("variant_cup_size"):
                analysis.variant_cup_size = str(last["variant_cup_size"])
    brands = _extract_brands_from_message(message, db=db, catalog_id=catalog_id)
    terms = list(analysis.product_search_terms or analysis.beta_search_terms or [])
    for brand in brands:
        if brand not in terms:
            terms.append(brand)
    if terms:
        analysis.product_search_terms = terms
        analysis.beta_search_terms = terms
    if not getattr(analysis, "search_mode", ""):
        from app.services.catalog_search_router import (
            apply_search_mode_to_analysis,
            classify_search_mode,
        )

        apply_search_mode_to_analysis(
            analysis,
            classify_search_mode(message, catalog_vocab=catalog_vocab),
        )
    analysis = _apply_shopping_fallback(
        message,
        analysis,
        catalog_enabled=catalog_enabled,
        db=db,
        catalog_id=catalog_id,
        project_id=project_id,
        routing_intent=routing_intent,
    )
    analysis = _apply_audience_hints(message, analysis)
    analysis = _resolve_variant_from_message_and_context(message, analysis, shopping_context)
    analysis = _augment_search_terms_from_message(message, analysis)
    return _normalize_query_analysis(analysis)


def _load_conversation_history(
    db: Session,
    conversation_id: UUID,
    *,
    limit: int = 10,
) -> list[dict[str, str]]:
    rows = (
        db.query(ChatMessage)
        .filter(ChatMessage.conversation_id == conversation_id)
        .order_by(ChatMessage.created_at.desc())
        .limit(limit)
        .all()
    )
    history: list[dict[str, str]] = []
    for row in reversed(rows):
        role = "customer" if row.sender_type == "customer" else "assistant"
        content = (row.body or "").strip()[:600]
        meta = row.media_metadata if isinstance(row.media_metadata, dict) else {}
        vision = str(meta.get("vision_summary") or "").strip()
        if vision:
            content = f"{content}\n[customer photo: {vision[:400]}]".strip()
        shown = _shown_product_names(row.products)
        if shown:
            # The card names never appear in the message body, so without this
            # the model cannot answer "the pink one" or "how much is the second".
            content = f"{content}\n[product cards shown: {shown}]".strip()
        if content:
            history.append({"role": role, "content": content})
    return history


def _shown_product_names(products: Any, *, limit: int = 5) -> str:
    if not isinstance(products, list):
        return ""
    names = [
        str(item.get("name") or "").strip()
        for item in products
        if isinstance(item, dict) and str(item.get("name") or "").strip()
    ]
    return ", ".join(names[:limit])


def _analysis_to_dict(
    analysis: QueryAnalysis,
    *,
    routing: dict[str, Any] | None = None,
) -> dict[str, Any]:
    out = {
        "search_intent": analysis.search_intent,
        "category_filter": analysis.category_filter,
        "product_search_terms": analysis.product_search_terms,
        "beta_search_terms": analysis.beta_search_terms,
        "exclude_title_terms": analysis.exclude_title_terms,
        "variant_color": analysis.variant_color,
        "variant_size": analysis.variant_size,
        "variant_cup_size": analysis.variant_cup_size,
        "search_mode": analysis.search_mode,
    }
    if routing:
        out["_routing"] = routing
    return out


def _log_shop_pipeline_trace(
    stage: str,
    *,
    message: str,
    analysis: QueryAnalysis | None = None,
    analyze_model: str = "",
    analyze_tokens: tuple[int, int] | None = None,
    search_message: str = "",
    matched_products: list[dict[str, Any]] | None = None,
    reply_text: str = "",
    reply_mode: str = "",
    project_id: UUID | None = None,
    catalog_id: UUID | None = None,
) -> None:
    """Structured INFO log for shop pipeline debugging (analyze -> mode -> search -> reply)."""
    parts = [f"SHOP_PIPELINE stage={stage}", f'query="{message[:120]}"']
    if project_id:
        parts.append(f"project_id={project_id}")
    if catalog_id:
        parts.append(f"catalog_id={catalog_id}")
    if search_message and search_message.strip().lower() != (message or "").strip().lower():
        parts.append(f'search_message="{search_message[:120]}"')
    if analyze_model:
        parts.append(f"analyze_model={analyze_model}")
    if analyze_tokens:
        parts.append(f"analyze_tokens_in={analyze_tokens[0]} analyze_tokens_out={analyze_tokens[1]}")
    if analysis:
        parts.append(f"search_mode={analysis.search_mode or 'none'}")
        parts.append(f"query_style={analysis.query_style or 'none'}")
        intent = (analysis.search_intent or "").strip()
        if intent:
            parts.append(f'search_intent="{intent[:160]}"')
        terms = analysis.product_search_terms or analysis.beta_search_terms or []
        if terms:
            parts.append(f"terms={terms[:8]}")
        if analysis.beta_search_phrases:
            parts.append(f"phrases={analysis.beta_search_phrases[:4]}")
        if analysis.exclude_title_terms:
            parts.append(f"exclude={analysis.exclude_title_terms[:6]}")
        variants = [
            v
            for v in (
                analysis.variant_color,
                analysis.variant_size,
                analysis.variant_cup_size,
            )
            if v
        ]
        if variants:
            parts.append(f"variants={variants}")
        parts.append(f"search_catalog={analysis.search_catalog}")
    if matched_products is not None:
        names = [str(p.get("name") or "")[:60] for p in matched_products[:5]]
        parts.append(f"matched_count={len(matched_products)}")
        if names:
            parts.append(f"matched_products={names}")
    if reply_mode:
        parts.append(f"reply_mode={reply_mode}")
    if reply_text:
        parts.append(f'reply="{reply_text[:180]}"')
    logger.info(" | ".join(parts))


def _item_color_matches(item: dict[str, Any], filter_color: str | None) -> bool:
    if not filter_color:
        return True
    if _word_in_title(filter_color, str(item.get("color") or "")):
        return True
    return _word_in_title(filter_color, str(item.get("name") or ""))


def _item_variant_matches(
    item: dict[str, Any],
    *,
    color: str | None,
    size: str | None,
    cup: str | None,
) -> bool:
    if not _item_color_matches(item, color):
        return False
    if cup and not _cup_matches(
        cup,
        cup_size=str(item.get("cup_size") or ""),
        title=str(item.get("name") or ""),
    ):
        return False
    if size:
        pseudo = type("_Row", (), {"size": item.get("size"), "name": item.get("name")})()
        if not _size_filter_matches(size, pseudo):
            return False
    return True


_FIELD_SCORE_TITLE = 4000
_FIELD_SCORE_BRAND = 3000
_FIELD_SCORE_SIZE = 2000
_FIELD_SCORE_META = 1500
_FIELD_SCORE_DESC = 1000


def _size_text(item: dict[str, Any] | Any) -> str:
    if isinstance(item, dict):
        return f"{item.get('size') or ''} {item.get('cup_size') or ''}".strip()
    return f"{getattr(item, 'size', '') or ''} {getattr(item, 'cup_size', '') or ''}".strip()


def _score_cache_item(
    item: dict[str, Any],
    *,
    phrases: list[str],
    words: list[str],
    exclude_terms: list[str],
) -> int:
    if _item_excluded_by_title_terms(item, exclude_terms):
        return -1
    name = str(item.get("name") or "")
    brand = str(item.get("brand") or "")
    size = _size_text(item)
    meta_keywords = str(item.get("meta_keywords") or "")
    description = str(item.get("description") or "")
    title_score = _title_match_score(name, phrases, words)
    if title_score > 0:
        return _FIELD_SCORE_TITLE + title_score
    brand_score = _title_match_score(brand, phrases, words) if brand else 0
    if brand_score > 0:
        return _FIELD_SCORE_BRAND + brand_score
    size_score = _title_match_score(size, phrases, words) if size else 0
    if size_score > 0:
        return _FIELD_SCORE_SIZE + size_score
    meta_score = _title_match_score(meta_keywords, phrases, words) if meta_keywords else 0
    if meta_score > 0:
        return _FIELD_SCORE_META + meta_score
    desc_score = _title_match_score(description, phrases, words) if description else 0
    if desc_score > 0:
        return _FIELD_SCORE_DESC + desc_score
    return -1


def _hydrate_product_ids(
    db: Session,
    catalog_id: UUID,
    product_ids: list[str],
    *,
    channel: str | None = None,
) -> list[dict[str, Any]]:
    if not product_ids:
        return []
    show_links = _catalog_show_links(db, catalog_id)
    uuids: list[UUID] = []
    for pid in product_ids:
        try:
            uuids.append(UUID(str(pid)))
        except (ValueError, TypeError):
            continue
    if not uuids:
        return []
    rows = (
        db.query(Product)
        .filter(
            Product.id.in_(uuids),
            Product.product_project_id == catalog_id,
            Product.is_active == True,
        )
        .all()
    )
    by_id = {str(p.id): _product_dict(p, show_links) for p in rows}
    ordered = [by_id[pid] for pid in product_ids if pid in by_id]
    return _attach_checkout_urls(db, catalog_id, ordered, channel=channel)


def _search_catalog_via_cache(
    db: Session,
    catalog_id: UUID,
    message: str,
    limit: int,
    *,
    channel: str | None = None,
    analysis: QueryAnalysis | None = None,
    search_terms: list[str] | None = None,
    client: Any | None = None,
    rotation_exclude: set[str] | None = None,
    strict_rotation: bool = False,
    restrict_ids: set[str] | None = None,
) -> list[dict[str, Any]]:
    from app.services.catalog_cache_service import (
        adaptive_candidate_cap,
        cache_rows_for_indices,
        collect_candidate_indices,
        ensure_catalog_cache,
    )

    cache = ensure_catalog_cache(db, catalog_id)
    if not cache.items:
        return []
    candidate_cap = adaptive_candidate_cap(len(cache.items), base=_CACHE_CANDIDATE_MAX)
    catalog_vocab = _catalog_vocabulary(db, catalog_id)

    analysis = _normalize_query_analysis(analysis) if analysis else QueryAnalysis()
    if search_terms and not (
        analysis.product_search_terms
        or analysis.beta_search_terms
        or analysis.alpha_search_terms
    ):
        analysis.product_search_terms = [
            str(t).strip().lower() for t in search_terms if str(t).strip()
        ]
        analysis.beta_search_terms = list(analysis.product_search_terms)
    variant_color, variant_size, variant_cup = _resolve_variant_filters(
        analysis, message, allow_secondary_size=_catalog_uses_cup_sizes(cache),
    )
    exclude_terms = analysis.exclude_title_terms or []
    by_id = {item.id: cache.row_dict(idx) for idx, item in enumerate(cache.items)}

    scored: list[tuple[int, str, dict[str, Any]]] = []
    phrases: list[str] = []
    words: list[str] = []

    llm_passes: tuple[bool, ...]
    mode = (analysis.search_mode or "").strip().lower()
    if mode in ("alpha", "gemma"):
        llm_passes = (False,)
    else:
        llm_passes = (False, True)
    for force_llm in llm_passes:
        phrases, words = _resolve_search_words(
            message,
            analysis,
            color=variant_color,
            size=variant_size,
            cup=variant_cup,
            force_llm_terms=force_llm,
            catalog_vocab=catalog_vocab,
        )
        if not words and not (variant_color or variant_size or variant_cup):
            if not restrict_ids:
                continue

        search_tokens = expand_search_tokens([*words, *phrases])
        search_tokens = expand_type_tokens(search_tokens, catalog_vocab)
        if restrict_ids:
            candidates = [by_id[pid] for pid in restrict_ids if pid in by_id]
        else:
            indices = collect_candidate_indices(
                cache,
                category_filter="",
                search_tokens=search_tokens,
                max_candidates=candidate_cap,
            )
            candidates = cache_rows_for_indices(cache, indices)

        scored = []
        for item in candidates:
            if analysis.price_min is not None:
                eff = _effective_price(item.get("price"), item.get("discount_price"))
                if eff is not None and eff < float(analysis.price_min):
                    continue
            if analysis.price_max is not None:
                eff = _effective_price(item.get("price"), item.get("discount_price"))
                if eff is not None and eff > float(analysis.price_max):
                    continue
            score = _score_cache_item(
                item,
                phrases=phrases,
                words=words,
                exclude_terms=exclude_terms,
            )
            if score >= 0:
                scored.append((score, str(item.get("id")), item))
            elif (
                restrict_ids
                and str(item.get("id")) in restrict_ids
                and not words
                and not phrases
            ):
                scored.append((1, str(item.get("id")), item))

        scored = _filter_by_best_title_tier(
            scored,
            phrases,
            words,
            get_title=lambda row: str(row[2].get("name") or ""),
            get_brand=lambda row: str(row[2].get("brand") or ""),
            get_size=lambda row: _size_text(row[2]),
            get_meta_keywords=lambda row: str(row[2].get("meta_keywords") or ""),
            get_description=lambda row: str(row[2].get("description") or ""),
        )
        if variant_color or variant_size or variant_cup:
            scored = [
                row for row in scored
                if _item_variant_matches(
                    row[2], color=variant_color, size=variant_size, cup=variant_cup,
                )
            ]
        if scored:
            break

    if not scored and restrict_ids:
        fallback = [by_id[pid] for pid in restrict_ids if pid in by_id]
        fallback = _pre_analyzer_filter_candidates(
            fallback, analysis, message, catalog_vocab=catalog_vocab,
        )
        if words or phrases:
            fallback = [
                item for item in fallback
                if _score_cache_item(
                    item,
                    phrases=phrases,
                    words=words,
                    exclude_terms=exclude_terms,
                ) >= 0
            ]
        if fallback:
            top_ids = [str(p.get("id")) for p in fallback[:limit] if p.get("id")]
            hydrated = _products_from_cache_ids(cache, top_ids)
            if hydrated:
                hydrated = _attach_checkout_urls(db, catalog_id, hydrated, channel=channel)
                return hydrated[:limit]

    if not scored:
        return []

    scored.sort(key=lambda x: (-x[0], x[1]))

    if scored:
        top_score = scored[0][0]
        if top_score < _FIELD_SCORE_META:
            return []
        strong = [row for row in scored if row[0] >= max(_FIELD_SCORE_META, int(top_score * 0.85))]
        scored = strong or scored[:1]

    if rotation_exclude:
        remaining = [row for row in scored if row[1] not in rotation_exclude]
        if remaining:
            scored = remaining
        elif strict_rotation:
            return []

    top_ids = [pid for _, pid, _ in scored[:limit]]
    if not top_ids:
        return []

    hydrated = _products_from_cache_ids(cache, top_ids)
    if not hydrated:
        return []

    hydrated = _attach_checkout_urls(db, catalog_id, hydrated, channel=channel)

    # Deterministic type/exclude guard (no LLM).
    hydrated = _pre_analyzer_filter_candidates(
        hydrated, analysis, message, catalog_vocab=catalog_vocab,
    )
    return hydrated[:limit]



def search_catalog_products(
    db: Session,
    catalog_id: UUID,
    message: str,
    limit: int = 5,
    *,
    channel: str | None = None,
    recent_product_ids: list[str] | None = None,
    search_terms: list[str] | None = None,
    refers_recent_product: bool = False,
    analysis: QueryAnalysis | None = None,
    client: Any | None = None,
    rotation_exclude: set[str] | None = None,
    strict_rotation: bool = False,
) -> list[dict[str, Any]]:
    """Cache-first deterministic search: score in memory, hydrate ids from DB."""
    if analysis:
        analysis = _normalize_query_analysis(analysis)
        if analysis.product_search_terms:
            search_terms = analysis.product_search_terms

    show_links = _catalog_show_links(db, catalog_id)

    # "That one / this product" shortcut: only return the recently-shown product
    # when the message has NO product words of its own AND NO variant. If the
    # customer added a variant ("that one in red", "in large") or named another
    # product, fall through to a real search so the variant/new query is honored.
    variant_color, variant_size, variant_cup = _resolve_variant_filters(
        analysis, message, allow_secondary_size=_catalog_allows_secondary_size(db, catalog_id),
    )
    msg_tokens = [
        t for t in re.findall(r"[a-z0-9]+", (message or "").lower())
        if t not in _SEARCH_STOPWORDS
    ]
    own_words = _name_terms_for_variant_search(
        msg_tokens, color=variant_color, size=variant_size, cup=variant_cup,
    )
    has_variant = bool(variant_color or variant_size or variant_cup)
    if refers_recent_product and recent_product_ids and not own_words and not has_variant:
        out: list[dict[str, Any]] = []
        for pid in recent_product_ids[:limit]:
            try:
                product = db.query(Product).filter(
                    Product.id == UUID(str(pid)),
                    Product.product_project_id == catalog_id,
                    Product.is_active == True,
                ).first()
            except (ValueError, TypeError):
                product = None
            if product:
                out.append(_product_dict(product, show_links))
        if out:
            return _attach_checkout_urls(db, catalog_id, out, channel=channel)
        return []

    semantic_ids: set[str] | None = None
    use_semantic = _should_use_semantic_search(
        analysis, message, catalog_vocab=_catalog_vocabulary(db, catalog_id),
    )
    if use_semantic:
        try:
            from app.services.catalog_embedding_service import query_catalog_embeddings

            ids = query_catalog_embeddings(
                catalog_id,
                message,
                search_intent=(analysis.search_intent if analysis else "") or "",
                top_k=80,
            )
            if ids:
                semantic_ids = set(ids)
        except Exception:
            logger.debug("Semantic catalog retrieval failed", exc_info=True)

    cache_results = _search_catalog_via_cache(
        db,
        catalog_id,
        message,
        limit,
        channel=channel,
        analysis=analysis,
        search_terms=search_terms,
        client=client,
        rotation_exclude=rotation_exclude,
        strict_rotation=strict_rotation,
        restrict_ids=semantic_ids,
    )
    if cache_results:
        if use_semantic and client and len(cache_results) > 1:
            cache_results = _rerank_products_for_intent(
                client,
                message,
                (analysis.search_intent if analysis else "") or "",
                cache_results,
                limit=limit,
            )
        cache_results = _reject_hits_missing_query_type(
            cache_results,
            message,
            analysis,
            catalog_vocab=_catalog_vocabulary(db, catalog_id),
        )
        if cache_results:
            return cache_results

    # Semantic candidates that failed keyword scoring must not end the search;
    # retry across the whole catalog before falling back to SQL.
    cache_results = _search_catalog_via_cache(
        db,
        catalog_id,
        message,
        limit,
        channel=channel,
        analysis=analysis,
        search_terms=search_terms,
        client=client,
        rotation_exclude=rotation_exclude,
        strict_rotation=strict_rotation,
    )
    if cache_results:
        return _reject_hits_missing_query_type(
            cache_results,
            message,
            analysis,
            catalog_vocab=_catalog_vocabulary(db, catalog_id),
        )

    return []


def _search_catalog_via_sql(
    db: Session,
    catalog_id: UUID,
    message: str,
    limit: int = 5,
    *,
    channel: str | None = None,
    search_terms: list[str] | None = None,
    analysis: QueryAnalysis | None = None,
    client: Any | None = None,
    rotation_exclude: set[str] | None = None,
    strict_rotation: bool = False,
) -> list[dict[str, Any]]:
    """Legacy SQL alpha/beta fallback when cache returns no matches."""
    show_links = _catalog_show_links(db, catalog_id)
    variant_color, variant_size, variant_cup = _resolve_variant_filters(
        analysis, message, allow_secondary_size=_catalog_allows_secondary_size(db, catalog_id),
    )
    alpha_phrases, alpha_words, beta_phrases, beta_words = _resolve_alpha_beta_terms(
        analysis,
        message,
        search_terms,
        color=variant_color,
        size=variant_size,
        cup=variant_cup,
    )
    alpha_raw = [*alpha_phrases, *alpha_words]
    beta_raw = [*beta_phrases, *beta_words]

    if not alpha_raw and not beta_raw and not (variant_color or variant_size or variant_cup):
        return []

    query = db.query(Product).filter(
        Product.product_project_id == catalog_id,
        Product.is_active == True,
    )

    if analysis:
        eff_price = _sql_effective_product_price()
        if analysis.price_min is not None:
            query = query.filter(eff_price >= analysis.price_min)
        if analysis.price_max is not None:
            query = query.filter(eff_price <= analysis.price_max)

    recall_limit = max(_RECALL_CANDIDATE_LIMIT, limit) if client else limit
    exclude_terms = analysis.exclude_title_terms if analysis else []
    beta_mode = _resolve_beta_match_mode(analysis, beta_phrases, beta_words)

    # Recall by TITLE only (no variant in SQL). We tier-rank first, then apply
    # the variant filter WITHIN the best tier so a missing variant can never
    # promote a lower-tier product (e.g. "acme widget red" must not return
    # unrelated red items when no red Acme widget exists).
    beta_matched: list[Product] = []
    if beta_raw:
        beta_matched = _sequential_product_search(
            query,
            name_terms=beta_raw,
            name_phrases=beta_phrases,
            color=None,
            size=None,
            cup_size=None,
            exclude_title_terms=exclude_terms,
            limit=recall_limit,
            beta_match_mode=beta_mode,
            use_beta_or=(beta_mode == "any"),
        )
        if not beta_matched and beta_mode == "all" and len(beta_words) > 1:
            beta_matched = _sequential_product_search(
                query,
                name_terms=beta_words,
                name_phrases=[],
                color=None,
                size=None,
                cup_size=None,
                exclude_title_terms=exclude_terms,
                limit=recall_limit,
                beta_match_mode="all",
                use_beta_or=False,
            )

    alpha_matched: list[Product] = []
    if alpha_raw:
        alpha_matched = _alpha_recall_search(
            query,
            name_terms=alpha_raw,
            name_phrases=alpha_phrases,
            color=None,
            size=None,
            cup_size=None,
            exclude_title_terms=exclude_terms,
            limit=recall_limit,
        )

    combined = _merge_product_candidates(beta_matched, alpha_matched)
    if not combined:
        return []

    # Deterministic tier ranking on the merged candidates (no LLM rerank).
    strict_phrases, strict_words = _strict_search_words(
        message, analysis, color=variant_color, size=variant_size, cup=variant_cup,
    )
    ranked = combined
    if strict_words:
        ranked = _filter_by_best_title_tier(
            combined,
            strict_phrases,
            strict_words,
            get_title=lambda p: p.name or "",
            get_brand=lambda p: p.brand or "",
            get_size=lambda p: _size_text(p),
            get_meta_keywords=lambda p: p.meta_keywords or "",
            get_description=lambda p: p.description or "",
        )
        ranked.sort(
            key=lambda p: (
                -_score_product_match(p, strict_phrases, strict_words),
                str(p.id),
            )
        )

    # Apply the variant filter within the best title tier.
    if variant_color or variant_size or variant_cup:
        ranked = [
            p for p in ranked
            if _product_variant_matches(
                p, color=variant_color, size=variant_size, cup=variant_cup,
            )
        ]
        if not ranked:
            return []

    items = [_product_dict(p, show_links) for p in ranked[: max(limit, limit + len(rotation_exclude or []))]]
    items = _pre_analyzer_filter_candidates(
        items, analysis, message, catalog_vocab=_catalog_vocabulary(db, catalog_id),
    )
    items = _apply_rotation_filter(
        items,
        rotation_exclude=rotation_exclude,
        strict_rotation=strict_rotation,
        limit=limit,
    )
    if not items:
        return []
    return _attach_checkout_urls(db, catalog_id, items, channel=channel)


def _apply_rotation_filter(
    products: list[dict[str, Any]],
    *,
    rotation_exclude: set[str] | None,
    strict_rotation: bool,
    limit: int,
) -> list[dict[str, Any]]:
    if not rotation_exclude:
        return products[:limit]
    remaining = [p for p in products if str(p.get("id")) not in rotation_exclude]
    if remaining:
        return remaining[:limit]
    if strict_rotation:
        return []
    return products[:limit]


def find_products_matching_message(
    db: Session,
    catalog_id: UUID,
    message: str,
    limit: int = 5,
    *,
    channel: str | None = None,
    recent_product_ids: list[str] | None = None,
    search_terms: list[str] | None = None,
    refers_recent_product: bool | None = None,
    analysis: QueryAnalysis | None = None,
) -> list[dict[str, Any]]:
    return search_catalog_products(
        db,
        catalog_id,
        message,
        limit=limit,
        channel=channel,
        recent_product_ids=recent_product_ids,
        search_terms=search_terms,
        refers_recent_product=bool(refers_recent_product),
        analysis=analysis,
    )


def _format_products_context_for_llm(items: list[dict[str, Any]]) -> str:
    if not items:
        return ""
    lines = []
    for p in items:
        price = p.get("price")
        currency = (p.get("currency") or "USD").upper()
        price_str = f"{price} {currency}" if price is not None else "price on request"
        desc = (p.get("description") or "").strip()
        if len(desc) > 280:
            desc = desc[:277].rsplit(" ", 1)[0] + "..."
        cat = (p.get("category") or "").strip()
        variant = _variant_label(p.get("color"), p.get("size"), p.get("cup_size"))
        line = f"- *{p.get('name', 'Product')}* ({price_str})"
        if variant:
            line += f" - {variant}"
        if cat:
            line += f" [{cat}]"
        if desc:
            line += f": {desc}"
        lines.append(line)
    return "Product catalog (live inventory):\n" + "\n".join(lines)


def _display_name(tenant: Tenant, project: Optional[ChatProject]) -> str:
    if project and project.company_name:
        return project.company_name
    return tenant.name or "our team"


def _agent_label(project: Optional[ChatProject]) -> str:
    if project and project.agent_name:
        return project.agent_name
    return "Support"


_RESPONSE_FORMAT_RULES = """
## Response rules (always follow)
- Use ONLY facts from the sources provided. Do not invent details.
- PRODUCT CATALOG section is the only source for product names, prices, and variants.
- KNOWLEDGE BASE section is for policies/FAQ only - never list products from KB text.
- When product cards will appear below your message: write ONLY 1-2 short intro sentences (no product names, no prices, no product bullet lists).
- Start with a short friendly line (optional: one simple emoji if appropriate).
- Use bullet lists only when product cards are NOT attached.
- Highlight key terms with *single asterisks*.
- Keep replies concise (about 80-200 words when no cards; 1-2 sentences when cards are attached).
- Never mention internal systems to the customer: no "catalog", "knowledge base", "database", "sources" or "search results". Speak as the store.
- If the sources lack the answer, say you'll check with the team and ask one useful question - never blame a missing record."""


def _store_language_rule(tenant: Tenant | None = None) -> str:
    """The store's reply language (blank = mirror whatever the customer used)."""
    from app.services.chat_locale_packs import label_for
    from app.services.store_locale import store_language

    lang = store_language(tenant)
    if not lang:
        return "Reply in the same language the customer used."
    return f"Reply in {label_for(lang)} unless the customer writes in another language."


def _base_system_prompt(tenant: Tenant, project: Optional[ChatProject]) -> str:
    if project and project.agent_system_prompt and str(project.agent_system_prompt).strip():
        return str(project.agent_system_prompt).strip()
    custom = getattr(tenant, "agent_system_prompt", None)
    if custom and str(custom).strip():
        return str(custom).strip()
    name = _display_name(tenant, project)
    agent = _agent_label(project)
    return f"""You are {agent}, a warm and helpful customer support agent for {name}.
Talk naturally like a real person in chat - friendly, concise, and reassuring.
{_store_language_rule(tenant)}
Answer using only the product and policy information provided in each message.
Never invent prices, policies, or product details."""


def _system_prompt(tenant: Tenant, project: Optional[ChatProject]) -> str:
    return _base_system_prompt(tenant, project) + _RESPONSE_FORMAT_RULES


def _smalltalk_should_nudge(message: str) -> bool:
    text = (message or "").strip()
    if not text or _FAREWELL_SMALLTALK_RE.match(text):
        return False
    return bool(_NUDGE_SMALLTALK_RE.match(text))


def _smalltalk_follow_up_hint(shopping_ctx: Any) -> str:
    if not shopping_ctx:
        return ""
    last_mode = (getattr(shopping_ctx, "last_reply_mode", "") or "").strip().lower()
    last_search = getattr(shopping_ctx, "last_search", None) or {}
    last_shown = getattr(shopping_ctx, "last_shown_products", None) or []
    if last_mode != "shop" and not last_shown:
        return ""
    intent = (last_search.get("search_intent") or "").strip()
    if intent:
        return (
            f"The customer was just shopping for: {intent}. "
            "Reply warmly, then ask one short follow-up (more options, size, color, or checkout help). "
            "Do not end the conversation."
        )
    if last_shown:
        names = ", ".join(
            str(p.get("name") or "Product") for p in last_shown[:2] if isinstance(p, dict)
        )
        if names:
            return (
                f"The customer was just shown: {names}. "
                "Reply warmly, then ask one short follow-up instead of closing the chat."
            )
    return ""


def _greeting_reply(tenant: Tenant, project: Optional[ChatProject]) -> str:
    name = _display_name(tenant, project)
    agent = _agent_label(project)
    return (
        f"Hi! I'm *{agent}* from {name}.\n\n"
        "How can I help you today?\n\n"
        "- Ask about our services or policies\n"
        "- Ask about any product by name\n"
        "- Type *live agent* if you need a human"
    )


def is_greeting(message: str) -> bool:
    return bool(_GREETING_RE.match(message.strip()))


def is_smalltalk(message: str) -> bool:
    """Short casual chat with no shopping or policy request."""
    text = (message or "").strip()
    if not text or is_greeting(text):
        return False
    if len(text.split()) > 6:
        return False
    return bool(_SMALLTALK_RE.match(text))


def _categories_by_relevance(categories: list[str] | None, query: str) -> list[str]:
    """Store categories, closest to what the customer asked for first.

    Listing whatever sorts first alphabetically answers a hairspray question
    with "we have after shave and baby oil", which reads like a broken bot.
    """
    items = [str(c).strip() for c in (categories or []) if str(c).strip()]
    query_tokens = set(_message_content_words(query))
    if not query_tokens:
        return items

    def related(a: str, b: str) -> bool:
        # "hairspray" belongs with "Hair Care"; a compound word the store does
        # not spell the same way should still find its shelf.
        if a == b:
            return True
        short, long_ = (a, b) if len(a) <= len(b) else (b, a)
        return len(short) >= 4 and long_.startswith(short)

    def overlap(category: str) -> int:
        tokens = re.findall(r"[a-z0-9]+", category.lower())
        return sum(
            1 for token in tokens if any(related(token, q) for q in query_tokens)
        )

    return sorted(items, key=lambda c: (-overlap(c), items.index(c)))


def _catalog_category_phrase(
    categories: list[str] | None,
    limit: int = 4,
    *,
    query: str = "",
) -> str:
    """Human list of real catalog categories, e.g. "Makeup, Hair Care and Skincare"."""
    names: list[str] = []
    seen: set[str] = set()
    for raw in _categories_by_relevance(categories, query):
        clean = str(raw).strip()
        key = clean.lower()
        if not clean or key in seen or key in {"uncategorized", "other", "others", "misc"}:
            continue
        seen.add(key)
        names.append(clean)
        if len(names) >= limit:
            break
    if not names:
        return ""
    if len(names) == 1:
        return names[0]
    return ", ".join(names[:-1]) + " and " + names[-1]


def _clarifying_reply(categories: list[str] | None, *, opener: str) -> str:
    """No-match reply: ask for a name/brand/size. Do not dump category lists."""
    return (
        f"{opener} Tell me the product name, brand or size you have in mind "
        "and I'll pull it up for you."
    )


def _generate_clarifying_reply(
    client: Any,
    tenant: Tenant,
    project: Optional[ChatProject],
    message: str,
    categories: list[str] | None,
    *,
    model: str = "gpt-4.1",
    opener: str = _NO_MATCH_OPENER,
) -> tuple[str, int, int]:
    """LLM version of the no-match reply, grounded in real catalog categories."""
    fallback = _clarifying_reply(categories, opener=opener)
    try:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        f"You are {_agent_label(project)}, a warm support agent for "
                        f"{_display_name(tenant, project)}. Nothing in the store matched "
                        "the customer's request. Reply in 1-2 short natural sentences: "
                        "say you could not find that, and ask one specific question "
                        "(a product name, brand, or size) to narrow it down. Do not list "
                        "unrelated categories. Never mention a catalog, database, knowledge "
                        "base or search system. No bullet lists."
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        f"Customer message: {(message or '').strip()}\n\n"
                        "Write the reply."
                    ),
                },
            ],
            max_tokens=120,
            temperature=0.5,
        )
        usage = response.usage
        text = (response.choices[0].message.content or "").strip()
        return (
            text or fallback,
            int(usage.prompt_tokens or 0) if usage else 0,
            int(usage.completion_tokens or 0) if usage else 0,
        )
    except Exception:
        logger.debug("clarifying reply generation failed", exc_info=True)
        return fallback, 0, 0


def _generate_unknown_answer_reply(
    client: Any,
    tenant: Tenant,
    project: Optional[ChatProject],
    message: str,
    *,
    model: str = "gpt-4.1",
) -> tuple[str, int, int]:
    """Reply for a question the store's knowledge base does not cover.

    The alternative is a canned line that reads the same for every question;
    this at least acknowledges what was asked and offers a way forward.
    """
    fallback = _KB_EMPTY_POLICY_REPLY
    try:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        f"You are {_agent_label(project)}, a warm support agent for "
                        f"{_display_name(tenant, project)}. The store has not documented "
                        "an answer to the customer's question, so you must not state one. "
                        "Reply in 1-2 short natural sentences: acknowledge exactly what "
                        "they asked, say you would rather have the team confirm it than "
                        "give wrong details, and tell them they can type 'live agent' to "
                        "reach someone. Never invent policies, timeframes, prices or "
                        "numbers. Never mention documentation, a knowledge base or search."
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        f"Customer message: {(message or '').strip()}\n\nWrite the reply."
                    ),
                },
            ],
            max_tokens=120,
            temperature=0.4,
        )
        usage = response.usage
        text = (response.choices[0].message.content or "").strip()
        if _reply_contains_invented_policy(text):
            return fallback, 0, 0
        return (
            text or fallback,
            int(usage.prompt_tokens or 0) if usage else 0,
            int(usage.completion_tokens or 0) if usage else 0,
        )
    except Exception:
        logger.debug("unknown-answer reply generation failed", exc_info=True)
        return fallback, 0, 0


def _generate_smalltalk_reply(
    client: Any,
    tenant: Tenant,
    project: Optional[ChatProject],
    message: str,
    conversation_history: list[dict[str, str]] | None = None,
    model: str = "gpt-4.1",
    *,
    follow_up_hint: str = "",
) -> tuple[str, int, int]:
    """Warm conversational reply with no catalog or KB context."""
    name = _display_name(tenant, project)
    agent = _agent_label(project)
    history_snippet = ""
    if conversation_history:
        history_snippet = "\nRecent conversation:\n" + "\n".join(
            f"{t['role']}: {t['content'][:200]}" for t in conversation_history[-4:]
        ) + "\n\n"
    tone_rules = (
        "Reply in 1-2 short natural sentences. "
        "Do not mention products, prices, or policies unless the customer asked. "
        "No bullet lists."
    )
    if follow_up_hint:
        tone_rules += (
            " The customer sent a brief acknowledgment after browsing products. "
            + follow_up_hint
        )
    response = client.chat.completions.create(
        model=model,
        messages=[
            {
                "role": "system",
                "content": (
                    f"You are {agent}, a warm friendly support agent for {name}. "
                    + tone_rules
                ),
            },
            {
                "role": "user",
                "content": (
                    f"{history_snippet}Customer message: {message.strip()}\n\n"
                    "Write a brief, natural reply."
                ),
            },
        ],
        max_tokens=120,
        temperature=0.5,
    )
    usage = response.usage
    input_tokens = int(usage.prompt_tokens or 0) if usage else 0
    output_tokens = int(usage.completion_tokens or 0) if usage else 0
    text = (response.choices[0].message.content or "").strip()
    if not text:
        text = "Happy to help! Let me know if you need anything else."
    return text, input_tokens, output_tokens


def wants_product_showcase(message: str) -> bool:
    text = (message or "").strip().lower()
    return text in ("products", "product", "catalog", "catalogue", "shop", "menu", "inventory")


def refers_to_recent_product(message: str) -> bool:
    return bool(
        re.search(
            r"\b(this|that|the)\s+product\b|\b(this|that)\s+one\b|\bthe\s+same\s+(product|one)\b|\bi\s+want\s+it\b",
            (message or "").strip(),
            re.I,
        )
    )


def should_search_catalog(message: str, *, recent_product_ids: list[str] | None = None) -> bool:
    """Legacy helper for tests; real routing is LLM-driven."""
    if wants_product_showcase(message):
        return False
    if refers_to_recent_product(message) and recent_product_ids:
        return True
    return len(_normalize_search_terms(re.findall(r"[a-z0-9]{2,}", (message or "").lower()))) > 0


_PRODUCT_CARD_LLM_NOTE = (
    "\n\nProduct cards will appear below your message. "
    "Do NOT list product names or prices in text - write only a brief intro (1-2 sentences)."
)


def _products_for_reply(
    db: Session,
    project: Optional[ChatProject],
    matched_products: list[dict[str, Any]],
    *,
    channel: str | None = None,
) -> list[dict[str, Any]]:
    if not project or not project.use_products_enabled or not project.product_project_id:
        return []
    if not matched_products:
        return []
    priced = matched_products
    try:
        from app.services.catalog_price_service import apply_live_prices_to_products

        priced = apply_live_prices_to_products(
            db, project.product_project_id, matched_products
        )
    except ImportError:
        logger.warning(
            "catalog_price_service unavailable; using catalog prices without live refresh"
        )
    except Exception:
        logger.warning(
            "Live price refresh failed; using catalog prices",
            exc_info=True,
        )
    return _attach_checkout_urls(
        db, project.product_project_id, priced, channel=channel
    )


def _project_kb_profile_context(project: Optional[ChatProject]) -> str:
    if not project:
        return ""
    md = (getattr(project, "kb_profile_markdown", None) or "").strip()
    if not md:
        return ""
    return (
        "PROJECT KNOWLEDGE PROFILE (canonical; prefer for service lists and company facts):\n"
        + md
    )


def _query_knowledge_base(
    kb: Any,
    tenant_id: str,
    query: str,
    project: Optional[ChatProject],
) -> str:
    """Pinecone KB for policies/FAQ only. Callers must set search_docs first;
    shopping-only replies never query this. Product facts come from the catalog."""
    if not query.strip():
        profile_only = _project_kb_profile_context(project)
        return profile_only
    chat_project_id = str(project.id) if project else None
    parts: list[str] = []
    profile = _project_kb_profile_context(project)
    if profile:
        parts.append(profile)
    results = kb.query_for_chat(
        tenant_id,
        query,
        top_k=5,
        knowledge_base_type="chat_support",
        chat_project_id=chat_project_id,
    )
    substantive = _kb_passages(results)
    if substantive:
        parts.append("\n\n".join(substantive))
    if project and project.use_products_enabled and project.product_project_id:
        eco = kb.query_for_chat(
            tenant_id,
            query,
            top_k=3,
            knowledge_base_type="ecommerce",
            product_project_id=str(project.product_project_id),
        )
        substantive_eco = _kb_passages(eco)
        if substantive_eco:
            parts.append("Store documentation:\n" + "\n\n".join(substantive_eco))
    return "\n\n".join(parts)


def _kb_passages(results: Any) -> list[str]:
    """Confident passages, or the best weak matches (up to CHAT_KB_MAX_PASSAGES)."""
    if not results:
        return []
    strong_thresh = _kb_strong_score()
    weak_thresh = _kb_weak_score()
    max_pass = _kb_max_passages()
    strong = [
        r.content
        for r in results
        if float(getattr(r, "score", 0) or 0) >= strong_thresh
    ]
    if strong:
        return strong[:max_pass]
    weak = sorted(
        results,
        key=lambda r: float(getattr(r, "score", 0) or 0),
        reverse=True,
    )
    picked = [
        r.content
        for r in weak
        if float(getattr(r, "score", 0) or 0) >= weak_thresh
    ]
    return picked[:max_pass]


def _persist_shopping_context(
    db: Session,
    conversation: ChatConversation | None,
    shopping_ctx: Any,
    *,
    analysis: QueryAnalysis | None = None,
    shown_products: list[dict[str, Any]] | None = None,
    reply_mode: str = "chat",
    analysis_dict: dict[str, Any] | None = None,
    search_key: str | None = None,
    paging_cycled: bool = False,
    selected_product: dict[str, Any] | None = None,
) -> None:
    if not conversation:
        return
    from app.services.chat_shopping_context import save_shopping_context, update_after_reply

    update_after_reply(
        shopping_ctx,
        analysis_dict=analysis_dict or (_analysis_to_dict(analysis) if analysis else None),
        shown_products=shown_products or [],
        reply_mode=reply_mode,
        search_key=search_key,
        paging_cycled=paging_cycled,
        selected_product=selected_product,
    )
    save_shopping_context(db, conversation, shopping_ctx)


def generate_support_reply(
    db: Session,
    tenant: Tenant,
    message: str,
    project: Optional[ChatProject] = None,
    *,
    channel: str | None = None,
    conversation_id: UUID | None = None,
    routing: Any | None = None,
    whatsapp_media_context: str | None = None,
    inbound_media_type: str | None = None,
    image_catalog_search: bool = False,
    customer_message_id: UUID | None = None,
) -> SupportChatReply:
    """Flow: understand (routing/variants) -> deterministic catalog search -> generate reply."""
    from app.services.chat_orchestrator.models import ChatRoutingDecision

    routing_intent: str | None = None
    routing_dict: dict[str, Any] | None = None
    if isinstance(routing, ChatRoutingDecision):
        routing_intent = routing.routing_intent
        routing_dict = routing.to_dict()

    text_in = message.strip()
    if not text_in:
        return SupportChatReply(text="Please send a message and I'll be happy to help.")

    if is_greeting(text_in):
        return SupportChatReply(text=_greeting_reply(tenant, project))

    if project:
        from app.services.chat_answer_cache import lookup_cached_answer

        cached = lookup_cached_answer(
            db,
            str(tenant.id),
            str(project.id),
            text_in,
            product_project_id=(
                str(project.product_project_id) if project.product_project_id else None
            ),
        )
        if cached:
            return SupportChatReply(text=cached, cache_hit=True)

    catalog_id = project.product_project_id if project and project.use_products_enabled else None
    from app.services.chat_model_service import resolve_analyze_model, resolve_reply_model

    project_id = project.id if project else None
    analyze_model = resolve_analyze_model(project_id)
    reply_model = resolve_reply_model(project_id)
    from app.services.catalog_cache_service import get_catalog_categories
    from app.services.chat_followup_service import (
        build_follow_up_reply,
        build_order_reply,
        classify_follow_up,
        detect_language_preference,
        parse_size_hint,
        select_ordered_product,
    )
    from app.services.chat_shopping_context import (
        get_conversation,
        increment_customer_message,
        load_shopping_context,
        paging_exclude_ids,
        paging_search_key,
        recent_products_from_context,
        save_shopping_context,
        update_after_reply,
    )

    conversation = get_conversation(db, conversation_id)
    shopping_ctx = load_shopping_context(conversation)
    if conversation:
        shopping_ctx = increment_customer_message(shopping_ctx)

    from app.services.store_locale import store_language

    store_lang = store_language(tenant)
    lang_pref = detect_language_preference(text_in)
    if lang_pref:
        shopping_ctx.preferred_language = lang_pref

    recent_product_ids: list[str] = []
    recent_products: list[dict[str, str]] = recent_products_from_context(shopping_ctx)
    if not recent_products and conversation_id:
        recent_products = _recent_shown_products(db, conversation_id)
    recent_product_ids = [p["id"] for p in recent_products]

    follow_kind = classify_follow_up(text_in)
    if follow_kind and catalog_id and conversation:
        if follow_kind == "language":
            fu = build_follow_up_reply(
                follow_kind,
                [],
                preferred_language=shopping_ctx.preferred_language or store_lang,
                tenant=tenant,
            )
            _persist_shopping_context(db, conversation, shopping_ctx, reply_mode="chat")
            return SupportChatReply(text=fu.text, reply_mode="chat")
        if follow_kind == "order" and recent_product_ids:
            hydrated = _hydrate_product_ids(
                db, catalog_id, recent_product_ids, channel=channel,
            )
            if hydrated:
                priced = _products_for_reply(db, project, hydrated, channel=channel)
                selected = select_ordered_product(
                    text_in,
                    priced,
                    previously_selected_id=str(
                        shopping_ctx.selected_product.get("id") or ""
                    ),
                )
                order = build_order_reply(
                    priced,
                    selected=selected,
                    preferred_language=(
                        shopping_ctx.preferred_language or lang_pref or store_lang
                    ),
                    tenant=tenant,
                )
                _persist_shopping_context(
                    db,
                    conversation,
                    shopping_ctx,
                    shown_products=order.products,
                    reply_mode=order.reply_mode,
                    selected_product=selected,
                )
                return SupportChatReply(
                    text=order.text,
                    products=order.products,
                    reply_mode=order.reply_mode,
                )
        if recent_product_ids and follow_kind in ("price", "photo", "size"):
            hydrated = _hydrate_product_ids(
                db, catalog_id, recent_product_ids, channel=channel,
            )
            if hydrated:
                pref_lang = shopping_ctx.preferred_language or lang_pref or store_lang
                size_hint = parse_size_hint(text_in) if follow_kind == "size" else None
                fu = build_follow_up_reply(
                    follow_kind,
                    hydrated,
                    preferred_language=pref_lang,
                    size_hint=size_hint,
                    tenant=tenant,
                )
                priced = _products_for_reply(
                    db, project, fu.products, channel=channel,
                )
                _persist_shopping_context(
                    db,
                    conversation,
                    shopping_ctx,
                    shown_products=priced,
                    reply_mode=fu.reply_mode,
                )
                return SupportChatReply(text=fu.text, products=priced, reply_mode=fu.reply_mode)

    catalog_vocab = _catalog_vocabulary(db, catalog_id) if catalog_id else set()
    if _is_vague_more_info_request(text_in, catalog_vocab=catalog_vocab):
        _persist_shopping_context(db, conversation, shopping_ctx, reply_mode="chat")
        return SupportChatReply(text=_VAGUE_MORE_INFO_REPLY)

    catalog_categories = (
        get_catalog_categories(catalog_id, db=db) if catalog_id else []
    )

    if _is_price_only_message(text_in):
        try:
            from app.utils.openai_client import openai_client

            client = openai_client()
            price_text, p_in, p_out = _generate_clarifying_reply(
                client,
                tenant,
                project,
                text_in,
                catalog_categories,
                model=reply_model,
                opener=_PRICE_ONLY_OPENER,
            )
            _persist_shopping_context(db, conversation, shopping_ctx, reply_mode="chat")
            return SupportChatReply(
                text=price_text,
                input_tokens=p_in,
                output_tokens=p_out,
            )
        except Exception:
            logger.debug("price-only LLM reply failed", exc_info=True)
        _persist_shopping_context(db, conversation, shopping_ctx, reply_mode="chat")
        return SupportChatReply(
            text=_clarifying_reply(catalog_categories, opener=_PRICE_ONLY_OPENER)
        )

    search_message = text_in
    image_distilled_query = ""
    if catalog_id:
        from app.services.catalog_dictionary_service import (
            expand_message_for_catalog_search,
            match_except_niche,
        )

        except_niche = match_except_niche(text_in, catalog_id)
        if except_niche:
            _persist_shopping_context(db, conversation, shopping_ctx, reply_mode="chat")
            label = except_niche.strip().title()
            return SupportChatReply(
                text=(
                    f"We don't carry {label} in this store. "
                    "Tell me the product name or type you're looking for and I'll search our catalog."
                ),
            )
        search_message = expand_message_for_catalog_search(text_in, catalog_id)

    from app.services.catalog_search_router import (
        classify_search_mode_from_analysis,
        apply_search_mode_to_analysis,
    )

    conversation_history: list[dict[str, str]] = (
        _load_conversation_history(db, conversation_id) if conversation_id else []
    )

    try:
        from app.utils.openai_client import openai_client
        from app.services.catalog_cache_service import (
            format_catalog_profile_for_llm,
            get_catalog_profile,
        )

        client = None
        extra_context_parts: list[str] = []
        profile_text = ""
        catalog_hints: list[str] = []
        total_in = 0
        total_out = 0

        if is_smalltalk(text_in):
            client = openai_client()
            nudge_hint = ""
            if _smalltalk_should_nudge(text_in):
                nudge_hint = _smalltalk_follow_up_hint(shopping_ctx)
            smalltalk_text, total_in, total_out = _generate_smalltalk_reply(
                client,
                tenant,
                project,
                text_in,
                conversation_history,
                model=reply_model,
                follow_up_hint=nudge_hint,
            )
            if conversation:
                update_after_reply(
                    shopping_ctx,
                    analysis_dict={"is_smalltalk": True},
                    shown_products=[],
                    reply_mode="chat",
                )
                save_shopping_context(db, conversation, shopping_ctx)
            return SupportChatReply(
                text=smalltalk_text,
                products=[],
                input_tokens=total_in,
                output_tokens=total_out,
            )

        if catalog_id and (
            wants_product_showcase(text_in)
            or (search_message or "").strip().lower() in {"products", "product", "catalog", "catalogue", "shop", "menu", "inventory"}
        ):
            analysis = QueryAnalysis(
                search_catalog=True,
                search_docs=False,
                showcase_all_products=True,
                query_style="browse",
                search_mode="alpha",
            )
        elif catalog_id:
            client = openai_client()
            profile_text = format_catalog_profile_for_llm(
                get_catalog_profile(catalog_id, db=db)
            )
            from app.services.catalog_dictionary_service import format_dictionary_for_llm

            dict_block = format_dictionary_for_llm(catalog_id)
            if dict_block:
                profile_text = f"{profile_text}\n{dict_block}".strip()
            catalog_hints = _catalog_hints_for_message(db, catalog_id, search_message)
            if project:
                try:
                    from app.services.chat_analyze_context_service import (
                        build_analyze_context_pack,
                    )

                    analyze_pack = build_analyze_context_pack(
                        db,
                        project.id,
                        catalog_id=catalog_id,
                        customer_phone=(
                            (conversation.customer_phone or "").strip()
                            if conversation
                            else None
                        ),
                        channel=channel,
                    )
                    if analyze_pack:
                        extra_context_parts.append(analyze_pack)
                except Exception:
                    logger.debug("analyze context pack failed", exc_info=True)
                if shopping_ctx.hot_lead and shopping_ctx.hot_lead_score >= 70:
                    extra_context_parts.append(
                        f"High-intent customer (hybrid score {shopping_ctx.hot_lead_score:.0f}/100). "
                        "Be extra helpful, confirm sizes/needs, and offer to connect with a team member if useful."
                    )

            analysis, total_in, total_out = _analyze_customer_query(
                client,
                search_message,
                recent_products=recent_products,
                catalog_enabled=True,
                catalog_hints=catalog_hints,
                catalog_categories=catalog_categories,
                catalog_profile_text=profile_text,
                conversation_history=conversation_history,
                shopping_context=shopping_ctx.to_dict(),
                extra_context="\n\n".join(extra_context_parts),
                model=analyze_model,
            )
            search_mode = classify_search_mode_from_analysis(analysis, search_message)
            search_mode = _whatsapp_image_search_mode(
                search_mode,
                inbound_media_type=inbound_media_type,
                image_catalog_search=image_catalog_search,
            )
            apply_search_mode_to_analysis(analysis, search_mode)
            analysis = _enrich_query_analysis(
                search_message,
                analysis,
                shopping_context=shopping_ctx.to_dict(),
                catalog_enabled=True,
                db=db,
                catalog_id=catalog_id,
                project_id=project_id,
                routing_intent=routing_intent,
            )
            if (
                image_catalog_search
                and (inbound_media_type or "").strip().lower() == "image"
                and catalog_id
            ):
                from app.services.catalog_brand_service import list_catalog_brands
                from app.services.whatsapp_media_service import merge_image_search_with_analysis

                image_vocab = _catalog_vocabulary(db, catalog_id)
                image_brands = list_catalog_brands(db, catalog_id)
                image_type_vocab = _catalog_product_type_vocabulary(db, catalog_id)
                image_distilled_query = _load_image_distilled_query(db, customer_message_id)
                vision_desc = _vision_summary_from_media_context(whatsapp_media_context)
                merged_search = merge_image_search_with_analysis(
                    search_message,
                    analysis,
                    catalog_vocab=image_vocab,
                    catalog_brands=image_brands,
                    vision_description=vision_desc,
                    product_type_vocab=image_type_vocab,
                    distilled_query=image_distilled_query,
                )
                if merged_search.strip().lower() != (search_message or "").strip().lower():
                    search_message = merged_search.strip()
                    analysis = _enrich_query_analysis(
                        search_message,
                        analysis,
                        shopping_context=shopping_ctx.to_dict(),
                        catalog_enabled=True,
                        db=db,
                        catalog_id=catalog_id,
                        project_id=project_id,
                        routing_intent=routing_intent,
                    )
                if customer_message_id:
                    from app.services.chat_conversation_service import update_message_media_metadata

                    update_message_media_metadata(
                        db,
                        customer_message_id,
                        {
                            "search_query_after_analyze": search_message.strip()[:500],
                            "search_intent": (analysis.search_intent or "")[:500],
                        },
                    )
            _log_shop_pipeline_trace(
                "llm_analyze",
                message=text_in,
                analysis=analysis,
                analyze_model=analyze_model,
                analyze_tokens=(total_in, total_out),
                search_message=search_message,
                project_id=project_id,
                catalog_id=catalog_id,
            )
        else:
            client = openai_client()
            analysis, total_in, total_out = _analyze_customer_query(
                client,
                search_message,
                recent_products=recent_products,
                catalog_enabled=False,
                catalog_hints=[],
                catalog_categories=[],
                catalog_profile_text="",
                conversation_history=conversation_history,
                shopping_context=shopping_ctx.to_dict(),
                extra_context="",
                model=analyze_model,
            )
        if analysis.is_smalltalk:
            if client is None:
                client = openai_client()
            nudge_hint = ""
            if _smalltalk_should_nudge(text_in):
                nudge_hint = _smalltalk_follow_up_hint(shopping_ctx)
            smalltalk_text, st_in, st_out = _generate_smalltalk_reply(
                client,
                tenant,
                project,
                text_in,
                conversation_history,
                model=reply_model,
                follow_up_hint=nudge_hint,
            )
            total_in += st_in
            total_out += st_out
            if conversation:
                update_after_reply(
                    shopping_ctx,
                    analysis_dict={"is_smalltalk": True},
                    shown_products=[],
                    reply_mode="chat",
                )
                save_shopping_context(db, conversation, shopping_ctx)
            return SupportChatReply(
                text=smalltalk_text,
                products=[],
                input_tokens=total_in,
                output_tokens=total_out,
            )

        matched_products: list[dict[str, Any]] = []
        kb_context = ""
        catalog_context = ""
        page_key = ""
        paging_cycled = False

        if catalog_id:
            if analysis.showcase_all_products or wants_product_showcase(text_in):
                matched_products = load_project_products(db, catalog_id, channel=channel)
                if not matched_products:
                    return SupportChatReply(
                        text="We don't have products in our catalog yet. Ask me about our *services*!",
                        input_tokens=total_in,
                        output_tokens=total_out,
                    )
                page_key = "showcase"
                paging_cycled = True
                catalog_context = _format_products_context_for_llm(matched_products)
            elif analysis.search_catalog:
                result_limit = _search_result_limit(analysis, text_in)
                refers_recent = _should_skip_rotation(text_in, analysis)
                page_key = paging_search_key(
                    terms=analysis.product_search_terms or analysis.beta_search_terms,
                    color=analysis.variant_color,
                    size=analysis.variant_size,
                    cup=analysis.variant_cup_size,
                    category=analysis.category_filter,
                    intent=analysis.search_intent,
                )
                exclude_rotation = paging_exclude_ids(
                    shopping_ctx, page_key, refers_recent=refers_recent,
                )
                paging_cycled = False
                search_terms_override = analysis.product_search_terms
                search_message_override = search_message
                use_image_fallback = (
                    image_catalog_search
                    and (inbound_media_type or "").strip().lower() == "image"
                )
                if use_image_fallback:
                    if not image_distilled_query:
                        image_distilled_query = _load_image_distilled_query(
                            db, customer_message_id,
                        )
                    matched_products, analysis, search_message_override = (
                        _search_catalog_image_with_fallback(
                            db,
                            catalog_id,
                            search_message_override,
                            limit=result_limit,
                            channel=channel,
                            recent_product_ids=recent_product_ids,
                            refers_recent_product=analysis.refers_recent_product,
                            analysis=analysis,
                            client=client,
                            rotation_exclude=exclude_rotation,
                            strict_rotation=True,
                            project_id=project_id,
                            shopping_context=shopping_ctx.to_dict(),
                            routing_intent=routing_intent,
                            distilled_query=image_distilled_query,
                        )
                    )
                else:
                    matched_products = search_catalog_products(
                        db,
                        catalog_id,
                        search_message_override,
                        limit=result_limit,
                        channel=channel,
                        recent_product_ids=recent_product_ids,
                        search_terms=search_terms_override,
                        refers_recent_product=analysis.refers_recent_product,
                        analysis=analysis,
                        client=client,
                        rotation_exclude=exclude_rotation,
                        strict_rotation=True,
                    )
                if exclude_rotation:
                    matched_products = [
                        p for p in matched_products
                        if str(p.get("id")) not in exclude_rotation
                    ]
                if not matched_products and exclude_rotation:
                    paging_cycled = True
                    matched_products = search_catalog_products(
                        db,
                        catalog_id,
                        search_message_override,
                        limit=result_limit,
                        channel=channel,
                        recent_product_ids=recent_product_ids,
                        search_terms=search_terms_override,
                        refers_recent_product=analysis.refers_recent_product,
                        analysis=analysis,
                        client=client,
                        rotation_exclude=None,
                        strict_rotation=False,
                    )
                if _is_show_more_request(text_in) and not matched_products:
                    paging_cycled = True
                matched_products = _filter_products_by_intent(matched_products, analysis)
                catalog_context = _format_products_context_for_llm(matched_products)
                _log_shop_pipeline_trace(
                    "catalog_search",
                    message=text_in,
                    analysis=analysis,
                    search_message=search_message,
                    matched_products=matched_products,
                    project_id=project_id,
                    catalog_id=catalog_id,
                )
                if customer_message_id and (
                    image_catalog_search
                    or (inbound_media_type or "").strip().lower() in ("image", "audio")
                ):
                    from app.services.chat_conversation_service import update_message_media_metadata

                    update_message_media_metadata(
                        db,
                        customer_message_id,
                        {
                            "search_query_final": (search_message_override or search_message)[
                                :500
                            ],
                            "matched_count": len(matched_products or []),
                        },
                    )

            if analysis.search_docs:
                from app.services.knowledge_base import KnowledgeBaseService

                kb = KnowledgeBaseService()
                kb_context = _query_knowledge_base(
                    kb,
                    str(tenant.id),
                    analysis.docs_query or text_in,
                    project,
                )
        elif not catalog_id:
            from app.services.knowledge_base import KnowledgeBaseService

            kb = KnowledgeBaseService()
            kb_context = _query_knowledge_base(
                kb,
                str(tenant.id),
                analysis.docs_query or text_in,
                project,
            )

        reply_products = _products_for_reply(
            db, project, matched_products, channel=channel
        )

        # Three outcomes for a knowledge-base question, not two: the KB answers
        # it, the KB has related material the model can answer from, or the KB
        # has nothing - and that last case still deserves a real reply.
        if (
            analysis.search_docs
            and not analysis.search_catalog
            and not _kb_has_content(kb_context)
        ):
            if client is None:
                client = openai_client()
            final_text, kb_in, kb_out = _generate_unknown_answer_reply(
                client,
                tenant,
                project,
                text_in,
                model=reply_model,
            )
            total_in += kb_in
            total_out += kb_out
            if conversation:
                update_after_reply(
                    shopping_ctx,
                    analysis_dict=_analysis_to_dict(analysis, routing=routing_dict),
                    shown_products=[],
                    reply_mode="policy",
                )
                save_shopping_context(db, conversation, shopping_ctx)
            return SupportChatReply(
                text=final_text,
                products=[],
                input_tokens=total_in,
                output_tokens=total_out,
            )

        if client is None:
            client = openai_client()
        if not conversation_history and conversation_id:
            conversation_history = _load_conversation_history(db, conversation_id)

        gen_kb = kb_context if analysis.search_docs else ""
        if reply_products and not gen_kb and not _should_skip_shop_intro_fast_path(
            text_in,
            routing_intent=routing_intent,
            has_kb=bool(gen_kb),
        ):
            final_text = _fallback_shop_intro(text_in)
            verification = ReplyVerification(
                approved=True,
                final_reply=final_text,
                include_product_cards=True,
            )
            final_products = reply_products
            if conversation:
                reply_mode = "shop"
                update_after_reply(
                    shopping_ctx,
                    analysis_dict=_analysis_to_dict(analysis, routing=routing_dict),
                    shown_products=final_products,
                    reply_mode=reply_mode,
                    search_key=page_key or None,
                    paging_cycled=paging_cycled,
                )
                save_shopping_context(db, conversation, shopping_ctx)
            _log_shop_pipeline_trace(
                "reply",
                message=text_in,
                analysis=analysis,
                matched_products=final_products,
                reply_text=final_text,
                reply_mode="shop",
                project_id=project_id,
                catalog_id=catalog_id,
            )
            return SupportChatReply(
                text=final_text,
                products=final_products,
                input_tokens=total_in,
                output_tokens=total_out,
            )

        context_parts = []
        if catalog_context:
            context_parts.append(
                "PRODUCT CATALOG (only source for product cards - use for shopping facts):\n"
                + catalog_context
            )
        if gen_kb:
            context_parts.append(
                "KNOWLEDGE BASE (policies/FAQ only - do NOT invent products from this):\n"
                + gen_kb
            )
        if whatsapp_media_context and whatsapp_media_context.strip():
            context_parts.append(
                "WHATSAPP MEDIA CONTEXT (support only - do NOT use for product search):\n"
                + whatsapp_media_context.strip()
            )
        context = "\n\n---\n\n".join(context_parts)

        card_note = _PRODUCT_CARD_LLM_NOTE if reply_products else ""
        shop_note = ""
        if catalog_id and analysis.search_catalog and not reply_products:
            shop_note = (
                "\n\nNo matching products were found. Reply in 1-2 warm natural sentences: "
                "say you could not find an exact match for what they asked, then ask one "
                "specific follow-up (a name, brand, or size). Do not list unrelated store "
                "categories. Never mention catalog, database, or search."
            )
        elif _is_show_more_request(text_in) and not reply_products:
            shop_note = (
                "\n\nThe customer asked for more options but there are no additional matches. "
                "Reply warmly and suggest a different product name or more detail about what they need."
            )
        elif reply_products and (
            analysis.showcase_all_products or wants_product_showcase(text_in)
        ):
            shop_note = (
                f"\n\nThe customer wants to browse {_display_name(tenant, project)}. "
                "Write a warm welcome intro (1-2 sentences) before the product cards."
            )
        reply_max_tokens = 150 if reply_products and not analysis.search_docs else 450
        history_snippet = ""
        if conversation_history:
            history_snippet = "\nRecent conversation:\n" + "\n".join(
                f"{t['role']}: {t['content'][:300]}" for t in conversation_history[-8:]
            ) + "\n\n"
        interpreted = ""
        if search_message and search_message.strip().lower() != (text_in or "").strip().lower():
            interpreted = f"\nInterpreted as: {search_message}"
        gen_response = client.chat.completions.create(
            model=reply_model,
            messages=[
                {"role": "system", "content": _system_prompt(tenant, project)},
                {
                    "role": "user",
                    "content": (
                        f"{history_snippet}"
                        f"Customer intent: catalog={analysis.search_catalog}, docs={analysis.search_docs}, "
                        f"search_intent={analysis.search_intent or 'none'}, "
                        f"terms={analysis.product_search_terms or 'none'}, "
                        f"exclude_title_terms={analysis.exclude_title_terms or 'none'}, "
                        f"variant_color={analysis.variant_color or 'none'}, "
                        f"variant_size={analysis.variant_size or 'none'}, "
                        f"variant_cup={analysis.variant_cup_size or 'none'}\n\n"
                        f"Sources (use only these facts):\n{context}\n\n"
                        f"Customer message: {text_in}{interpreted}{card_note}{shop_note}\n\n"
                        "Write the reply using the response rules."
                    ),
                },
            ],
            max_tokens=reply_max_tokens,
            temperature=0.2,
        )
        draft = gen_response.choices[0].message.content or "I couldn't generate a response. Please try again."
        gen_usage = gen_response.usage
        total_in += int(gen_usage.prompt_tokens or 0) if gen_usage else 0
        total_out += int(gen_usage.completion_tokens or 0) if gen_usage else 0

        # Deterministic reply decision (no LLM validator). When product cards are
        # attached, guardrails force a short intro and drop any wrong-type cards.
        verification = ReplyVerification(
            approved=True,
            final_reply=draft,
            include_product_cards=bool(matched_products),
        )
        verification = _apply_verification_guardrails(
            verification,
            draft=draft,
            matched_products=matched_products,
            analysis=analysis,
            kb_context=kb_context,
            customer_message=text_in,
        )

        final_text = verification.final_reply or draft
        if analysis.search_docs and not _kb_supports_policy_query(kb_context):
            final_text = _strip_invented_policy_from_reply(final_text)

        final_products = reply_products if verification.include_product_cards and matched_products else []

        if not verification.include_product_cards:
            final_products = []

        if conversation:
            reply_mode = "policy" if analysis.search_docs and not analysis.search_catalog else "shop"
            update_after_reply(
                shopping_ctx,
                analysis_dict=_analysis_to_dict(analysis, routing=routing_dict),
                shown_products=final_products,
                reply_mode=reply_mode,
                search_key=page_key or None,
                paging_cycled=paging_cycled,
            )
            save_shopping_context(db, conversation, shopping_ctx)

        _log_shop_pipeline_trace(
            "reply",
            message=text_in,
            analysis=analysis,
            matched_products=final_products,
            reply_text=final_text,
            reply_mode="policy" if analysis.search_docs and not analysis.search_catalog else "shop",
            project_id=project_id,
            catalog_id=catalog_id,
        )

        return SupportChatReply(
            text=final_text,
            products=final_products,
            input_tokens=total_in,
            output_tokens=total_out,
        )

    except ValueError as e:
        logger.warning("support chat KB error: %s", e)
        raise
    except Exception as e:
        logger.error("support chat failed: %s", e, exc_info=True)
        raise