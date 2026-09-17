"""Verify Stripe config and add-on checkout credit path."""
from __future__ import annotations

import sys

from app.config import get_settings
from app.database import SessionLocal
from app.models.plan import Addon
from app.models.tenant import Tenant
from app.models.tenant_chat_token_pool import TenantChatTokenPool
from app.services.chat_token_billing import apply_addon_checkout_session, create_addon_checkout_session


def _addon_balance(db, tenant_id) -> int:
    pool = db.query(TenantChatTokenPool).filter(TenantChatTokenPool.tenant_id == tenant_id).first()
    return int(pool.addon_balance or 0) if pool else 0


def main() -> int:
    settings = get_settings()
    errors: list[str] = []

    if not settings.STRIPE_SECRET_KEY:
        errors.append("STRIPE_SECRET_KEY missing")
    elif not settings.STRIPE_SECRET_KEY.startswith("sk_"):
        errors.append("STRIPE_SECRET_KEY looks invalid")

    if not settings.STRIPE_WEBHOOK_SECRET:
        errors.append("STRIPE_WEBHOOK_SECRET missing (webhook verification will fail)")

    db = SessionLocal()
    try:
        packs = (
            db.query(Addon)
            .filter(Addon.is_active == True, Addon.feature_key == "embed_chat_widget")
            .order_by(Addon.sort_order)
            .all()
        )
        if not packs:
            errors.append("No active embed_chat_widget add-on packs in DB")
        else:
            print(f"Active chat token packs: {[p.slug for p in packs]}")

        legacy = db.query(Addon).filter(Addon.slug == "calls").first()
        if legacy:
            errors.append("Legacy misconfigured add-on 'calls' still exists")

        tenant = db.query(Tenant).filter(Tenant.is_active == True).order_by(Tenant.created_at).first()
        if not tenant:
            errors.append("No active tenant for checkout test")
            print("ERRORS:", errors)
            return 1

        before = _addon_balance(db, tenant.id)

        # Dry-run Stripe checkout session creation (no payment)
        pack = packs[0]
        checkout = create_addon_checkout_session(db, tenant, pack.slug, qty=1, user_email="verify@test.local")
        if not checkout.get("checkout_url"):
            errors.append("create_addon_checkout_session did not return checkout_url")
        else:
            print(f"Stripe checkout URL created for {pack.slug}: ok")

        # Simulate paid webhook / verify path (idempotent credit)
        fake_session_id = f"cs_test_verify_{pack.slug}"
        result = apply_addon_checkout_session(
            db,
            tenant,
            {"id": fake_session_id, "amount_total": int(pack.price * 100)},
            {
                "checkout_type": "addon",
                "addon_slug": pack.slug,
                "feature_key": pack.feature_key,
                "credit_amount": str(pack.quantity),
                "token_amount": str(pack.quantity),
                "qty": "1",
            },
        )
        after = _addon_balance(db, tenant.id)
        credited = after - before
        print(f"apply_addon_checkout_session: credited={credited} addon_balance={after} already_applied={result.get('already_applied')}")

        if credited != pack.quantity and not result.get("already_applied"):
            errors.append(f"Expected credit {pack.quantity}, got {credited}")

        # Idempotency
        result2 = apply_addon_checkout_session(
            db,
            tenant,
            {"id": fake_session_id, "amount_total": int(pack.price * 100)},
            {
                "checkout_type": "addon",
                "addon_slug": pack.slug,
                "feature_key": pack.feature_key,
                "credit_amount": str(pack.quantity),
                "token_amount": str(pack.quantity),
                "qty": "1",
            },
        )
        after2 = _addon_balance(db, tenant.id)
        if not result2.get("already_applied"):
            errors.append("Second apply should be already_applied (idempotent)")
        if after2 != after:
            errors.append("Duplicate apply changed addon_balance")

    finally:
        db.close()

    if errors:
        print("FAILED:")
        for e in errors:
            print(f"  - {e}")
        return 1

    print("All add-on billing checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
