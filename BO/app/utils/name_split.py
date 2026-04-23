"""Split display names into first / last for admin lists (from User.full_name)."""
from typing import Optional, Tuple


def split_full_name(name: Optional[str]) -> Tuple[str, str]:
    if not name or not str(name).strip():
        return "", ""
    parts = str(name).strip().split(None, 1)
    first = parts[0]
    last = parts[1] if len(parts) > 1 else ""
    return first, last
