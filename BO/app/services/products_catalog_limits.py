"""Product catalog plan limit helpers (inventory size, not orders)."""
from __future__ import annotations

from typing import Any, List, Optional, Tuple


def remaining_catalog_slots(current: int, limit: Optional[int]) -> Optional[int]:
    """How many more products may be added. None = unlimited."""
    if limit is None or limit <= 0:
        return None
    return max(0, int(limit) - int(current))


def cap_import_batch(
    to_create: List[dict[str, Any]],
    current: int,
    limit: Optional[int],
) -> Tuple[List[dict[str, Any]], int]:
    """Return (rows to insert, skipped_due_to_limit)."""
    remaining = remaining_catalog_slots(current, limit)
    if remaining is None:
        return to_create, 0
    if remaining <= 0:
        return [], len(to_create)
    if len(to_create) <= remaining:
        return to_create, 0
    return to_create[:remaining], len(to_create) - remaining


def catalog_limit_message(current: int, limit: Optional[int]) -> str:
    lim = limit if limit is not None else "unlimited"
    return f"Product catalog limit reached ({current}/{lim} products). Upgrade your plan to add more."
