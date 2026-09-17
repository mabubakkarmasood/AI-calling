"""WhatsApp inbound media: Meta download, STT, vision (Phase A/B).

Vision/STT output becomes a normal text query for routing + catalog search.
Uses store catalog vocabulary and generic shop/support signals only.
Does NOT modify catalog search internals (Alpha/Beta/Gemma).
"""
from __future__ import annotations

import base64
import json
import logging
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any
from uuid import UUID

import httpx

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

GRAPH_API_VERSION = "v18.0"
GRAPH_BASE = f"https://graph.facebook.com/{GRAPH_API_VERSION}"

_MAX_IMAGE_BYTES = 5 * 1024 * 1024
_MAX_AUDIO_BYTES = 16 * 1024 * 1024

VISION_KIND_PRODUCT = "product"
VISION_KIND_SUPPORT = "support"

# Fallback only. When the vision model returns its own classification these
# keyword lists are not consulted at all.
# Image-specific support cues (receipt/error/damage photos) beyond generic support markers.
_VISION_SUPPORT_EXTRA_RE = re.compile(
    r"\b("
    r"receipt|invoice|screenshot|error\s+(?:code|message)|"
    r"crack(?:ed)?|broken|fracture|damaged|defect(?:ive)?|stain(?:ed)?|torn"
    r")\b",
    re.I,
)

_MIN_VISION_WORDS_FOR_PRODUCT_PHOTO = 4
_CONTEXT_APPEND_MIN_CHARS = 20
# Max product-type tokens after catalog grounding (short title-style query).
_IMAGE_PRODUCT_TERM_LIMIT = 2
# Fallback caption compaction when distill is unavailable (non-image paths).
_MAX_SHOPPER_QUERY_WORDS = 6
# Voice follow-ups ("this one", "in red") may reuse the previous product query.
_AUDIO_FOLLOWUP_RE = re.compile(
    r"^\s*("
    r"this|that|it|same|yes|yeah|yep|ok|okay|please|"
    r"this\s+one|that\s+one|the\s+same|"
    r"in\s+[\w]+(?:\s+[\w]+)?|"
    r"size\s+[\w]+"
    r")\s*[.?!]?\s*$",
    re.I,
)


def cap_image_catalog_search_query(text: str, *, max_words: int | None = None) -> str:
    """Keep the first N words for image-driven catalog search."""
    words = re.findall(r"[a-zA-Z0-9']+", (text or "").strip())
    if not words:
        return ""
    limit = max_words if max_words is not None else _IMAGE_PRODUCT_TERM_LIMIT
    return " ".join(words[:limit])


def _load_catalog_brands(db: Session | None, catalog_id: UUID | None) -> list[str]:
    if db is None or catalog_id is None:
        return []
    from app.services.catalog_brand_service import list_catalog_brands

    try:
        return list_catalog_brands(db, catalog_id)
    except Exception:
        logger.debug("catalog brand lookup failed", exc_info=True)
        return []


def _ground_terms_in_catalog(
    words: list[str],
    catalog_vocab: set[str] | None,
    *,
    limit: int | None = None,
) -> list[str]:
    """Keep terms this catalog uses; no colour stripping (hand cream stays intact)."""
    cleaned = [w.lower() for w in words if w and len(w) >= 2]
    if not cleaned:
        return []
    cap = limit if limit is not None else _IMAGE_PRODUCT_TERM_LIMIT
    if not catalog_vocab:
        return cleaned[:cap]
    from app.services.catalog_cache_service import token_variants
    from app.services.catalog_query_plan import type_tokens_equivalent

    grounded: list[str] = []
    seen: set[str] = set()
    for word in cleaned:
        variants = set(token_variants(word))
        if any(v in catalog_vocab for v in variants) or any(
            type_tokens_equivalent(word, item) for item in catalog_vocab
        ):
            key = word.lower()
            if key not in seen:
                seen.add(key)
                grounded.append(word)
    if grounded:
        return grounded[:cap]
    return cleaned[:cap]


def _ground_terms_from_text(
    text: str,
    catalog_vocab: set[str] | None,
    *,
    limit: int = 8,
) -> list[str]:
    from app.services.support_chat_service import _SEARCH_STOPWORDS

    words = [
        token
        for token in re.findall(r"[a-z0-9']+", (text or "").lower())
        if token not in _SEARCH_STOPWORDS and len(token) >= 2
    ]
    return _ground_terms_in_catalog(words, catalog_vocab, limit=limit)


def _token_matches_product_type_vocab(token: str, product_type_vocab: set[str] | None) -> bool:
    if not product_type_vocab:
        return False
    from app.services.catalog_cache_service import token_variants
    from app.services.catalog_query_plan import type_tokens_equivalent

    tl = (token or "").strip().lower()
    if not tl:
        return False
    variants = set(token_variants(tl))
    if any(v in product_type_vocab for v in variants):
        return True
    return any(type_tokens_equivalent(tl, item) for item in product_type_vocab)


def _rank_type_before_modifier(
    terms: list[str],
    *,
    color_parts: set[str],
    product_type_vocab: set[str] | None = None,
    priority_tokens: list[str] | None = None,
) -> list[str]:
    """Prefer distilled/catalog product-type nouns over marketing adjectives."""

    priority = {t.lower() for t in (priority_tokens or []) if t}

    def score(word: str) -> tuple[int, int]:
        wl = word.lower()
        bonus = 0
        if wl in priority:
            bonus += 100
        if _token_matches_product_type_vocab(wl, product_type_vocab):
            bonus += 60
        elif product_type_vocab:
            bonus -= 25
        penalty = 20 if wl in color_parts else 0
        return (bonus - penalty, len(wl))

    return sorted(dict.fromkeys(terms), key=score, reverse=True)


def refine_image_catalog_search_query(
    query: str,
    *,
    vision_query: str = "",
    description: str = "",
    catalog_vocab: set[str] | None = None,
    catalog_brands: list[str] | None = None,
    product_type_vocab: set[str] | None = None,
    distilled_query: str = "",
) -> str:
    """Prefer product-type tokens over a lone fabric/finish word (satin → nighty)."""
    q = (query or "").strip()
    distilled = (distilled_query or "").strip()
    if distilled:
        pinned = assemble_image_catalog_search_query(
            terms=_ground_terms_from_text(
                distilled, catalog_vocab, limit=_IMAGE_PRODUCT_TERM_LIMIT,
            ),
            catalog_vocab=catalog_vocab,
            catalog_brands=catalog_brands,
            source_text=distilled,
        )
        if pinned:
            return pinned

    blob = " ".join(part for part in (vision_query, description, q) if part).strip()
    if not blob:
        return q

    from app.services.catalog_query_plan import known_color_tokens

    color_parts = known_color_tokens()
    grounded = _ground_terms_from_text(blob, catalog_vocab, limit=8)
    if not grounded:
        return q

    priority = _ground_terms_from_text(distilled, catalog_vocab, limit=4)
    ranked = _rank_type_before_modifier(
        grounded,
        color_parts=color_parts,
        product_type_vocab=product_type_vocab,
        priority_tokens=priority,
    )
    q_tokens = re.findall(r"[a-z0-9']+", q.lower())

    needs_type_anchor = (
        not q
        or len(q_tokens) <= 1
        and len(ranked) >= 2
        and ranked[0].lower() != (q_tokens[0] if q_tokens else "")
    )
    if not needs_type_anchor and q:
        return q

    pick = ranked[:_IMAGE_PRODUCT_TERM_LIMIT]
    if not pick:
        return q

    rebuilt = assemble_image_catalog_search_query(
        terms=pick,
        catalog_vocab=catalog_vocab,
        catalog_brands=catalog_brands,
        source_text=blob,
    )
    return rebuilt or q


def merge_image_search_with_analysis(
    search_message: str,
    analysis: Any,
    *,
    catalog_vocab: set[str] | None = None,
    catalog_brands: list[str] | None = None,
    vision_description: str = "",
    product_type_vocab: set[str] | None = None,
    distilled_query: str = "",
) -> str:
    """When analyze names a product type, use it instead of a material-only distill."""
    base = (search_message or "").strip()
    distilled = (distilled_query or "").strip()
    priority = _ground_terms_from_text(distilled, catalog_vocab, limit=4)

    if priority:
        pinned = assemble_image_catalog_search_query(
            terms=priority[:_IMAGE_PRODUCT_TERM_LIMIT],
            catalog_vocab=catalog_vocab,
            catalog_brands=catalog_brands,
            source_text=" ".join(part for part in (distilled, vision_description, base) if part),
        )
        if pinned:
            return pinned

    intent = str(getattr(analysis, "search_intent", "") or "").strip()
    term_lists = list(getattr(analysis, "product_search_terms", None) or [])
    term_lists.extend(getattr(analysis, "beta_search_terms", None) or [])
    analyze_blob = " ".join([intent, " ".join(str(t) for t in term_lists if str(t).strip())])
    source = " ".join(
        part for part in (vision_description, analyze_blob, base) if part
    ).strip()
    if not source:
        return base

    from app.services.catalog_query_plan import known_color_tokens

    color_parts = known_color_tokens()
    grounded = _ground_terms_from_text(source, catalog_vocab, limit=8)
    if not grounded:
        return base

    ranked = _rank_type_before_modifier(
        grounded,
        color_parts=color_parts,
        product_type_vocab=product_type_vocab,
        priority_tokens=priority,
    )
    base_tokens = set(re.findall(r"[a-z0-9']+", base.lower()))
    analyze_tokens = set(re.findall(r"[a-z0-9']+", analyze_blob.lower()))

    # Replace a lone material/finish token when analyze/vision named a type too.
    if len(base_tokens) <= 1 and len(ranked) >= 2:
        pick = ranked[:_IMAGE_PRODUCT_TERM_LIMIT]
    elif analyze_tokens - base_tokens - color_parts:
        extra = [t for t in ranked if t.lower() in analyze_tokens or t in ranked[:2]]
        pick = extra[:_IMAGE_PRODUCT_TERM_LIMIT] or ranked[:_IMAGE_PRODUCT_TERM_LIMIT]
    else:
        return base

    merged = assemble_image_catalog_search_query(
        terms=pick,
        catalog_vocab=catalog_vocab,
        catalog_brands=catalog_brands,
        source_text=source,
    )
    return merged or base


def assemble_image_catalog_search_query(
    *,
    brand_text: str = "",
    product_text: str = "",
    terms: list[str] | None = None,
    catalog_vocab: set[str] | None = None,
    catalog_brands: list[str] | None = None,
    source_text: str = "",
) -> str:
    """Build a short catalog query grounded in this store's brands and vocabulary.

    Brand is included only when visible text matches a brand this catalog sells.
    Product words are filtered through the same vocabulary grounding as typed chat.
    """
    from app.services.catalog_brand_service import extract_brands_from_message

    raw_product = product_text.strip()
    if terms:
        raw_product = raw_product or " ".join(str(t).strip() for t in terms if str(t).strip())
    if terms or raw_product:
        product_words = _ground_terms_in_catalog(
            terms or re.findall(r"[a-zA-Z0-9']+", raw_product),
            catalog_vocab,
        )
    else:
        product_words = re.findall(
            r"[a-zA-Z0-9']+",
            compact_shopper_query(
                source_text,
                catalog_vocab=catalog_vocab,
                max_words=_IMAGE_PRODUCT_TERM_LIMIT,
            ),
        )

    brand_blob = " ".join(
        part for part in (brand_text, source_text, raw_product) if part
    ).strip()
    matched_brands = extract_brands_from_message(brand_blob, catalog_brands or [])

    out: list[str] = []
    seen: set[str] = set()
    if matched_brands:
        for token in re.findall(r"[a-zA-Z0-9']+", matched_brands[0]):
            key = token.lower()
            if key not in seen:
                seen.add(key)
                out.append(token)
    for token in product_words:
        key = token.lower()
        if key not in seen:
            seen.add(key)
            out.append(token)
    return " ".join(out)


def compact_shopper_query(
    text: str,
    *,
    catalog_vocab: set[str] | None = None,
    max_words: int | None = None,
) -> str:
    """Turn a vision caption into a short catalog query using this store's words.

    Packaging copy ("gold canister", "20% extra free", "suitable for all types")
    is not a shopper query. Tokens that appear in this catalog stay; the rest
    are dropped. When the catalog has none of those words, the first few
    content words are kept so search still has something to run.
    """
    from app.services.support_chat_service import _SEARCH_STOPWORDS

    words = [
        token
        for token in re.findall(r"[a-z0-9]+", (text or "").lower())
        if token not in _SEARCH_STOPWORDS and len(token) >= 2
    ]
    if not words:
        return ""
    limit = max_words if max_words is not None else _MAX_SHOPPER_QUERY_WORDS
    vocab = catalog_vocab or set()
    if vocab:
        from app.services.catalog_cache_service import token_variants
        from app.services.catalog_query_plan import type_tokens_equivalent

        grounded: list[str] = []
        for word in words:
            variants = set(token_variants(word))
            if any(v in vocab for v in variants) or any(
                type_tokens_equivalent(word, item) for item in vocab
            ):
                grounded.append(word)
        if grounded:
            from app.services.catalog_query_plan import KNOWN_COLORS

            color_tokens = {part for color in KNOWN_COLORS for part in color.split()}
            without_colors = [w for w in grounded if w not in color_tokens]
            keep = without_colors or grounded
            return " ".join(keep[:limit])
    return " ".join(words[:limit])


def _load_catalog_vocab(db: Session | None, catalog_id: UUID | None) -> set[str]:
    if db is None or catalog_id is None:
        return set()
    from app.services.support_chat_service import _catalog_vocabulary

    return _catalog_vocabulary(db, catalog_id)


def _vision_looks_like_support_issue(text: str) -> bool:
    """Support/defect photo - not a catalog shopping request."""
    from app.services.chat_orchestrator.intent_router import _has_support_signal

    normalized = (text or "").strip()
    if not normalized:
        return False
    if _has_support_signal(normalized):
        return True
    return bool(_VISION_SUPPORT_EXTRA_RE.search(normalized))


def media_text_suggests_catalog_search(
    text: str,
    *,
    catalog_linked: bool,
    db: Session | None = None,
    catalog_id: UUID | None = None,
    catalog_vocab: set[str] | None = None,
) -> bool:
    """Store-aware: generic shop signals + this catalog's vocabulary."""
    if not catalog_linked:
        return False
    normalized = (text or "").strip()
    if not normalized:
        return False

    from app.services.chat_orchestrator.intent_router import (
        message_suggests_catalog_search,
    )
    from app.services.support_chat_service import (
        _message_has_policy,
        _message_looks_like_shopping,
        _names_catalog_product,
    )

    vocab = catalog_vocab if catalog_vocab is not None else _load_catalog_vocab(db, catalog_id)

    if _message_has_policy(normalized) and not _names_catalog_product(normalized, vocab or None):
        return False

    if message_suggests_catalog_search(normalized, catalog_linked=True):
        return True

    return _message_looks_like_shopping(normalized, catalog_vocab=vocab or None)


async def download_whatsapp_media(access_token: str, media_id: str) -> tuple[bytes, str]:
    """Fetch media bytes + MIME type from Meta Cloud API."""
    mid = (media_id or "").strip()
    if not mid:
        raise ValueError("Missing media_id")
    headers = {"Authorization": f"Bearer {access_token}"}
    async with httpx.AsyncClient(timeout=60.0) as client:
        meta_resp = await client.get(f"{GRAPH_BASE}/{mid}", headers=headers)
        meta_resp.raise_for_status()
        meta = meta_resp.json()
        url = meta.get("url")
        mime = (meta.get("mime_type") or "application/octet-stream").strip()
        if not url:
            raise ValueError("Meta media URL missing")
        data_resp = await client.get(url, headers=headers)
        data_resp.raise_for_status()
        return data_resp.content, mime


def speech_language_code(store_language: str | None) -> str:
    """ISO-639-1 code for the store's language, or "" to let Whisper detect it."""
    code = str(store_language or "").strip().lower().replace("-", "_")
    base = code.split("_")[0]
    return base if len(base) == 2 else ""


def transcribe_whatsapp_audio(
    audio_bytes: bytes,
    *,
    mime_type: str = "audio/ogg",
    language: str = "",
) -> str:
    """Speech-to-text for inbound voice notes.

    ``language`` is the store's own language. Left empty, Whisper detects it -
    which is what a store serving Urdu or Arabic voice notes needs.
    """
    from app.utils.openai_client import openai_client

    if not audio_bytes:
        raise ValueError("Empty audio")
    if len(audio_bytes) > _MAX_AUDIO_BYTES:
        raise ValueError("Audio file too large")
    client = openai_client()
    ext = "ogg"
    if "mpeg" in mime_type or "mp3" in mime_type:
        ext = "mp3"
    elif "wav" in mime_type:
        ext = "wav"
    elif "mp4" in mime_type or "m4a" in mime_type:
        ext = "m4a"
    kwargs: dict[str, Any] = {
        "model": "whisper-1",
        "file": (f"voice.{ext}", audio_bytes, mime_type or "audio/ogg"),
    }
    lang = speech_language_code(language)
    if lang:
        kwargs["language"] = lang
    transcript = client.audio.transcriptions.create(**kwargs)
    text = (getattr(transcript, "text", None) or "").strip()
    if not text:
        raise ValueError("Empty transcription")
    return text


@dataclass(frozen=True)
class VisionResult:
    """What the vision model saw, and what kind of message it belongs to."""

    description: str
    kind: str = ""  # "product", "support" or "other" - empty when unavailable
    # Short phrase to search the catalog with. The description is written for a
    # human and reads like a caption; searching on the whole caption matches
    # unrelated products on filler words ("gold", "suitable", "all types").
    query: str = ""


def analyze_whatsapp_image(
    image_bytes: bytes,
    *,
    mime_type: str = "image/jpeg",
    caption: str = "",
) -> VisionResult:
    """Vision summary plus the model's own product-vs-support call.

    Letting the model classify what it is looking at is what keeps this file
    free of product word lists: a store selling machine parts and a store
    selling lingerie both get a usable answer.
    """
    from app.utils.openai_client import openai_client

    if not image_bytes:
        raise ValueError("Empty image")
    if len(image_bytes) > _MAX_IMAGE_BYTES:
        raise ValueError("Image too large")
    mime = mime_type if mime_type.startswith("image/") else "image/jpeg"
    b64 = base64.standard_b64encode(image_bytes).decode("ascii")
    data_url = f"data:{mime};base64,{b64}"
    cap = (caption or "").strip()
    user_text = cap or "The customer sent this image on WhatsApp."
    client = openai_client()
    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[
            {
                "role": "system",
                "content": (
                    "You look at images a customer sent to a shop on WhatsApp. Reply as JSON: "
                    '{"kind": "product|support|other", "query": "...", "description": "..."}. '
                    '"product" means the customer is showing an item they want to buy or find. '
                    '"support" means damage, a defect, a receipt, an order screenshot or an error. '
                    '"other" is anything else. '
                    '"query" is what a shopper would type to find this item in a shop: the item '
                    "TYPE first (nighty, lipstick, hand cream, bra), then brand or colour if "
                    "visible. Never use only fabric or finish words (satin, cotton, matte). "
                    "Two to five words, no packaging or marketing wording. Leave \"query\" empty "
                    "unless kind is product. "
                    '"description" is the full picture for a human: what the item is, colour, '
                    "brand, size, label text, or the problem shown. Do not start with 'The image "
                    "shows'. Keep it under 120 words and never invent details."
                ),
            },
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": user_text},
                    {"type": "image_url", "image_url": {"url": data_url, "detail": "low"}},
                ],
            },
        ],
        max_tokens=300,
        response_format={"type": "json_object"},
    )
    return parse_vision_result(response.choices[0].message.content or "")


def distill_product_name_from_description(
    description: str,
    *,
    caption: str = "",
    catalog_vocab: set[str] | None = None,
    catalog_brands: list[str] | None = None,
) -> str:
    """Pass 2: catalog-grounded search terms from the photo analysis."""
    desc = (description or "").strip()
    if not desc:
        return ""
    from app.utils.openai_client import openai_client

    cap = (caption or "").strip()
    user = f"Photo analysis:\n{desc}"
    if cap:
        user = f"Customer caption: {cap}\n{user}"
    brand_hint = ""
    if catalog_brands:
        brand_hint = (
            "\nStore brands (use spelling only when that brand is visible on the product): "
            + ", ".join(catalog_brands[:40])
        )
    client = openai_client()
    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[
            {
                "role": "system",
                "content": (
                    "Extract a minimal catalog search query from a photo analysis. "
                    'Reply as JSON: {"brand": "...", "terms": ["...", "..."]}. '
                    '"brand": packaging or logo text if clearly visible, else empty string. '
                    '"terms": one or two words that would appear in this store\'s product titles. '
                    "Always include the ITEM TYPE (nighty, lipstick, cream, bra). "
                    "Never return only fabric, finish, or material words (satin, cotton, matte, "
                    "glossy). Omit fit, straps, packaging, size, and marketing copy. No sentences."
                    f"{brand_hint} "
                    'If this is not a product to buy, return {"brand": "", "terms": []}.'
                ),
            },
            {"role": "user", "content": user},
        ],
        max_tokens=64,
        temperature=0,
        response_format={"type": "json_object"},
    )
    return parse_distilled_product_name(
        response.choices[0].message.content or "",
        catalog_vocab=catalog_vocab,
        catalog_brands=catalog_brands,
        source_text=desc,
    )


def parse_distilled_product_name(
    raw: str,
    *,
    catalog_vocab: set[str] | None = None,
    catalog_brands: list[str] | None = None,
    source_text: str = "",
) -> str:
    """Read pass-2 JSON and build a store-grounded search string."""
    text = (raw or "").strip()
    if not text:
        return ""
    brand = ""
    terms: list[str] = []
    try:
        data = json.loads(text)
    except (ValueError, TypeError):
        data = None
    if isinstance(data, dict):
        brand = str(data.get("brand") or "").strip()
        legacy = str(data.get("product") or data.get("query") or "").strip()
        raw_terms = data.get("terms")
        if isinstance(raw_terms, list):
            terms = [str(t).strip() for t in raw_terms if str(t).strip()]
        elif legacy:
            terms = legacy.split()
    if not brand and not terms:
        return ""
    return assemble_image_catalog_search_query(
        brand_text=brand,
        terms=terms,
        catalog_vocab=catalog_vocab,
        catalog_brands=catalog_brands,
        source_text=source_text,
    )


def parse_vision_result(raw: str) -> VisionResult:
    """Read the vision JSON, falling back to plain text when it is not JSON."""
    text = (raw or "").strip()
    try:
        data = json.loads(text)
    except (ValueError, TypeError):
        data = None
    if not isinstance(data, dict):
        if not text:
            raise ValueError("Empty vision summary")
        return VisionResult(description=text)
    description = str(data.get("description") or "").strip()
    if not description:
        raise ValueError("Empty vision summary")
    kind = str(data.get("kind") or "").strip().lower()
    if kind not in (VISION_KIND_PRODUCT, VISION_KIND_SUPPORT, "other"):
        kind = ""
    return VisionResult(
        description=description,
        kind=kind,
        query=str(data.get("query") or "").strip(),
    )


def normalize_whatsapp_transcript(raw: str) -> str:
    """Light STT cleanup only (whitespace / ellipsis). No product-specific rewrites."""
    text = (raw or "").strip()
    if not text:
        return ""
    text = re.sub(r"\.{2,}", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def audio_transcript_is_follow_up(transcript: str) -> bool:
    """True when the voice note refers to the previous product, not a new search.

    A new ask ("you sell bra", including non-English STT) must not reuse the
    last image query. Short anaphora and colour/size-only lines still may.
    """
    text = (transcript or "").strip()
    if not text:
        return False
    if _AUDIO_FOLLOWUP_RE.match(text):
        return True
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    if not tokens or len(tokens) > 3:
        return False
    from app.services.catalog_query_plan import known_color_tokens

    filler = {
        "this", "that", "one", "please", "the", "in", "size", "colour", "color",
        "same",
    }
    color_parts = known_color_tokens()
    return all(t in color_parts or t in filler for t in tokens)


def audio_transcript_suggests_catalog_search(
    transcript: str,
    *,
    catalog_linked: bool,
    previous_customer_text: str = "",
    db: Session | None = None,
    catalog_id: UUID | None = None,
    catalog_vocab: set[str] | None = None,
) -> bool:
    """True when voice transcript should drive catalog search."""
    if not catalog_linked:
        return False

    normalized = normalize_whatsapp_transcript(transcript)
    prev = (previous_customer_text or "").strip()
    if not normalized and not prev:
        return False

    kwargs = {
        "catalog_linked": True,
        "db": db,
        "catalog_id": catalog_id,
        "catalog_vocab": catalog_vocab,
    }
    if normalized and media_text_suggests_catalog_search(normalized, **kwargs):
        return True

    combined = " ".join(part for part in (normalized, prev) if part).strip()
    if combined and combined != normalized:
        return media_text_suggests_catalog_search(combined, **kwargs)
    return False


def build_whatsapp_audio_search_message(
    transcript: str,
    *,
    previous_customer_text: str = "",
    db: Session | None = None,
    catalog_id: UUID | None = None,
) -> str:
    """Pass cleaned transcript into catalog routing.

    Previous image/text is appended only for short follow-ups ("this one",
    "in red"). A new product ask keeps the transcript alone.
    """
    normalized = normalize_whatsapp_transcript(transcript) or (transcript or "").strip()
    prev = (previous_customer_text or "").strip()
    base = normalized

    if (
        prev
        and audio_transcript_is_follow_up(normalized)
        and len(prev) >= _CONTEXT_APPEND_MIN_CHARS
        and prev.lower() not in base.lower()
    ):
        return f"{base}\n{prev[:400]}".strip()
    return base


def vision_image_suggests_catalog_search(
    caption: str,
    vision_summary: str,
    *,
    catalog_linked: bool,
    db: Session | None = None,
    catalog_id: UUID | None = None,
    catalog_vocab: set[str] | None = None,
    vision_kind: str = "",
) -> bool:
    """True when vision/caption text should drive normal catalog search.

    ``vision_kind`` is the vision model's own classification. When present it
    decides; the text heuristics below are the fallback for when it is not.
    """
    if not catalog_linked:
        return False

    cap = (caption or "").strip()
    vis = (vision_summary or "").strip()
    if not cap and not vis:
        return False

    from app.services.chat_orchestrator.intent_router import _has_shop_signal

    kwargs = {
        "catalog_linked": True,
        "db": db,
        "catalog_id": catalog_id,
        "catalog_vocab": catalog_vocab,
    }

    if cap and media_text_suggests_catalog_search(cap, **kwargs):
        return True

    kind = (vision_kind or "").strip().lower()
    if kind == VISION_KIND_SUPPORT:
        return _has_shop_signal(cap)
    if kind == VISION_KIND_PRODUCT:
        return True

    if vis and _vision_looks_like_support_issue(vis) and not _has_shop_signal(cap):
        return False

    combined = " ".join(part for part in (cap, vis) if part).strip()
    if combined and media_text_suggests_catalog_search(combined, **kwargs):
        return True

    # Generic product photo: descriptive vision text, not a support/defect image.
    if (
        vis
        and len(vis.split()) >= _MIN_VISION_WORDS_FOR_PRODUCT_PHOTO
        and not _vision_looks_like_support_issue(vis)
    ):
        return True

    return False


def build_whatsapp_image_search_message(
    caption: str,
    vision_summary: str,
    *,
    vision_query: str = "",
    catalog_vocab: set[str] | None = None,
    catalog_brands: list[str] | None = None,
) -> str:
    """Text fed into catalog search: grounded short query, not the caption essay."""
    product_text = (vision_query or "").strip()
    if product_text:
        return product_text
    fallback = (vision_summary or "").strip() or (caption or "").strip()
    if not fallback:
        return ""
    return assemble_image_catalog_search_query(
        product_text=fallback,
        catalog_vocab=catalog_vocab,
        catalog_brands=catalog_brands,
        source_text=fallback,
    ) or cap_image_catalog_search_query(fallback)


def format_whatsapp_media_context(
    *,
    media_type: str,
    vision_summary: str | None = None,
    catalog_search_used: bool = False,
) -> str:
    """Extra context for the reply LLM (vision always included for image turns)."""
    parts: list[str] = []
    if media_type == "image" and vision_summary:
        parts.append(f"WhatsApp image from customer (vision summary): {vision_summary}")
        if catalog_search_used:
            parts.append(
                "Catalog search was run on the live product database (SQL-style title match), "
                "not AI invention. Product cards below are those database rows only. "
                "If results may not match the photo, ask the customer to confirm or clarify."
            )
    elif media_type == "audio":
        parts.append("WhatsApp voice note was transcribed to text for this turn.")
        if catalog_search_used:
            parts.append(
                "Catalog search was run using the cleaned transcript (and recent context if any). "
                "If results are uncertain, ask the customer to confirm or clarify."
            )
    return "\n".join(parts)


def project_allows_whatsapp_media(project: Any, media_type: str) -> bool:
    if media_type == "image":
        return bool(getattr(project, "whatsapp_image_enabled", True))
    if media_type == "audio":
        return bool(getattr(project, "whatsapp_voice_in_enabled", True))
    return False
