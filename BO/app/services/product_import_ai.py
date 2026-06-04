"""AI-powered column mapping for product CSV/XLSX imports."""
from __future__ import annotations

import json
import logging
import re

from openai import OpenAI

from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

PRODUCT_FIELDS = {
    "name": "Product name or title (required)",
    "description": "Product description (may contain HTML — will be stripped)",
    "price": "Sale price or unit price (numeric)",
    "currency": "Currency code e.g. USD, PKR, AED",
    "category": "Product category or type",
    "image_url": "Primary product image URL — prefer full/large image columns over thumbnails",
    "is_active": "Active/visible flag (true/false, 1/0, yes/no)",
    "sort_order": "Display sort order (integer)",
}


async def ai_map_product_columns(headers: list[str], sample_rows: list[dict]) -> dict[str, str]:
    """Map spreadsheet columns to product fields using OpenAI."""
    if not settings.OPENAI_API_KEY:
        return {}

    sample_text = ""
    for i, row in enumerate(sample_rows[:5]):
        sample_text += f"Row {i + 1}: {json.dumps(row, default=str)[:2000]}\n"

    field_desc = "\n".join(f'  - "{k}": {v}' for k, v in PRODUCT_FIELDS.items())
    prompt = f"""You are a data mapping assistant for e-commerce product catalogs.

TARGET FIELDS:
{field_desc}

SPREADSHEET COLUMNS: {json.dumps(headers)}

SAMPLE DATA:
{sample_text}

RULES:
- Map each column to ONE target field or "skip".
- SKIP: internal IDs, SKUs-only columns, slugs, catalog URLs, video URLs, timestamps, stock counts unless clearly price.
- name: product title columns (Product Name, Title, etc.)
- description: long text / HTML description columns
- price: numeric price — NOT product ID or barcode
- image_url: columns with http image URLs; prefer columns named like "image full", "full image", "Image URL" over "small" or "thumbnail"
- If multiple image columns exist, map ONLY the best one (full > medium > small) to image_url; skip the rest.
- currency: explicit currency code column if present

Return ONLY valid JSON: {{"Column Name": "field_name"}} or "skip".
JSON:"""

    raw = ""
    try:
        client = OpenAI(api_key=settings.OPENAI_API_KEY)
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            temperature=0,
            max_tokens=2500,
        )
        raw = (response.choices[0].message.content or "").strip()
        if "```" in raw:
            for part in raw.split("```"):
                if "{" in part:
                    raw = part.replace("json", "", 1).strip()
                    break
        start = raw.find("{")
        end = raw.rfind("}")
        if start >= 0 and end > start:
            raw = raw[start : end + 1]
        try:
            mapping = json.loads(raw)
        except json.JSONDecodeError:
            pattern = r'"([^"]+)":\s*"([^"]+)"'
            mapping = {k: v for k, v in re.findall(pattern, raw)}
        logger.info("AI product column mapping: %s", mapping)
        return mapping
    except Exception as e:
        logger.warning("AI product column mapping failed: %s", e)
        return {}
