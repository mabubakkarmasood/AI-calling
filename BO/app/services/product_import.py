"""Product catalog CSV/XLSX import - parse, map columns, validate rows."""
from __future__ import annotations

import csv
import html
import io
import logging
import re
from decimal import Decimal, InvalidOperation
from typing import Any

from app.services.product_audience import normalize_audience, resolve_product_audience
from app.services.catalog_query_plan import fill_variants_from_title

logger = logging.getLogger(__name__)

MAX_FILE_SIZE_BYTES = 20 * 1024 * 1024  # 20 MB
BATCH_SIZE = 500


def product_variant_key(
    name: str,
    color: str | None = None,
    size: str | None = None,
    cup_size: str | None = None,
) -> str:
    """Unique import key: same name allowed when color/size/cup differ."""
    n = (name or "").strip().lower()
    c = (color or "").strip().lower()
    s = (size or "").strip().lower()
    cup = (cup_size or "").strip().lower()
    return f"{n}|{c}|{s}|{cup}"


_HEX6 = re.compile(r"^#([0-9A-Fa-f]{6})$")
_HEX3 = re.compile(r"^#([0-9A-Fa-f]{3})$")


def normalize_color_hex(value: str | None) -> str | None:
    """Normalize #RGB or #RRGGBB for website swatches."""
    s = (value or "").strip()
    if not s:
        return None
    if not s.startswith("#"):
        if re.fullmatch(r"[0-9A-Fa-f]{6}", s):
            s = f"#{s}"
        elif re.fullmatch(r"[0-9A-Fa-f]{3}", s):
            s = f"#{s}"
        else:
            return None
    m6 = _HEX6.match(s)
    if m6:
        return f"#{m6.group(1).upper()}"
    m3 = _HEX3.match(s)
    if m3:
        h = m3.group(1).upper()
        return f"#{h[0]}{h[0]}{h[1]}{h[1]}{h[2]}{h[2]}"
    return None


PRODUCT_FIELDS = frozenset({
    "name",
    "brand",
    "description",
    "price",
    "discount_price",
    "currency",
    "category",
    "image_url",
    "store_url",
    "store_product_id",
    "color",
    "color_hex",
    "size",
    "cup_size",
    "meta_keywords",
    "audience",
    "is_active",
    "sort_order",
    "skip",
})

EXACT_HEADER_MAP = {
    "name": "name",
    "product name": "name",
    "product_name": "name",
    "title": "name",
    "product": "name",
    "product title": "name",
    "brand": "brand",
    "brand name": "brand",
    "brand_name": "brand",
    "manufacturer": "brand",
    "vendor": "brand",
    "description": "description",
    "desc": "description",
    "details": "description",
    "long description": "description",
    "short description": "description",
    "price": "price",
    "unit price": "price",
    "unit_price": "price",
    "list price": "price",
    "list_price": "price",
    "regular price": "price",
    "regular_price": "price",
    "mrp": "price",
    "cost": "price",
    "amount": "price",
    "discount_price": "discount_price",
    "discount price": "discount_price",
    "discounted price": "discount_price",
    "discounted_price": "discount_price",
    "sale price": "discount_price",
    "sale_price": "discount_price",
    "offer price": "discount_price",
    "offer_price": "discount_price",
    "special price": "discount_price",
    "special_price": "discount_price",
    "currency": "currency",
    "currency code": "currency",
    "currency_code": "currency",
    "curr": "currency",
    "iso currency": "currency",
    "category": "category",
    "type": "category",
    "product category": "category",
    "product_category": "category",
    "image_url": "image_url",
    "image url": "image_url",
    "image": "image_url",
    "photo": "image_url",
    "picture": "image_url",
    "thumbnail": "image_url",
    "store_url": "store_url",
    "store url": "store_url",
    "product url": "store_url",
    "product_url": "store_url",
    "website url": "store_url",
    "website_url": "store_url",
    "link": "store_url",
    "url": "store_url",
    "store_product_id": "store_product_id",
    "store product id": "store_product_id",
    "product id": "store_product_id",
    "product_id": "store_product_id",
    "merchant product id": "store_product_id",
    "merchant_product_id": "store_product_id",
    "woocommerce id": "store_product_id",
    "shopify id": "store_product_id",
    "color": "color",
    "colour": "color",
    "product color": "color",
    "product_color": "color",
    "color_hex": "color_hex",
    "color hex": "color_hex",
    "colour hex": "color_hex",
    "hex": "color_hex",
    "hex color": "color_hex",
    "size": "size",
    "product size": "size",
    "product_size": "size",
    "cup_size": "cup_size",
    "cup size": "cup_size",
    "meta_keywords": "meta_keywords",
    "meta keywords": "meta_keywords",
    "keywords": "meta_keywords",
    "search keywords": "meta_keywords",
    "tags": "meta_keywords",
    "audience": "audience",
    "gender": "audience",
    "target audience": "audience",
    "target_audience": "audience",
    "is_active": "is_active",
    "active": "is_active",
    "visible": "is_active",
    "enabled": "is_active",
    "sort_order": "sort_order",
    "sort order": "sort_order",
    "order": "sort_order",
    "position": "sort_order",
    "rank": "sort_order",
}

KEYWORD_MAP = {
    "name": ["product name", "product_name", "item name", "item_name", "product title"],
    "brand": ["brand name", "brand_name", "manufacturer", "vendor", "label"],
    "description": ["product description", "product_description", "long description", "short description"],
    "price": ["list price", "list_price", "retail price", "regular price", "unit price", "mrp"],
    "discount_price": ["discount price", "discount_price", "sale price", "sale_price", "offer price", "special price"],
    "currency": ["curr", "currency code"],
    "category": ["product type", "product_type", "group", "department"],
    "is_active": ["is active", "is_visible", "in stock", "published"],
    "sort_order": ["display order", "display_order", "sort index"],
    "store_url": ["product link", "product_link", "product page", "website link"],
    "store_product_id": ["merchant id", "merchant_id", "woocommerce id", "shopify id", "item id"],
    "color": ["colour", "product color", "product_color"],
    "color_hex": ["color hex", "colour hex", "hex color", "hex"],
    "size": ["product size", "product_size", "dimensions"],
    "cup_size": ["cup size", "cup_size", "second size", "secondary size"],
    "meta_keywords": ["meta keywords", "keywords", "search keywords", "tags", "search tags"],
    "audience": ["target audience", "gender", "for men", "for women"],
}


def strip_html_text(text: str) -> str:
    """Convert HTML description to plain text for storage and display."""
    if not text:
        return ""
    cleaned = re.sub(r"<[^>]+>", " ", text)
    cleaned = html.unescape(cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def normalize_meta_keywords(value: str | None) -> str | None:
    """Comma-separated meta keywords for catalog search. Empty if unused."""
    raw = strip_html_text(value or "")
    if not raw:
        return None
    parts = [p.strip()[:40] for p in re.split(r"[,;\n]+", raw) if p.strip()]
    if not parts:
        parts = [p for p in raw.split() if p]
    out = ", ".join(parts[:30]).strip()[:500]
    return out or None


def import_patch_for_existing_row(
    pdata: dict[str, Any],
    *,
    existing_brand: str | None,
    existing_meta: str | None,
) -> dict[str, Any]:
    """Fields to merge onto an existing product when CSV row is a duplicate."""
    patch: dict[str, Any] = {}
    csv_brand = (pdata.get("brand") or "").strip() or None
    if csv_brand and not (existing_brand or "").strip():
        patch["brand"] = csv_brand
    csv_meta = pdata.get("meta_keywords")
    if csv_meta:
        normalized = normalize_meta_keywords(str(csv_meta))
        if normalized and normalized != (existing_meta or "").strip():
            patch["meta_keywords"] = normalized
    return patch


def _image_column_score(header: str) -> int:
    h = header.lower().replace("_", " ")
    if "video" in h or "catalog" in h and "url" in h:
        return -1
    if "full" in h:
        return 4
    if "medium" in h or "med" in h:
        return 3
    if "large" in h or "big" in h:
        return 3
    if "small" in h or "thumb" in h or "thumbnail" in h:
        return 1
    if "image" in h or "photo" in h or "picture" in h or "img" in h:
        return 2
    # Header is itself a URL (some exports use the first image URL as the header).
    if h.startswith("http") or "/images" in h:
        return 2
    return 0


def fallback_map_product_columns(headers: list[str]) -> dict[str, str]:
    """Keyword-based column mapping with best image column selection."""
    mapping: dict[str, str] = {}
    used_fields: set[str] = set()

    skip_patterns = [
        "slug", "sku", "barcode", "ean", "upc", "video", "created", "updated",
        "modified", "timestamp", "meta", "seo", "canonical", "handle",
    ]

    def should_skip(header: str) -> bool:
        h = header.lower()
        return any(p in h for p in skip_patterns)

    for header in headers:
        if should_skip(header):
            continue
        h_norm = header.lower().strip()
        h_key = h_norm.replace(" ", "_")
        field = ""
        if h_norm in EXACT_HEADER_MAP:
            field = EXACT_HEADER_MAP[h_norm]
        elif h_key in EXACT_HEADER_MAP:
            field = EXACT_HEADER_MAP[h_key]
        else:
            for target, keywords in KEYWORD_MAP.items():
                if target in used_fields:
                    continue
                for kw in keywords:
                    kw_norm = kw.replace(" ", "_")
                    if kw_norm in h_key or h_key in kw_norm or kw == h_norm:
                        field = target
                        break
                if field:
                    break
        if not field or field == "image_url" or field in used_fields:
            continue
        mapping[header] = field
        used_fields.add(field)

    # Best image column (full > medium > generic > small)
    best_image: tuple[int, str] | None = None
    for header in headers:
        score = _image_column_score(header)
        if score > 0 and (best_image is None or score > best_image[0]):
            best_image = (score, header)
    if best_image:
        mapping[best_image[1]] = "image_url"

    return mapping


def map_product_columns(headers: list[str]) -> dict[str, str]:
    """Alias for fallback mapping."""
    return fallback_map_product_columns(headers)


def merge_product_mappings(ai_mapping: dict[str, str], fallback: dict[str, str]) -> dict[str, str]:
    """Merge AI mapping with fallback; ensure name + image_url when possible."""
    merged: dict[str, str] = {}
    for src in (fallback, ai_mapping):
        for col, field in src.items():
            if field and field != "skip":
                merged[col] = field

    fields = set(merged.values())
    if "name" not in fields:
        for col, field in fallback.items():
            if field == "name":
                merged[col] = "name"
                break

    # One image_url column only - prefer AI/fallback full image
    image_cols = [c for c, f in merged.items() if f == "image_url"]
    if len(image_cols) > 1:
        best = max(image_cols, key=lambda h: _image_column_score(h))
        for col in image_cols:
            if col != best:
                del merged[col]

    return merged


def parse_upload_file(content: bytes, filename: str) -> tuple[list[str], list[dict[str, str]]]:
    """Parse CSV or XLSX into headers and row dicts."""
    filename_lower = (filename or "").lower()
    raw_rows: list[dict[str, str]] = []
    headers: list[str] = []

    if filename_lower.endswith(".csv"):
        text = content.decode("utf-8-sig", errors="ignore")
        reader = csv.DictReader(io.StringIO(text))
        headers = [h.strip() for h in (reader.fieldnames or []) if h]
        for row in reader:
            cleaned = {k.strip(): (v.strip() if v else "") for k, v in row.items() if k}
            if any(cleaned.values()):
                raw_rows.append(cleaned)
    elif filename_lower.endswith((".xlsx", ".xls")):
        from openpyxl import load_workbook

        wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        sheet = wb.active
        for i, row in enumerate(sheet.iter_rows(values_only=True)):
            vals = [str(c).strip() if c is not None else "" for c in row]
            if i == 0:
                headers = [v for v in vals if v]
                continue
            if not any(vals):
                continue
            row_dict = {headers[j]: vals[j] for j in range(min(len(headers), len(vals)))}
            raw_rows.append(row_dict)
        wb.close()
    else:
        raise ValueError("Only CSV and XLSX files are supported.")

    return headers, raw_rows


def _parse_bool(value: str) -> bool | None:
    v = (value or "").strip().lower()
    if not v:
        return None
    if v in ("true", "1", "yes", "y", "active", "enabled", "visible"):
        return True
    if v in ("false", "0", "no", "n", "inactive", "disabled", "hidden"):
        return False
    return None


def _parse_price(value: str) -> float | None:
    v = (value or "").strip()
    if not v:
        return None
    v = re.sub(r"[^\d.\-]", "", v.replace(",", ""))
    if not v:
        return None
    try:
        return float(Decimal(v))
    except (InvalidOperation, ValueError):
        return None


def _parse_sort_order(value: str) -> int | None:
    v = (value or "").strip()
    if not v:
        return None
    try:
        return int(float(v))
    except ValueError:
        return None


def _looks_like_url(val: str) -> bool:
    v = (val or "").strip().lower()
    return v.startswith("http://") or v.startswith("https://")


_CURRENCY_ALIASES: dict[str, str] = {
    "US DOLLAR": "USD",
    "DOLLAR": "USD",
    "EURO": "EUR",
    "POUND": "GBP",
    "BRITISH POUND": "GBP",
    "INDIAN RUPEE": "INR",
    "RUPEE": "INR",
    "PAKISTANI RUPEE": "PKR",
    "PAK RUPEE": "PKR",
    "UAE DIRHAM": "AED",
    "DIRHAM": "AED",
    "SAUDI RIYAL": "SAR",
    "RIYAL": "SAR",
}


def normalize_currency(val: str) -> str:
    """Map common spreadsheet labels to ISO codes (USD, PKR, INR, ...)."""
    raw = (val or "").strip()
    if not raw:
        return "USD"
    upper = raw.upper()
    if len(upper) == 3 and upper.isalpha():
        return upper
    return _CURRENCY_ALIASES.get(upper, upper[:10])


def apply_product_mapping(rows: list[dict[str, str]], mapping: dict[str, str]) -> list[dict[str, Any]]:
    """Apply column mapping and normalize product row dicts."""
    products: list[dict[str, Any]] = []
    for row in rows:
        item: dict[str, Any] = {}
        for col, field in mapping.items():
            if field == "skip":
                continue
            val = str(row.get(col, "")).strip()
            if not val:
                continue
            if field == "price":
                parsed = _parse_price(val)
                if parsed is not None:
                    item["price"] = parsed
            elif field == "discount_price":
                parsed = _parse_price(val)
                if parsed is not None:
                    item["discount_price"] = parsed
            elif field == "is_active":
                parsed = _parse_bool(val)
                if parsed is not None:
                    item["is_active"] = parsed
            elif field == "sort_order":
                parsed = _parse_sort_order(val)
                if parsed is not None:
                    item["sort_order"] = parsed
            elif field == "name":
                item["name"] = strip_html_text(val)[:255]
            elif field == "brand":
                item["brand"] = strip_html_text(val)[:120]
            elif field == "description":
                item["description"] = strip_html_text(val)
            elif field == "currency":
                item["currency"] = normalize_currency(val)
            elif field == "category":
                item["category"] = strip_html_text(val)[:100]
            elif field == "image_url":
                if _looks_like_url(val):
                    item["image_url"] = val
            elif field == "store_url":
                if _looks_like_url(val):
                    item["store_url"] = val
            elif field == "store_product_id":
                item["store_product_id"] = strip_html_text(val)[:64]
            elif field == "color":
                item["color"] = strip_html_text(val)[:100]
            elif field == "color_hex":
                item["color_hex"] = normalize_color_hex(val)
            elif field == "size":
                item["size"] = strip_html_text(val)[:100]
            elif field == "cup_size":
                item["cup_size"] = strip_html_text(val)[:20]
            elif field == "meta_keywords":
                item["meta_keywords"] = normalize_meta_keywords(val)
            elif field == "audience":
                item["audience"] = normalize_audience(val)
            else:
                item[field] = val
        if item.get("name"):
            color, size, cup = fill_variants_from_title(
                item.get("name") or "",
                color=item.get("color") or "",
                size=item.get("size") or "",
                cup_size=item.get("cup_size") or "",
            )
            if color:
                item["color"] = color[:100]
            if size:
                item["size"] = size[:100]
            if cup:
                item["cup_size"] = cup[:20]
            item["audience"] = resolve_product_audience(
                item.get("audience"),
                item.get("name"),
                item.get("description"),
            )
            products.append(item)
    return products


def build_import_warnings(
    raw_rows: list[dict[str, str]],
    mapping: dict[str, str],
    products: list[dict[str, Any]],
) -> list[str]:
    """Human-readable warnings for import preview."""
    warnings: list[str] = []
    fields = set(mapping.values())
    if "name" not in fields:
        warnings.append('No "name" column mapped - import will fail.')
    if "image_url" not in fields:
        warnings.append("No image column mapped - products will have no photos.")
    if "price" not in fields:
        warnings.append("No price column mapped.")
    if "currency" not in fields:
        warnings.append(
            'No currency column mapped - all rows will import as USD. Add a "currency" column (e.g. PKR, INR, USD).'
        )
    if "store_product_id" not in fields:
        warnings.append(
            'No store_product_id (product id / SKU) column mapped - required for Live API add/update/delete '
            'and client price checks. Add a column like store_product_id or product_id to your CSV.'
        )

    missing_image = sum(1 for p in products[:100] if not p.get("image_url"))
    if products and missing_image:
        warnings.append(f"{missing_image} of first {min(len(products), 100)} rows have no image URL after mapping.")

    html_desc_cols = [
        c for c, f in mapping.items()
        if f == "description" and raw_rows and "<" in str(raw_rows[0].get(c, ""))
    ]
    if html_desc_cols:
        warnings.append("HTML detected in descriptions - will be converted to plain text on import.")

    mapped_summary = mapping_summary(mapping)
    if mapped_summary:
        warnings.append(f"Column mapping: {mapped_summary}")

    return warnings


def mapping_summary(mapping: dict[str, str]) -> str:
    return ", ".join(f'"{col}" -> {field}' for col, field in mapping.items() if field != "skip")
