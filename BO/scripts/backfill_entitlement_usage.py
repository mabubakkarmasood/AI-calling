"""
Backfill tenant_entitlement_usage rows for tenants with a subscription snapshot.

Copies current calendar-month legacy counters into a new entitlement row when missing.
Idempotent: skips tenants that already have a row for their active entitlement_id.

Usage (from backend dir, with DB reachable):
  python scripts/backfill_entitlement_usage.py
  python scripts/backfill_entitlement_usage.py --dry-run
"""
from __future__ import annotations

import argparse
import os
import sys

_BACKEND_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _BACKEND_ROOT not in sys.path:
    sys.path.insert(0, _BACKEND_ROOT)

from app.database import SessionLocal  # noqa: E402
from app.services.feature_usage_registry import (  # noqa: E402
    backfill_entitlement_usage_for_all_tenants,
)


def main() -> None:
    parser = argparse.ArgumentParser(description="Backfill tenant_entitlement_usage from legacy month rows.")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Report how many rows would be created without committing.",
    )
    args = parser.parse_args()

    db = SessionLocal()
    try:
        if args.dry_run:
            from app.models.tenant import Tenant
            from app.models.tenant_entitlement_usage import TenantEntitlementUsage
            from uuid import UUID

            would_create = 0
            for tenant in db.query(Tenant).all():
                snap = tenant.subscription_plan_snapshot if isinstance(tenant.subscription_plan_snapshot, dict) else None
                if not snap or not snap.get("entitlement_id"):
                    continue
                try:
                    eid = UUID(str(snap["entitlement_id"]))
                except (ValueError, TypeError):
                    continue
                existing = (
                    db.query(TenantEntitlementUsage)
                    .filter(
                        TenantEntitlementUsage.tenant_id == tenant.id,
                        TenantEntitlementUsage.entitlement_id == eid,
                    )
                    .first()
                )
                if not existing:
                    would_create += 1
            print(f"Dry run: would create {would_create} entitlement usage row(s).")
            return

        created = backfill_entitlement_usage_for_all_tenants(db)
        print(f"Created {created} entitlement usage row(s).")
    except Exception as e:
        db.rollback()
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
    finally:
        db.close()


if __name__ == "__main__":
    main()
