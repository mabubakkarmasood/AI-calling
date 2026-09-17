"""Split shopping queries into product type vs color/size/cup filters.

Grounded in the current catalog's titles and vocabulary - no per-vertical
product lists. Fuzzy type matching is prefix-safe so "nighty" reaches
"nightie"/"nightdress" without matching "midnight".
"""
from __future__ import annotations

import re

KNOWN_COLORS = (
    "navy blue", "sky blue", "light blue", "dark blue", "off white", "hot pink",
    "rose gold", "baby pink", "sea green", "dark green", "light green",
    "black", "white", "red", "blue", "green", "yellow", "pink", "purple",
    "orange", "brown", "grey", "gray", "beige", "maroon", "navy",
    "gold", "silver", "cream", "ivory", "peach", "teal", "burgundy", "magenta",
    "lavender", "olive", "tan", "coral", "turquoise", "wine", "fuchsia",
    "mustard", "khaki", "charcoal", "violet", "indigo",
)

# Color words that are also common product-type nouns in titles (BB Cream, Gold Serum).
_AMBIGUOUS_TITLE_COLORS = frozenset({
    "cream", "gold", "silver", "wine", "orange", "ivory", "rose", "peach",
})
# Words that mark the token after them as a colour adjective, not a product form.
_COLOR_ADJECTIVE_PREV = frozenset({
    "in", "the", "a", "an", "color", "colour", "shade", "coloured", "colored",
})

_BAND_RE = re.compile(r"^(?:2[8-9]|3[0-9]|4[0-8])$")
_CUP_RE = re.compile(r"^[a-g]$", re.I)
_GLUED_BAND_CUP_RE = re.compile(
    r"\b(2[8-9]|3[0-9]|4[0-8])([a-g])\b",
    re.I,
)
_SPACED_BAND_CUP_RE = re.compile(
    r"\b(2[8-9]|3[0-9]|4[0-8])\s+([a-g])\b",
    re.I,
)
_BRA_CONTEXT_RE = re.compile(
    r"\b(bra|bras|brassiere|cup|cups|bust|band)\b",
    re.I,
)
_VOLUME_RE = re.compile(
    r"\b(\d+(?:\.\d+)?)\s*(ml|millilitre|milliliter|oz|g|kg|l|litre|liter)\b",
    re.I,
)
_VOLUME_GLUED_RE = re.compile(r"\b(\d+(?:\.\d+)?)(ml|oz|g|kg)\b", re.I)
_VOLUME_ALIASES = {
    "millilitre": "ml",
    "milliliter": "ml",
    "litre": "l",
    "liter": "l",
}
_APPAREL_LABELED_RE = re.compile(
    r"\b(?:size|sz)\s*[:\-]?\s*"
    r"(xxl|2xl|xl|xs|x-small|extra\s+small|small|medium|large|s|m|l)\b",
    re.I,
)
_APPAREL_WORD_RE = re.compile(
    r"\b(xxl|2xl|xl|xs|small|medium|large)\b",
    re.I,
)
_TRAILING_COLOR_RE = re.compile(
    r"[-\u2013\u2014|:]\s*([A-Za-z][A-Za-z ]{0,24})$",
)
_CUP_LABEL_RE = re.compile(
    r"\b([a-g])\s*cup\b|\bcup\s*([a-g])\b",
    re.I,
)

_APPAREL_CANON = {
    "xs": "XS", "xsmall": "XS", "x-small": "XS", "extrasmall": "XS",
    "extra small": "XS",
    "s": "S", "small": "S",
    "m": "M", "medium": "M",
    "l": "L", "large": "L",
    "xl": "XL", "extralarge": "XL", "extra large": "XL",
    "xxl": "XXL", "2xl": "XXL",
}


def levenshtein(left: str, right: str) -> int:
    """Edit distance; used only for short catalog type tokens."""
    a = (left or "").lower()
    b = (right or "").lower()
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    if abs(len(a) - len(b)) > 2:
        return 99
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        curr = [i]
        for j, cb in enumerate(b, start=1):
            ins = curr[j - 1] + 1
            delete = prev[j] + 1
            sub = prev[j - 1] + (ca != cb)
            curr.append(min(ins, delete, sub))
        prev = curr
    return prev[-1]


def _common_prefix_len(left: str, right: str) -> int:
    n = 0
    for ca, cb in zip(left, right):
        if ca != cb:
            break
        n += 1
    return n


def type_tokens_equivalent(left: str, right: str) -> bool:
    """True when two type tokens are the same product word on this catalog.

    Requires a shared prefix of at least 5 letters so "nighty" matches
    "nightie"/"nightdress" but "night" inside "midnight" does not.
    """
    a = (left or "").lower().strip()
    b = (right or "").lower().strip()
    if not a or not b:
        return False
    if a == b:
        return True
    if min(len(a), len(b)) < 4:
        return False
    prefix = _common_prefix_len(a, b)
    if prefix < 5:
        return False
    dist = levenshtein(a, b)
    if dist <= 1:
        return True
    if dist <= 2 and min(len(a), len(b)) >= 6:
        return True
    # Both tokens extend the shared stem: nighty <-> nightdress, not night <-> nightcream.
    return len(a) > prefix and len(b) > prefix


def expand_type_tokens(words: list[str] | None, vocab: set[str] | None) -> list[str]:
    """Add catalog-vocab aliases for each type word (recall only, not AND terms)."""
    out: list[str] = []
    seen: set[str] = set()
    vocab_l = {str(v).lower().strip() for v in (vocab or set()) if str(v).strip()}
    for raw in words or []:
        word = str(raw).lower().strip()
        if not word or word in seen:
            continue
        seen.add(word)
        out.append(word)
        if not vocab_l or len(word) < 4:
            continue
        for item in vocab_l:
            if item not in seen and type_tokens_equivalent(word, item):
                seen.add(item)
                out.append(item)
    return out


def _canonical_apparel(value: str) -> str:
    key = re.sub(r"[\s\-_]+", "", (value or "").lower().strip())
    spaced = (value or "").lower().strip()
    return _APPAREL_CANON.get(spaced) or _APPAREL_CANON.get(key) or ""


def _extract_volume(text: str) -> str:
    m = _VOLUME_RE.search(text)
    if m:
        unit = _VOLUME_ALIASES.get(m.group(2).lower(), m.group(2).lower())
        return f"{m.group(1)} {unit}"
    m2 = _VOLUME_GLUED_RE.search(text)
    if m2:
        return f"{m2.group(1)}{m2.group(2).lower()}"
    return ""


def known_color_tokens(*, extra_colors: list[str] | None = None) -> set[str]:
    """Color words from defaults plus this catalog's product color field."""
    parts = {part for color in KNOWN_COLORS for part in color.split()}
    if extra_colors:
        from app.services.catalog_color_service import catalog_color_token_parts

        parts |= catalog_color_token_parts(extra_colors)
    return parts


def merged_known_colors(*, extra_colors: list[str] | None = None) -> tuple[str, ...]:
    """Full color phrases: global defaults plus per-catalog colors."""
    seen: set[str] = set()
    out: list[str] = []
    for color in KNOWN_COLORS:
        key = color.lower()
        if key not in seen:
            seen.add(key)
            out.append(color)
    for color in extra_colors or []:
        key = (color or "").strip().lower()
        if key and key not in seen:
            seen.add(key)
            out.append(key)
    return tuple(out)


def ambiguous_color_is_product_form(color: str, text: str) -> bool:
    """True when an ambiguous colour word is the product type, not a colour filter.

    "hand cream" / "BB cream" / "night cream" name a product. "cream dress" or
    "in cream" still mean the colour.
    """
    color_l = (color or "").strip().lower()
    if color_l not in _AMBIGUOUS_TITLE_COLORS:
        return False
    tokens = re.findall(r"[a-z0-9]+", (text or "").lower())
    color_parts = known_color_tokens()
    for i, tok in enumerate(tokens):
        if tok != color_l or i == 0:
            continue
        prev = tokens[i - 1]
        if prev in _COLOR_ADJECTIVE_PREV or prev in color_parts:
            continue
        return True
    return False


def _extract_color(text: str) -> str:
    tl = (text or "").lower()
    for color in KNOWN_COLORS:
        if re.search(rf"(?<![a-z]){re.escape(color)}(?![a-z])", tl):
            return color
    return ""


def _extract_trailing_color(text: str) -> str:
    m = _TRAILING_COLOR_RE.search((text or "").strip())
    if not m:
        return ""
    raw = m.group(1).strip().lower()
    for color in KNOWN_COLORS:
        if raw == color or raw.endswith(f" {color}"):
            return color
    return ""


def _extract_title_color(text: str) -> str:
    trailing = _extract_trailing_color(text)
    if trailing:
        return trailing
    tl = (text or "").lower()
    for color in KNOWN_COLORS:
        if color in _AMBIGUOUS_TITLE_COLORS:
            continue
        if re.search(rf"(?<![a-z]){re.escape(color)}(?![a-z])", tl):
            return color
    return ""


def _content_words_besides_band_cup(text: str, band: str, cup: str) -> list[str]:
    skip = {
        "size", "sz", "the", "a", "an", "do", "you", "have", "please", "need",
        "want", "in", "for", "me", "my", "i", "is", "are", "this", "that",
        band.lower(), cup.lower(),
    }
    skip.update(KNOWN_COLORS)
    words = re.findall(r"[a-z0-9]+", (text or "").lower())
    return [w for w in words if w not in skip and len(w) >= 2]


def _extract_band_cup(text: str, *, require_bra_context_for_spaced: bool) -> tuple[str, str]:
    glued = _GLUED_BAND_CUP_RE.search(text)
    if glued:
        return glued.group(1), glued.group(2).upper()
    spaced = _SPACED_BAND_CUP_RE.search(text)
    if not spaced:
        return "", ""
    band, cup = spaced.group(1), spaced.group(2).upper()
    if not require_bra_context_for_spaced:
        return band, cup
    if _BRA_CONTEXT_RE.search(text):
        return band, cup
    leftover = _content_words_besides_band_cup(text, band, cup)
    if not leftover:
        return band, cup
    return "", ""


def parse_variants_from_text(
    text: str,
    *,
    from_title: bool = False,
) -> tuple[str, str, str]:
    """Return (color, size, cup) extracted from a customer message or a title."""
    raw = text or ""
    volume = _extract_volume(raw)
    band, cup = ("", "")
    if not volume:
        band, cup = _extract_band_cup(
            raw,
            require_bra_context_for_spaced=not from_title,
        )
    size = volume or band
    if not size:
        labeled = _APPAREL_LABELED_RE.search(raw)
        if labeled:
            size = _canonical_apparel(labeled.group(1))
        else:
            word = _APPAREL_WORD_RE.search(raw)
            if word:
                size = _canonical_apparel(word.group(1))
    if not cup:
        labeled_cup = _CUP_LABEL_RE.search(raw)
        if labeled_cup:
            cup = (labeled_cup.group(1) or labeled_cup.group(2) or "").upper()
    if from_title:
        color = _extract_title_color(raw)
    else:
        color = _extract_color(raw)
        if color in _AMBIGUOUS_TITLE_COLORS:
            if ambiguous_color_is_product_form(color, raw):
                color = ""
            else:
                type_words = [
                    w for w in re.findall(r"[a-z]{3,}", raw.lower())
                    if w != color and w not in color.split()
                    and w not in {"size", "cup", "the", "for", "and", "with"}
                ]
                if not type_words:
                    color = ""
    return color, size or "", cup or ""


def fill_variants_from_title(
    name: str,
    *,
    color: str = "",
    size: str = "",
    cup_size: str = "",
) -> tuple[str, str, str]:
    """Fill empty color/size/cup columns from the product title."""
    parsed_color, parsed_size, parsed_cup = parse_variants_from_text(
        name, from_title=True,
    )
    return (
        (color or "").strip() or parsed_color,
        (size or "").strip() or parsed_size,
        (cup_size or "").strip() or parsed_cup,
    )


def cup_in_title(cup: str, title: str) -> bool:
    """True when the cup letter is a real size in the title, not a letter in Gold/EDP."""
    wanted = (cup or "").strip().lower()
    name = (title or "").strip()
    if not wanted or not name or not _CUP_RE.match(wanted):
        return False
    if _GLUED_BAND_CUP_RE.search(name) and any(
        m.group(2).lower() == wanted for m in _GLUED_BAND_CUP_RE.finditer(name)
    ):
        return True
    if _SPACED_BAND_CUP_RE.search(name) and any(
        m.group(2).lower() == wanted for m in _SPACED_BAND_CUP_RE.finditer(name)
    ):
        return True
    if _CUP_LABEL_RE.search(name):
        m = _CUP_LABEL_RE.search(name)
        letter = (m.group(1) or m.group(2) or "").lower()
        if letter == wanted:
            return True
    return False


def size_in_title(size: str, title: str) -> bool:
    """Whole-word / glued band match so 36 does not hit 136 or 360ml."""
    wanted = (size or "").strip().lower()
    name = (title or "").strip()
    if not wanted or not name:
        return False
    compact_want = wanted.replace(" ", "")
    compact_name = re.sub(r"[\s\-]+", "", name.lower())
    if re.search(r"[a-z]", compact_want):
        return compact_want in compact_name
    if re.search(rf"(?<![a-z0-9]){re.escape(wanted)}(?![a-z0-9])", name, re.I):
        return True
    if _BAND_RE.match(wanted) and re.search(
        rf"(?<![a-z0-9]){re.escape(wanted)}[a-g](?![a-z0-9])", name, re.I,
    ):
        return True
    return False
