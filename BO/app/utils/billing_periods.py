"""Configurable billing period lengths (DB) + fallbacks when the table is empty."""
from __future__ import annotations

from typing import List, Set, Tuple

from sqlalchemy.orm import Session

from app.models.billing_period import BillingPeriod

# When no rows exist (or all inactive), match legacy behaviour.
_FALLBACK_OFFERABLE_MONTHS: Tuple[int, ...] = (3, 9, 12)
_FALLBACK_SNAPSHOT_MONTHS: Tuple[int, ...] = (1, 3, 9, 12)


def get_offerable_months_list(db: Session) -> List[int]:
    """Renewal lengths from DB (may include 1 if configured); falls back to legacy 3/9/12 when empty."""
    rows = (
        db.query(BillingPeriod)
        .filter(BillingPeriod.is_active == True)  # noqa: E712
        .order_by(BillingPeriod.sort_order, BillingPeriod.months)
        .all()
    )
    if not rows:
        return list(_FALLBACK_OFFERABLE_MONTHS)
    return [int(r.months) for r in rows]


def offerable_months_set(db: Session) -> Set[int]:
    return set(get_offerable_months_list(db))


def get_snapshot_months_tuple(db: Session) -> Tuple[int, ...]:
    """Keys for period_prices / Stripe: always include 1 plus every configured renewal month."""
    offer = get_offerable_months_list(db)
    return tuple(sorted({1, *offer}))


def get_stripe_allowed_billing_months_tuple(db: Session) -> Tuple[int, ...]:
    """Valid interval_count values (1 + configured renewals)."""
    return get_snapshot_months_tuple(db)
