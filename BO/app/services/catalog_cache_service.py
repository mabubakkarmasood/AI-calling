"""In-memory / Redis catalog cache for fast product search (KB stays in Pinecone)."""
from __future__ import annotations

import json
import logging
import re
import threading
import time
from dataclasses import asdict, dataclass, field
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.product import Product
from app.models.product_project import ProductProject
from app.services.product_import import strip_html_text
from app.services.product_audience import resolve_product_audience
from app.services.catalog_query_plan import fill_variants_from_title

logger = logging.getLogger(__name__)

_CACHE_PREFIX = "catalog_cache:"
_CACHE_VERSION = 12
_CACHE_DESCRIPTION_MAX = 300
_MEMORY: dict[str, dict[str, Any]] = {}
_redis_client = None

_REBUILD_LOCK = threading.Lock()
_REBUILD_TIMERS: dict[str, threading.Timer] = {}
_REBUILD_IN_PROGRESS: set[str] = set()
_redis_init_done = False


def _get_redis():
    global _redis_client, _redis_init_done
    if _redis_init_done:
        return _redis_client
    _redis_init_done = True
    try:
        import redis

        settings = get_settings()
        _redis_client = redis.from_url(
            settings.REDIS_URL,
            decode_responses=True,
            socket_connect_timeout=3,
            socket_timeout=3,
            retry_on_timeout=True,
        )
        _redis_client.ping()
    except Exception as exc:
        logger.warning("Redis unavailable for catalog cache: %s", exc)
        _redis_client = None
    return _redis_client


def _cache_key(catalog_id: UUID | str) -> str:
    return f"{_CACHE_PREFIX}{catalog_id}"


def _tokenize(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]{2,}", (text or "").lower()) if t]


_PLURAL_ES_STEMS = ("s", "x", "z", "ch", "sh")


def singularize(token: str) -> str:
    """Best-effort English singular so "shoes"/"shoe" and "boxes"/"box" match."""
    word = (token or "").lower().strip()
    if len(word) <= 3 or not word.isalpha():
        return word
    if word.endswith("ss") or word.endswith("us") or word.endswith("is"):
        return word
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith("es") and len(word) > 4:
        stem = word[:-2]
        if stem.endswith(_PLURAL_ES_STEMS):
            return stem
    if word.endswith("s"):
        return word[:-1]
    return word


# British and American spellings of the same word, both directions. A bogus
# token generated here is inert - it simply matches nothing in the index.
_SPELLING_PAIRS: tuple[tuple[str, str, int], ...] = (
    ("isation", "ization", 8),
    ("iser", "izer", 6),
    ("ise", "ize", 6),
    ("ogue", "og", 6),
    ("our", "or", 5),
)


def spelling_variants(word: str) -> list[str]:
    """British/American forms so "moisturiser" reaches "Moisturizer"."""
    out: list[str] = []
    for left, right, min_len in _SPELLING_PAIRS:
        for src, dst in ((left, right), (right, left)):
            if len(word) >= min_len and word.endswith(src):
                out.append(word[: -len(src)] + dst)
    return out


def token_variants(token: str) -> list[str]:
    """Match-equivalent forms of one token: raw, compacted, singular, spelling."""
    raw = (token or "").lower().strip()
    if not raw:
        return []
    out = [raw]
    compact = re.sub(r"[^a-z0-9]+", "", raw)
    if compact and compact != raw:
        out.append(compact)
    for form in list(out):
        singular = singularize(form)
        if singular and singular != form:
            out.append(singular)
    for form in list(out):
        out.extend(spelling_variants(form))
    return list(dict.fromkeys(t for t in out if len(t) >= 2))


def expand_search_tokens(tokens: list[str] | None) -> list[str]:
    """Expand query tokens with their index-equivalent forms.

    Indexing joins adjacent words ("make up" is also indexed as "makeup"), so the
    query side has to do the same or a shopper typing the split form never
    reaches the product during candidate selection. Compounds go last: callers
    truncate this list, and a real token beats a speculative join.
    """
    out: list[str] = []
    words: list[str] = []
    for token in tokens or []:
        text = str(token)
        out.extend(token_variants(text))
        if text.isalpha() and len(text) >= 2:
            words.append(text.lower())

    for first, second in zip(words, words[1:]):
        out.extend(token_variants(f"{first}{second}"))

    return list(dict.fromkeys(out))


# Filler that scores highly in any catalog and tells us nothing about what the
# store sells. Without this the "product type" vocabulary fills up with prose.
_PROFILE_STOPWORDS = frozenset({
    "the", "and", "for", "with", "from", "that", "this", "these", "those", "your",
    "you", "our", "its", "their", "has", "have", "had", "was", "were", "are", "can",
    "will", "not", "but", "all", "any", "one", "two", "new", "use", "used", "using",
    "made", "make", "makes", "get", "gets", "come", "comes", "coming", "give", "gives",
    "look", "looks", "looking", "leave", "leaves", "last", "lasts", "more", "most",
    "less", "very", "also", "just", "than", "then", "when", "what", "which", "who",
    "how", "why", "into", "out", "over", "under", "per", "each", "every", "other",
    "same", "such", "own", "off", "now", "day", "days", "long", "free", "best",
    "good", "great", "quality", "product", "products", "item", "items", "pack",
    "piece", "pieces", "set", "sets", "size", "sizes", "color", "colour", "colors",
    "colours", "shade", "shades", "note", "notes", "type", "types", "style", "styles",
    "original", "official", "brand", "brands", "buy", "shop", "sale", "price",
    "ml", "oz", "gm", "kg", "mg", "cm", "mm", "inch", "inches", "pcs",
})

_SEARCH_VOCABULARY_MAX = 800

# Pure measurements ("100ml", "50g", "2pcs") describe packaging, not product type.
_MEASURE_TOKEN_RE = re.compile(
    r"^\d+(?:ml|l|oz|g|gm|kg|mg|cm|mm|m|in|inch|pcs|pc|pack|x)?$"
)

def _compound_tokens(name: str) -> list[str]:
    """Extra index tokens: single words plus adjacent pairs joined together."""
    lower = (name or "").lower()
    tokens: list[str] = []
    words: list[str] = []
    # 2-letter words are kept for pairing ("make up" -> makeup) but not alone.
    for m in re.finditer(r"\b([a-z]{2,})\b", lower):
        word = m.group(1)
        if word in {"the", "for", "and", "with", "ml", "oz"}:
            continue
        if len(word) >= 3:
            tokens.append(word)
        words.append(word)
    for first, second in zip(words, words[1:]):
        tokens.append(f"{first}{second}")
    return tokens


@dataclass
class CacheProductRow:
    id: str
    name: str
    brand: str = ""
    category: str = ""
    size: str = ""
    color: str = ""
    cup_size: str = ""
    meta_keywords: str = ""
    audience: str = ""
    price: float | None = None
    discount_price: float | None = None
    currency: str = "USD"
    description: str = ""
    image_url: str = ""
    store_url: str = ""
    color_hex: str = ""
    store_product_id: str = ""
    tokens: list[str] = field(default_factory=list)


@dataclass
class CatalogCacheData:
    product_project_id: str
    categories: list[str]
    items: list[CacheProductRow]
    by_category: dict[str, list[int]]
    by_token: dict[str, list[int]]
    built_at: float = 0.0
    version: int = _CACHE_VERSION
    profile: dict[str, Any] = field(default_factory=dict)

    def row_dict(self, idx: int) -> dict[str, Any]:
        row = self.items[idx]
        desc = (row.description or "").strip() or None
        color = (row.color or "").strip() or None
        size = (row.size or "").strip() or None
        cup = (row.cup_size or "").strip() or None
        category = (row.category or "").strip() or None
        color_hex = (row.color_hex or "").strip() or None
        item: dict[str, Any] = {
            "id": row.id,
            "name": row.name,
            "brand": (row.brand or "").strip() or None,
            "description": desc,
            "image_url": (row.image_url or "").strip() or None,
            "price": row.price,
            "discount_price": row.discount_price,
            "currency": (row.currency or "USD").upper(),
            "category": category,
            "color": color,
            "color_hex": color_hex,
            "size": size,
            "cup_size": cup,
            "meta_keywords": (row.meta_keywords or "").strip() or None,
            "audience": (row.audience or "").strip() or None,
        }
        store_url = (row.store_url or "").strip()
        if store_url:
            item["store_url"] = store_url
        store_product_id = (row.store_product_id or "").strip()
        if store_product_id:
            item["store_product_id"] = store_product_id
        return item


def _truncate_description(text: str | None, *, max_len: int = _CACHE_DESCRIPTION_MAX) -> str:
    desc = strip_html_text(text) if text else ""
    desc = (desc or "").strip()
    if len(desc) <= max_len:
        return desc
    trimmed = desc[: max_len - 3].rsplit(" ", 1)[0]
    return f"{trimmed}..."


def _build_tokens_for_fields(
    *,
    name: str,
    brand: str = "",
    size: str = "",
    cup_size: str = "",
    color: str = "",
    category: str = "",
    meta_keywords: str = "",
    audience: str = "",
    store_product_id: str = "",
    description: str = "",
) -> list[str]:
    """Search index tokens from product text fields (no DB required)."""
    desc_plain = _truncate_description(description) if description else ""
    blob = (
        f"{brand} {name} {size} {cup_size} {color} {category} "
        f"{meta_keywords} {audience} {store_product_id} {desc_plain}"
    ).lower()
    tokens: list[str] = []
    for token in [*_tokenize(blob), *_compound_tokens(name)]:
        tokens.extend(token_variants(token))
    tokens = list(dict.fromkeys(tokens))
    if brand:
        tokens.insert(0, brand.lower())
    return tokens


def refresh_cache_row_tokens(row: CacheProductRow) -> None:
    """Recompute one row's token index from cached fields (in-place upgrade)."""
    row.tokens = _build_tokens_for_fields(
        name=row.name or "",
        brand=row.brand or "",
        size=row.size or "",
        cup_size=row.cup_size or "",
        color=row.color or "",
        category=row.category or "",
        meta_keywords=row.meta_keywords or "",
        audience=row.audience or "",
        store_product_id=row.store_product_id or "",
        description=row.description or "",
    )


def _row_from_product(product: Product) -> CacheProductRow:
    name = (product.name or "").strip()
    category = (product.category or "").strip()
    desc_plain = _truncate_description(product.description)
    audience = resolve_product_audience(product.audience, name, product.description) or ""
    brand = (product.brand or "").strip()
    color, size, cup_size = fill_variants_from_title(
        name,
        color=(product.color or "").strip(),
        size=(product.size or "").strip(),
        cup_size=(product.cup_size or "").strip(),
    )
    meta_keywords = (product.meta_keywords or "").strip()
    tokens = _build_tokens_for_fields(
        name=name,
        brand=brand,
        size=size,
        cup_size=cup_size,
        color=color,
        category=category,
        meta_keywords=meta_keywords,
        audience=audience,
        store_product_id=(product.store_product_id or "").strip(),
        description=product.description,
    )
    price = float(product.price) if product.price is not None else None
    discount_price = float(product.discount_price) if product.discount_price is not None else None
    return CacheProductRow(
        id=str(product.id),
        name=name,
        brand=brand,
        category=category,
        size=size,
        color=color,
        cup_size=cup_size,
        meta_keywords=meta_keywords,
        audience=audience,
        price=price,
        discount_price=discount_price,
        currency=(product.currency or "USD").upper(),
        description=_truncate_description(product.description),
        image_url=(product.image_url or "").strip(),
        store_url=(product.store_url or "").strip(),
        color_hex=(product.color_hex or "").strip(),
        store_product_id=(product.store_product_id or "").strip(),
        tokens=tokens,
    )


def _build_catalog_profile(
    items: list[CacheProductRow],
    categories: list[str],
) -> dict[str, Any]:
    """Compact per-catalog summary for LLM analyze (not the full catalog)."""
    cat_counts: dict[str, int] = {}
    for row in items:
        cat = (row.category or "Uncategorized").strip()
        cat_counts[cat] = cat_counts.get(cat, 0) + 1
    type_tokens: dict[str, int] = {}
    brand_counts_map: dict[str, dict[str, Any]] = {}
    audience_counts: dict[str, int] = {}
    size_tokens: dict[str, int] = {}
    secondary_size_tokens: dict[str, int] = {}
    tag_tokens: dict[str, int] = {}
    for row in items:
        aud = (row.audience or "").strip().lower()
        if aud:
            audience_counts[aud] = audience_counts.get(aud, 0) + 1
        if (row.size or "").strip():
            size_tokens[row.size.strip()] = size_tokens.get(row.size.strip(), 0) + 1
        if (row.cup_size or "").strip():
            secondary_size_tokens[row.cup_size.strip().upper()] = (
                secondary_size_tokens.get(row.cup_size.strip().upper(), 0) + 1
            )
        for tag in re.split(r"[,;]+", row.meta_keywords or ""):
            t = tag.strip().lower()
            if len(t) >= 3:
                tag_tokens[t] = tag_tokens.get(t, 0) + 1
        brand_name = (row.brand or "").strip()
        if brand_name:
            key = brand_name.casefold()
            entry = brand_counts_map.get(key)
            if entry:
                entry["count"] += 1
                entry["spellings"][brand_name] = entry["spellings"].get(brand_name, 0) + 1
            else:
                brand_counts_map[key] = {"count": 1, "spellings": {brand_name: 1}}

    for row in items:
        # Names and categories only: descriptions are prose and swamp this with filler.
        for token in _tokenize(f"{row.name or ''} {row.category or ''}"):
            if len(token) < 3:
                continue
            if token in _PROFILE_STOPWORDS or _MEASURE_TOKEN_RE.match(token):
                continue
            type_tokens[token] = type_tokens.get(token, 0) + 1
    ranked_types = sorted(type_tokens, key=lambda k: (-type_tokens[k], k))

    # Two different jobs. The prompt list is short and should read as product
    # types, so drop words that are only there because they name a brand. The
    # search list is a membership test, so keep everything - dropping any word
    # that merely appears inside a brand name loses real product words like
    # "hair" or "makeup" whenever a brand happens to contain them.
    single_word_brands = {key for key in brand_counts_map if " " not in key}
    top_types = [t for t in ranked_types if t not in single_word_brands][:40]
    search_vocab = ranked_types[:_SEARCH_VOCABULARY_MAX]
    top_brands = [
        # Report the spelling the store uses most, not whichever row came first.
        max(entry["spellings"].items(), key=lambda kv: (kv[1], kv[0]))[0]
        for _key, entry in sorted(
            brand_counts_map.items(), key=lambda kv: (-kv[1]["count"], kv[0])
        )[:20]
    ]
    return {
        "total_products": len(items),
        "categories": [
            {"name": name, "count": cat_counts.get(name, 0)}
            for name in sorted(cat_counts, key=str.lower)
        ],
        "category_names": list(categories),
        "product_type_vocabulary": top_types,
        "search_vocabulary": search_vocab,
        "brand_hints": top_brands,
        "audience_counts": audience_counts,
        "band_sizes": sorted(size_tokens.keys(), key=lambda k: (len(k), k))[:30],
        "cup_sizes": sorted(secondary_size_tokens.keys())[:20],
        "search_tags": sorted(tag_tokens, key=lambda k: (-tag_tokens[k], k))[:40],
    }


def _merge_dictionary_into_profile(profile: dict[str, Any], catalog_id: UUID | str) -> dict[str, Any]:
    from app.services.catalog_dictionary_service import dictionary_vocabulary, get_catalog_dictionary

    merged = dict(profile)
    dict_vocab = dictionary_vocabulary(catalog_id)
    if dict_vocab:
        merged["dictionary_vocabulary"] = sorted(dict_vocab)
        search = list(merged.get("search_vocabulary") or [])
        seen = set(search)
        for word in dict_vocab:
            if word not in seen:
                search.append(word)
                seen.add(word)
        merged["search_vocabulary"] = search[:_SEARCH_VOCABULARY_MAX]
    excepts = get_catalog_dictionary(catalog_id).get("except_keywords") or []
    if excepts:
        merged["except_keywords"] = list(excepts)
    return merged


def build_catalog_cache(db: Session, catalog_id: UUID) -> CatalogCacheData:
    """Load all active products for a catalog into a searchable cache structure."""
    rows = (
        db.query(Product)
        .filter(
            Product.product_project_id == catalog_id,
            Product.is_active == True,
        )
        .order_by(Product.sort_order, Product.created_at.desc())
        .all()
    )
    items: list[CacheProductRow] = []
    by_category: dict[str, list[int]] = {}
    by_token: dict[str, list[int]] = {}
    categories_seen: set[str] = set()
    categories: list[str] = []
    dirty_audience = False

    for product in rows:
        if not (product.audience or "").strip():
            derived = resolve_product_audience(None, product.name, product.description)
            if derived:
                product.audience = derived
                dirty_audience = True
        row = _row_from_product(product)
        idx = len(items)
        items.append(row)
        cat_key = (row.category or "").strip().lower()
        if cat_key:
            by_category.setdefault(cat_key, []).append(idx)
            if cat_key not in categories_seen:
                categories_seen.add(cat_key)
                categories.append(row.category.strip())
        for token in row.tokens:
            by_token.setdefault(token, []).append(idx)

    if dirty_audience:
        db.commit()

    profile = _merge_dictionary_into_profile(
        _build_catalog_profile(items, categories),
        catalog_id,
    )

    return CatalogCacheData(
        product_project_id=str(catalog_id),
        categories=sorted(categories, key=str.lower),
        items=items,
        by_category=by_category,
        by_token=by_token,
        built_at=time.time(),
        version=_CACHE_VERSION,
        profile=profile,
    )


def _serialize_cache(data: CatalogCacheData) -> str:
    payload = {
        "version": data.version,
        "product_project_id": data.product_project_id,
        "categories": data.categories,
        "items": [asdict(row) for row in data.items],
        "by_category": data.by_category,
        "by_token": data.by_token,
        "built_at": data.built_at,
        "profile": data.profile,
    }
    return json.dumps(payload, ensure_ascii=True)


def _deserialize_cache(raw: str, *, allow_stale: bool = False) -> CatalogCacheData | None:
    try:
        payload = json.loads(raw)
        version = int(payload.get("version") or 0)
        if version < _CACHE_VERSION and not allow_stale:
            return None
        items = [CacheProductRow(**row) for row in payload.get("items") or []]
        return CatalogCacheData(
            product_project_id=str(payload.get("product_project_id") or ""),
            categories=list(payload.get("categories") or []),
            items=items,
            by_category={k: list(v) for k, v in (payload.get("by_category") or {}).items()},
            by_token={k: list(v) for k, v in (payload.get("by_token") or {}).items()},
            built_at=float(payload.get("built_at") or 0),
            version=version,
            profile=dict(payload.get("profile") or {}),
        )
    except Exception:
        logger.warning("Failed to deserialize catalog cache", exc_info=True)
        return None


def save_catalog_cache(data: CatalogCacheData) -> None:
    key = _cache_key(data.product_project_id)
    raw = _serialize_cache(data)
    redis = _get_redis()
    if redis:
        try:
            redis.set(key, raw)
        except Exception:
            logger.warning("Redis catalog cache write failed", exc_info=True)
    _MEMORY[key] = json.loads(raw)


def load_catalog_cache(
    catalog_id: UUID | str,
    *,
    allow_stale: bool = False,
) -> CatalogCacheData | None:
    key = _cache_key(catalog_id)
    redis = _get_redis()
    if redis:
        try:
            raw = redis.get(key)
            if raw:
                data = _deserialize_cache(raw, allow_stale=allow_stale)
                if data:
                    _MEMORY[key] = json.loads(raw)
                    return data
        except Exception:
            logger.warning("Redis catalog cache read failed", exc_info=True)
    mem = _MEMORY.get(key)
    if mem:
        return _deserialize_cache(json.dumps(mem), allow_stale=allow_stale)
    return None


def invalidate_catalog_cache(catalog_id: UUID | str | None) -> None:
    if not catalog_id:
        return
    key = _cache_key(catalog_id)
    redis = _get_redis()
    if redis:
        try:
            redis.delete(key)
        except Exception:
            logger.warning("Redis catalog cache delete failed", exc_info=True)
    _MEMORY.pop(key, None)
    try:
        from app.services.catalog_embedding_service import invalidate_catalog_embeddings

        invalidate_catalog_embeddings(catalog_id)
    except Exception:
        logger.warning("Catalog embedding invalidate failed for %s", catalog_id, exc_info=True)


def purge_legacy_dual_cache_keys(catalog_id: UUID | str) -> None:
    """Remove old c1/c2 Redis keys after migrating to single cache."""
    cid = str(catalog_id)
    redis = _get_redis()
    if not redis:
        return
    try:
        redis.delete(f"catalog_dual_meta:{cid}")
        redis.delete(f"catalog_cache_slot:{cid}:c1")
        redis.delete(f"catalog_cache_slot:{cid}:c2")
    except Exception:
        logger.warning("Failed purging legacy dual cache keys for %s", cid, exc_info=True)


def rebuild_catalog_cache_from_db(
    db: Session,
    catalog_id: UUID,
    *,
    embeddings_async: bool = True,
) -> dict[str, Any]:
    """Rebuild the single catalog cache from DB and update project metadata."""
    from datetime import datetime

    purge_legacy_dual_cache_keys(catalog_id)
    project = db.query(ProductProject).filter(ProductProject.id == catalog_id).first()
    if project:
        project.catalog_rebuild_status = "building"
        db.add(project)
        db.commit()
    try:
        data = rebuild_catalog_cache(db, catalog_id, embeddings_async=embeddings_async)
        if project:
            project.catalog_rebuild_status = "idle"
            project.catalog_last_sync_at = datetime.utcnow()
            project.catalog_cache_built_at = datetime.utcnow()
            db.add(project)
            db.commit()
        return {
            "active_products": len(data.items),
            "categories": len(data.categories),
        }
    except Exception:
        if project:
            project.catalog_rebuild_status = "error"
            db.add(project)
            db.commit()
        raise


def schedule_catalog_cache_rebuild(
    catalog_id: UUID | str,
    *,
    debounce_seconds: float = 2.0,
) -> None:
    """Debounced full cache rebuild from DB (used after CRUD / bulk import)."""
    schedule_catalog_rebuild(catalog_id, debounce_seconds=debounce_seconds, cache_only=False)


def patch_cache_product_prices(
    catalog_id: UUID | str,
    price_updates: dict[str, dict[str, Any]],
) -> None:
    """Update price fields in the in-memory/Redis cache without full rebuild."""
    if not price_updates:
        return
    cached = load_catalog_cache(catalog_id)
    if not cached or not cached.items:
        return
    changed = False
    for row in cached.items:
        sku = (row.store_product_id or "").strip()
        if not sku:
            continue
        patch = price_updates.get(sku)
        if patch is None:
            try:
                patch = price_updates.get(str(int(sku)))
            except ValueError:
                patch = None
        if not patch:
            continue
        if patch.get("price") is not None:
            row.price = float(patch["price"])
            changed = True
        if patch.get("discount_price") is not None:
            dp = float(patch["discount_price"])
            if row.price is not None and dp >= row.price:
                row.price = dp
                row.discount_price = None
            else:
                row.discount_price = dp
            changed = True
        if patch.get("currency"):
            row.currency = str(patch["currency"]).upper()
            changed = True
    if changed:
        save_catalog_cache(cached)


def _reindex_cache_data(data: CatalogCacheData) -> None:
    """Rebuild category/token indexes from items (in-memory, fast even for large catalogs)."""
    by_category: dict[str, list[int]] = {}
    by_token: dict[str, list[int]] = {}
    categories_seen: set[str] = set()
    categories: list[str] = []
    for idx, row in enumerate(data.items):
        cat_key = (row.category or "").strip().lower()
        if cat_key:
            by_category.setdefault(cat_key, []).append(idx)
            if cat_key not in categories_seen:
                categories_seen.add(cat_key)
                categories.append(row.category.strip())
        for token in row.tokens:
            by_token.setdefault(token, []).append(idx)
    data.by_category = by_category
    data.by_token = by_token
    data.categories = sorted(categories, key=str.lower)


def patch_catalog_cache_from_product(
    db: Session,
    catalog_id: UUID | str,
    product: Product,
    *,
    action: str,
) -> bool:
    """Incrementally add, update, or remove one product in the existing cache."""
    cached = load_catalog_cache(catalog_id)
    if not cached:
        return False

    pid = str(product.id)
    if action == "remove" or not product.is_active:
        cached.items = [row for row in cached.items if row.id != pid]
    else:
        new_row = _row_from_product(product)
        idx = next((i for i, row in enumerate(cached.items) if row.id == pid), None)
        if idx is None:
            cached.items.append(new_row)
        else:
            cached.items[idx] = new_row

    _reindex_cache_data(cached)
    cached.profile = _merge_dictionary_into_profile(
        _build_catalog_profile(cached.items, cached.categories),
        catalog_id,
    )
    cached.built_at = time.time()
    save_catalog_cache(cached)
    return True


def remove_product_from_catalog_cache(catalog_id: UUID | str, product_id: str) -> bool:
    """Remove one product from cache by UUID without loading the Product row."""
    cached = load_catalog_cache(catalog_id)
    if not cached:
        return False
    pid = str(product_id)
    cached.items = [row for row in cached.items if row.id != pid]
    _reindex_cache_data(cached)
    cached.profile = _merge_dictionary_into_profile(
        _build_catalog_profile(cached.items, cached.categories),
        catalog_id,
    )
    cached.built_at = time.time()
    save_catalog_cache(cached)
    return True


def refresh_catalog_cache_profile(catalog_id: UUID | str) -> bool:
    """Update catalog profile + dictionary hints without rescanning all DB products."""
    cached = load_catalog_cache(catalog_id)
    if not cached:
        return False
    cached.profile = _merge_dictionary_into_profile(
        _build_catalog_profile(cached.items, cached.categories),
        catalog_id,
    )
    cached.built_at = time.time()
    save_catalog_cache(cached)
    return True


def upgrade_catalog_cache_in_place(catalog_id: UUID | str) -> bool:
    """Refresh token indexes and profile from existing cache rows (no DB full scan)."""
    cached = load_catalog_cache(catalog_id, allow_stale=True)
    if not cached or not cached.items or cached.version >= _CACHE_VERSION:
        return False
    for row in cached.items:
        refresh_cache_row_tokens(row)
    _reindex_cache_data(cached)
    cached.profile = _merge_dictionary_into_profile(
        _build_catalog_profile(cached.items, cached.categories),
        catalog_id,
    )
    cached.version = _CACHE_VERSION
    cached.built_at = time.time()
    save_catalog_cache(cached)
    logger.info(
        "Upgraded catalog cache in place for %s (%d products, v%d)",
        catalog_id,
        len(cached.items),
        _CACHE_VERSION,
    )
    return True


def cache_row_dict_from_product(product: Product) -> dict[str, Any]:
    """Serialize one product as a cache row dict (for embedding updates)."""
    row = _row_from_product(product)
    return {
        "id": row.id,
        "name": row.name,
        "brand": row.brand or None,
        "description": row.description,
        "category": row.category,
        "audience": row.audience,
        "color": row.color,
        "size": row.size,
        "cup_size": row.cup_size,
        "meta_keywords": row.meta_keywords or None,
    }


def ensure_catalog_cache(db: Session, catalog_id: UUID) -> CatalogCacheData:
    """Return catalog cache for search and product cards.

    - First request (cache miss): build once from DB and save.
    - Product add/update/delete: handled incrementally via patch_catalog_cache_from_product.
    - Dictionary / index version bump: refresh in memory without a full DB rescan.
    """
    cached = load_catalog_cache(catalog_id, allow_stale=True)
    if cached and cached.items:
        if cached.version < _CACHE_VERSION:
            upgrade_catalog_cache_in_place(catalog_id)
            upgraded = load_catalog_cache(catalog_id)
            if upgraded:
                return upgraded
        return cached
    data = build_catalog_cache(db, catalog_id)
    if data.items:
        save_catalog_cache(data)
    return data


def rebuild_catalog_cache(
    db: Session,
    catalog_id: UUID,
    *,
    embeddings_async: bool = False,
) -> CatalogCacheData:
    invalidate_catalog_cache(catalog_id)
    data = build_catalog_cache(db, catalog_id)
    save_catalog_cache(data)
    raw_bytes = len(_serialize_cache(data))
    logger.info(
        "Rebuilt catalog cache for %s (%d products, %d categories, ~%.2f KB)",
        catalog_id,
        len(data.items),
        len(data.categories),
        raw_bytes / 1024,
    )
    if embeddings_async:
        schedule_catalog_embeddings_rebuild(catalog_id)
    else:
        try:
            from app.services.catalog_embedding_service import rebuild_catalog_embeddings

            rebuild_catalog_embeddings(db, catalog_id, cache_data=data)
        except Exception:
            logger.warning("Catalog embedding rebuild failed for %s", catalog_id, exc_info=True)
    return data


def schedule_catalog_embeddings_rebuild(
    catalog_id: UUID | str,
    *,
    debounce_seconds: float = 8.0,
) -> None:
    """Debounce OpenAI/Pinecone embedding rebuild off the request thread."""
    schedule_catalog_rebuild(catalog_id, debounce_seconds=debounce_seconds, cache_only=False)


def claim_rebuild_slot(key: str, ttl_seconds: float) -> bool:
    """Redis-backed debounce so a bulk import enqueues one rebuild, not hundreds."""
    redis = _get_redis()
    if not redis:
        return True
    try:
        return bool(
            redis.set(f"catalog_rebuild_pending:{key}", "1", nx=True, ex=max(1, int(ttl_seconds)))
        )
    except Exception:
        return True


def schedule_catalog_rebuild(
    catalog_id: UUID | str,
    *,
    debounce_seconds: float = 8.0,
    cache_only: bool = False,
) -> None:
    """Queue a heavy cache (+ optional embedding) rebuild off the web process.

    Celery is the real path: a rebuild scans the whole catalog and calls OpenAI,
    which would stall every request sharing this uvicorn worker. The in-process
    timer stays only as a fallback for environments with no broker.
    """
    key = str(catalog_id)

    if claim_rebuild_slot(key, debounce_seconds):
        try:
            from app.workers.catalog_worker import rebuild_catalog_cache_task

            rebuild_catalog_cache_task.apply_async(
                args=[key, cache_only],
                countdown=max(0.0, debounce_seconds),
            )
            logger.info(
                "Queued catalog rebuild for %s in %.0fs (cache_only=%s)",
                key,
                debounce_seconds,
                cache_only,
            )
            return
        except Exception as e:
            logger.warning(
                "Celery unavailable for catalog rebuild %s (%s); falling back to in-process timer",
                key,
                e,
            )
    else:
        logger.debug("Catalog rebuild for %s already queued; skipping duplicate", key)
        return

    def _run() -> None:
        with _REBUILD_LOCK:
            if key in _REBUILD_IN_PROGRESS:
                schedule_catalog_rebuild(
                    catalog_id,
                    debounce_seconds=min(30.0, debounce_seconds * 2),
                    cache_only=cache_only,
                )
                return
            _REBUILD_IN_PROGRESS.add(key)
            _REBUILD_TIMERS.pop(key, None)

        from app.database import SessionLocal

        db = SessionLocal()
        try:
            if cache_only:
                data = build_catalog_cache(db, UUID(key))
                save_catalog_cache(data)
            else:
                rebuild_catalog_cache(db, UUID(key), embeddings_async=True)
        except Exception:
            logger.warning("Background catalog rebuild failed for %s", key, exc_info=True)
        finally:
            db.close()
            with _REBUILD_LOCK:
                _REBUILD_IN_PROGRESS.discard(key)

    with _REBUILD_LOCK:
        old = _REBUILD_TIMERS.pop(key, None)
        if old:
            old.cancel()
        timer = threading.Timer(debounce_seconds, _run)
        timer.daemon = True
        _REBUILD_TIMERS[key] = timer
        timer.start()
    logger.info(
        "Scheduled catalog rebuild for %s in %.0fs (cache_only=%s)",
        key,
        debounce_seconds,
        cache_only,
    )


def get_catalog_categories(catalog_id: UUID | str, *, db: Session | None = None) -> list[str]:
    cached = load_catalog_cache(catalog_id)
    if cached:
        return list(cached.categories)
    if db is not None:
        return ensure_catalog_cache(db, UUID(str(catalog_id))).categories
    return []


def get_catalog_profile(catalog_id: UUID | str, *, db: Session | None = None) -> dict[str, Any]:
    cached = load_catalog_cache(catalog_id)
    if cached and cached.profile:
        return dict(cached.profile)
    if db is not None:
        return dict(ensure_catalog_cache(db, UUID(str(catalog_id))).profile or {})
    return {}


def get_catalog_vocabulary(
    catalog_id: UUID | str,
    *,
    db: Session | None = None,
) -> set[str]:
    """Words this store actually sells: categories, product types and brands.

    Replaces hardcoded per-vertical keyword lists so intent detection works for
    electronics or groceries exactly as it does for cosmetics.
    """
    profile = get_catalog_profile(catalog_id, db=db)
    if not profile:
        return set()
    raw: list[str] = []
    raw.extend(str(c) for c in (profile.get("category_names") or []))
    raw.extend(str(entry.get("name") or "") for entry in (profile.get("categories") or []))
    # search_vocabulary is the wide list; fall back to the prompt list for caches
    # written before it existed.
    raw.extend(
        str(t)
        for t in (
            profile.get("search_vocabulary")
            or profile.get("product_type_vocabulary")
            or []
        )
    )
    raw.extend(str(b) for b in (profile.get("brand_hints") or []))
    raw.extend(str(w) for w in (profile.get("dictionary_vocabulary") or []))

    from app.services.catalog_dictionary_service import dictionary_vocabulary

    for word in dictionary_vocabulary(catalog_id):
        raw.append(word)

    vocab: set[str] = set()
    for value in raw:
        for word in re.findall(r"[a-z0-9]{3,}", value.lower()):
            vocab.update(token_variants(word))
    return vocab


def format_catalog_profile_for_llm(profile: dict[str, Any]) -> str:
    if not profile:
        return ""
    total = profile.get("total_products") or 0
    cats = profile.get("categories") or []
    cat_line = ", ".join(
        f"{c.get('name')} ({c.get('count')})" for c in cats[:25]
    )
    types = profile.get("product_type_vocabulary") or []
    brands = profile.get("brand_hints") or []
    audiences = profile.get("audience_counts") or {}
    aud_line = ", ".join(f"{k} ({v})" for k, v in sorted(audiences.items())) if audiences else ""
    bands = profile.get("band_sizes") or []
    cups = profile.get("cup_sizes") or []
    tags = profile.get("search_tags") or []
    excepts = profile.get("except_keywords") or []
    dict_vocab = profile.get("dictionary_vocabulary") or []
    lines = [
        f"Store catalog: {total} active products.",
        f"Categories: {cat_line}" if cat_line else "",
        f"Audience mix: {aud_line}" if aud_line else "",
        f"Sizes used in this catalog: {', '.join(bands[:20])}" if bands else "",
        f"Secondary size values: {', '.join(cups[:15])}"
        if cups
        else "This catalog has no secondary size dimension - leave variant_cup_size empty.",
        f"Meta keywords in this catalog: {', '.join(tags[:20])}" if tags else "",
        f"Common product words in this store: {', '.join(types[:25])}" if types else "",
        f"Common brand/line prefixes: {', '.join(brands[:12])}" if brands else "",
        f"Dictionary sell words (customer -> catalog): {', '.join(dict_vocab[:30])}" if dict_vocab else "",
        f"Store does NOT sell these niches: {', '.join(excepts[:25])}" if excepts else "",
    ]
    return "\n".join(line for line in lines if line)


def representative_catalog_indices(
    cache: CatalogCacheData,
    *,
    limit: int,
    exclude: set[int] | None = None,
) -> list[int]:
    """Round-robin one product per category so a sample shows the whole catalog.

    The analyze LLM must never conclude a category is missing just because the
    customer's wording did not match any product title.
    """
    if limit <= 0 or not cache.items:
        return []
    skip = exclude or set()
    buckets = [
        [i for i in idxs if i not in skip]
        for _, idxs in sorted(cache.by_category.items())
    ]
    uncategorized = [
        i for i, row in enumerate(cache.items)
        if i not in skip and not (row.category or "").strip()
    ]
    if uncategorized:
        buckets.append(uncategorized)
    if not buckets:
        return []

    out: list[int] = []
    depth = 0
    while len(out) < limit:
        added = False
        for bucket in buckets:
            if depth >= len(bucket):
                continue
            out.append(bucket[depth])
            added = True
            if len(out) >= limit:
                break
        if not added:
            break
        depth += 1
    return out


def collect_analyze_candidate_indices(
    cache: CatalogCacheData,
    *,
    message: str = "",
    search_tokens: list[str] | None = None,
    category_filter: str = "",
    max_candidates: int = 50,
) -> list[int]:
    """Candidates for LLM analyze: keyword hits first, then a catalog-wide spread."""
    indices: set[int] = set()
    cap = min(max_candidates, 50)
    cat_filter = (category_filter or "").strip().lower()

    if cat_filter:
        for cat_key, idxs in cache.by_category.items():
            if cat_filter in cat_key or cat_key in cat_filter:
                indices.update(idxs[:cap])

    tokens = [t.lower() for t in (search_tokens or []) if t and len(t) >= 2]
    if not tokens:
        tokens = expand_search_tokens([
            t for t in re.findall(r"[a-z0-9]{3,}", (message or "").lower())
            if t not in {"the", "for", "and", "you", "have", "any", "something"}
        ][:10])

    for token in tokens[:12]:
        for idx in cache.by_token.get(token, []):
            indices.add(idx)
            if len(indices) >= cap * 2:
                break

    if not indices and cat_filter:
        indices.update(_category_bucket_indices(cache, cat_filter))

    matched = sorted(indices)[:cap]
    if len(matched) >= cap:
        return matched

    fill = representative_catalog_indices(
        cache,
        limit=cap - len(matched),
        exclude=set(matched),
    )
    return matched + fill


# Cap candidates before scoring when a single category bucket is very large.
LARGE_CATEGORY_THRESHOLD = 500
LARGE_CATEGORY_CANDIDATE_CAP = 150
DEFAULT_MAX_CANDIDATES = 200
MAX_CANDIDATE_HARD_CAP = 800


def adaptive_candidate_cap(product_count: int, *, base: int = DEFAULT_MAX_CANDIDATES) -> int:
    """Scale the scoring window with catalog size so large catalogs keep recall."""
    if product_count <= 0:
        return base
    return max(base, min(MAX_CANDIDATE_HARD_CAP, product_count // 10))


def _spread_indices(pool: set[int], limit: int) -> list[int]:
    """Even slice across a bucket.

    Imports arrive grouped by brand, so taking the first N of a big category
    bucket samples one corner of it. Spreading covers the whole category.
    """
    ordered = sorted(pool)
    if len(ordered) <= limit or limit <= 0:
        return ordered
    step = len(ordered) / float(limit)
    return [ordered[int(i * step)] for i in range(limit)]


def _category_bucket_indices(cache: CatalogCacheData, cat_filter: str) -> set[int]:
    indices: set[int] = set()
    for cat_key, idxs in cache.by_category.items():
        if cat_filter in cat_key or cat_key in cat_filter:
            indices.update(idxs)
    return indices


def collect_candidate_indices(
    cache: CatalogCacheData,
    *,
    category_filter: str = "",
    search_tokens: list[str] | None = None,
    max_candidates: int = DEFAULT_MAX_CANDIDATES,
) -> list[int]:
    """Union of category bucket + token hits, ranked by how many query tokens hit."""
    indices: set[int] = set()
    hits: dict[int, int] = {}
    cat_filter = (category_filter or "").strip().lower()
    cap = max(1, min(max_candidates, MAX_CANDIDATE_HARD_CAP))

    def _ranked(pool) -> list[int]:
        """Most token hits first so truncation drops the weakest candidates."""
        return sorted(pool, key=lambda i: (-hits.get(i, 0), i))

    if cat_filter:
        cat_bucket = _category_bucket_indices(cache, cat_filter)
        if len(cat_bucket) > LARGE_CATEGORY_THRESHOLD:
            tokens = [t.lower() for t in (search_tokens or []) if t and len(t) >= 2]
            for token in tokens[:12]:
                for idx in cache.by_token.get(token, []):
                    if idx in cat_bucket:
                        indices.add(idx)
                        hits[idx] = hits.get(idx, 0) + 1
            if indices:
                # These matched the query, so honour the caller's cap - a 5k
                # catalog asks for ~570 and clamping to 150 threw away recall.
                return _ranked(indices)[:cap]
            # Nothing matched: we are sampling the category blind, so keep the
            # scoring window small and make the sample representative.
            return _spread_indices(cat_bucket, min(cap, LARGE_CATEGORY_CANDIDATE_CAP))
        indices.update(cat_bucket)

    tokens = [t.lower() for t in (search_tokens or []) if t and len(t) >= 2]
    if tokens:
        soft_limit = cap * 3
        for token in tokens[:12]:
            for idx in cache.by_token.get(token, []):
                indices.add(idx)
                hits[idx] = hits.get(idx, 0) + 1
            if len(indices) >= soft_limit:
                break

    if not indices and not cat_filter and not tokens:
        return list(range(min(len(cache.items), cap)))

    if cat_filter and not indices:
        indices.update(_category_bucket_indices(cache, cat_filter))

    if not indices and tokens:
        from app.services.catalog_query_plan import type_tokens_equivalent

        for cat in cache.categories:
            cat_l = (cat or "").strip().lower()
            if not cat_l:
                continue
            for token in tokens:
                if type_tokens_equivalent(token, cat_l):
                    for idx in cache.by_category.get(cat_l, []):
                        indices.add(idx)
                        hits[idx] = hits.get(idx, 0) + 1
                    break
        if indices:
            return _ranked(indices)[:cap]
        # Token index miss means this catalog has no such type. Do not substring
        # into unrelated titles (night -> midnight) or return the first N products.
        return []

    if not indices and not cat_filter:
        return []

    return _ranked(indices)[:cap]


def cache_rows_for_indices(cache: CatalogCacheData, indices: list[int]) -> list[dict[str, Any]]:
    return [cache.row_dict(i) for i in indices if 0 <= i < len(cache.items)]
