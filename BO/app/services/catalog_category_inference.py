"""Infer product categories for catalogs whose source data has none.

Many stores export product feeds with no usable category column, which leaves
`Product.category` NULL for the whole catalog. That silently disables category
search tiers, makes the analyze prompt category-blind, and leaves the bot unable
to tell a customer what the store actually sells. This module derives a category
set from the catalog's own product names and writes it back.
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.product import Product
from app.utils.openai_client import openai_client

logger = logging.getLogger(__name__)

MODEL = "gpt-4o-mini"
MAX_CATEGORIES = 18
SAMPLE_FOR_PROPOSAL = 250
ASSIGN_BATCH_SIZE = 60
OTHER_CATEGORY = "Other"


def _clean_name(name: str | None) -> str:
    return re.sub(r"\s+", " ", (name or "").strip())


def _spread_sample(values: list[str], limit: int) -> list[str]:
    """Even sample across the list so we see the whole catalog, not just page 1."""
    if len(values) <= limit:
        return list(values)
    step = len(values) / float(limit)
    return [values[int(i * step)] for i in range(limit)]


def _extract_json(raw: str, opener: str, closer: str) -> Any:
    text = (raw or "").strip()
    if "```" in text:
        for part in text.split("```"):
            if opener in part:
                text = part.replace("json", "", 1).strip()
                break
    start = text.find(opener)
    end = text.rfind(closer)
    if start < 0 or end <= start:
        return None
    try:
        return json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return None


def propose_category_set(
    names: list[str],
    *,
    existing: list[str] | None = None,
    max_categories: int = MAX_CATEGORIES,
) -> list[str]:
    """Ask once for a category set that fits this catalog's actual products."""
    sample = _spread_sample([n for n in names if n], SAMPLE_FOR_PROPOSAL)
    if not sample:
        return []

    keep = [c for c in (existing or []) if c]
    keep_line = (
        f"\nReuse these existing categories where they fit: {json.dumps(keep[:max_categories])}"
        if keep
        else ""
    )
    prompt = f"""You are organising an online store's product catalog.

Below is a sample of product names from ONE store. Propose the set of categories
this store should use.

RULES:
- Between 4 and {max_categories} categories. Fewer is better than more.
- Use the words a shopper would use, not marketing names. "Lipstick", "Shampoo",
  "Wristwatches", "Power Tools", "Running Shoes".
- Categories must describe what the product IS, never the brand, size or colour.
- Cover the whole sample. Every product below must fit one category.
- Title Case, singular or plural as natural, no numbering.{keep_line}

PRODUCT NAMES:
{chr(10).join('- ' + n for n in sample)}

Return ONLY a JSON array of category names.
JSON:"""

    try:
        client = openai_client(timeout=60.0)
        response = client.chat.completions.create(
            model=MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0,
            max_tokens=600,
        )
        parsed = _extract_json(response.choices[0].message.content or "", "[", "]")
    except Exception as e:
        logger.warning("Category proposal failed: %s", e)
        return []

    if not isinstance(parsed, list):
        return []
    out: list[str] = []
    for value in parsed:
        label = _clean_name(str(value))
        if label and label.lower() not in {c.lower() for c in out}:
            out.append(label)
    return out[:max_categories]


def assign_categories(names: list[str], categories: list[str]) -> dict[str, str]:
    """Map each distinct product name to one of the given categories."""
    if not names or not categories:
        return {}

    allowed = {c.lower(): c for c in categories}
    allowed[OTHER_CATEGORY.lower()] = OTHER_CATEGORY
    assigned: dict[str, str] = {}
    client = openai_client(timeout=60.0)

    for start in range(0, len(names), ASSIGN_BATCH_SIZE):
        batch = names[start : start + ASSIGN_BATCH_SIZE]
        numbered = "\n".join(f"{i}. {n}" for i, n in enumerate(batch))
        prompt = f"""Assign each product to exactly one category.

CATEGORIES: {json.dumps(list(categories) + [OTHER_CATEGORY])}

PRODUCTS:
{numbered}

Use "{OTHER_CATEGORY}" only when nothing else fits.
Return ONLY a JSON object mapping the product number to a category name,
e.g. {{"0": "Lipstick", "1": "Shampoo"}}.
JSON:"""
        try:
            response = client.chat.completions.create(
                model=MODEL,
                messages=[{"role": "user", "content": prompt}],
                temperature=0,
                max_tokens=2000,
            )
            parsed = _extract_json(response.choices[0].message.content or "", "{", "}")
        except Exception as e:
            logger.warning("Category assignment batch failed at %s: %s", start, e)
            continue

        if not isinstance(parsed, dict):
            continue
        for key, value in parsed.items():
            try:
                idx = int(str(key).strip())
            except ValueError:
                continue
            if not 0 <= idx < len(batch):
                continue
            label = allowed.get(_clean_name(str(value)).lower())
            if label:
                assigned[batch[idx]] = label

    return assigned


def backfill_catalog_categories(
    db: Session,
    catalog_id: UUID,
    *,
    overwrite: bool = False,
) -> dict[str, Any]:
    """Fill in missing product categories for one catalog. Idempotent."""
    if not get_settings().OPENAI_API_KEY:
        return {"status": "skipped", "reason": "no_openai_key", "updated": 0}

    rows = (
        db.query(Product.id, Product.name, Product.category)
        .filter(Product.product_project_id == catalog_id, Product.is_active.is_(True))
        .all()
    )
    if not rows:
        return {"status": "empty", "updated": 0}

    existing = sorted({
        _clean_name(cat) for _pid, _name, cat in rows if _clean_name(cat)
    })
    targets = [
        (pid, _clean_name(name))
        for pid, name, cat in rows
        if _clean_name(name) and (overwrite or not _clean_name(cat))
    ]
    if not targets:
        return {"status": "already_categorized", "updated": 0, "categories": existing}

    # Colour/size variants repeat the same title, so classify each title once.
    distinct_names = sorted({name for _pid, name in targets})
    categories = propose_category_set(distinct_names, existing=existing)
    if not categories:
        return {"status": "error", "reason": "no_categories_proposed", "updated": 0}

    logger.info(
        "Category backfill for %s: %d products, %d distinct names, %d categories",
        catalog_id,
        len(targets),
        len(distinct_names),
        len(categories),
    )
    name_to_category = assign_categories(distinct_names, categories)
    if not name_to_category:
        return {"status": "error", "reason": "no_assignments", "updated": 0}

    updated = 0
    for pid, name in targets:
        label = name_to_category.get(name)
        if not label:
            continue
        db.query(Product).filter(Product.id == pid).update({"category": label})
        updated += 1
        if updated % 500 == 0:
            db.commit()
    db.commit()

    used = sorted({c for c in name_to_category.values()})
    logger.info("Category backfill for %s updated %d products", catalog_id, updated)
    return {
        "status": "ok",
        "updated": updated,
        "skipped": len(targets) - updated,
        "distinct_names": len(distinct_names),
        "categories": used,
    }
