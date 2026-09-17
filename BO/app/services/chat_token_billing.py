"""Stripe one-time add-on checkout + crediting tenant balances."""
from __future__ import annotations

import logging
from typing import Any

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.chat_token_addon_purchase import ChatTokenAddonPurchase
from app.models.plan import Addon
from app.models.tenant import Tenant
from app.services.chat_token_service import ChatTokenService

logger = logging.getLogger(__name__)


def _pack_quantity(addon: Addon, qty: int) -> int:
    return int(addon.quantity or 0) * max(1, qty)


def _is_chat_token_pool_addon(addon: Addon) -> bool:
    unit = (addon.unit or "").lower()
    return addon.feature_key == "embed_chat_widget" or unit in ("token", "tokens")


def _credit_amount_for_addon(addon: Addon, qty: int) -> int:
    """Units credited to tenant after purchase (may differ from display for minute-metered voice)."""
    amount = _pack_quantity(addon, qty)
    unit = (addon.unit or "").lower()
    if unit in ("minute", "minutes", "min") and addon.feature_key in (
        "outbound_calling",
        "inbound_calling",
    ):
        return amount * 60
    return amount


def credit_tenant_feature_addon(db: Session, tenant: Tenant, feature_key: str, amount: int) -> None:
    if amount <= 0:
        return
    credits = dict(tenant.addon_credits) if isinstance(tenant.addon_credits, dict) else {}
    credits[feature_key] = int(credits.get(feature_key) or 0) + amount
    tenant.addon_credits = credits


def create_addon_checkout_session(
    db: Session,
    tenant: Tenant,
    addon_slug: str,
    *,
    qty: int = 1,
    user_email: str | None = None,
) -> dict[str, Any]:
    settings = get_settings()
    if not settings.STRIPE_SECRET_KEY:
        raise ValueError("Stripe not configured")

    from app.services.addon_entitlement_usage import addons_usable_for_tenant
    from app.services.feature_usage_registry import tenant_has_active_paid_plan

    if not tenant_has_active_paid_plan(tenant):
        raise ValueError("An active subscription package is required before purchasing add-ons.")
    if not addons_usable_for_tenant(db, tenant):
        raise ValueError("Add-on purchases require an active, non-cancelled subscription.")

    addon = db.query(Addon).filter(Addon.slug == addon_slug, Addon.is_active == True).first()
    if not addon:
        raise ValueError(f"Unknown addon: {addon_slug}")

    import stripe

    stripe.api_key = settings.STRIPE_SECRET_KEY

    if not tenant.stripe_customer_id:
        customer = stripe.Customer.create(
            email=user_email,
            name=tenant.name,
            metadata={"tenant_id": str(tenant.id)},
        )
        tenant.stripe_customer_id = customer.id
        db.commit()

    credit_amount = _credit_amount_for_addon(addon, qty)
    unit_price = float(addon.price or 0)
    frontend = settings.FRONTEND_URL.rstrip("/")
    unit_label = (addon.unit or "units").strip()

    md = {
        "tenant_id": str(tenant.id),
        "checkout_type": "addon",
        "addon_slug": addon.slug,
        "feature_key": addon.feature_key,
        "credit_amount": str(credit_amount),
        "token_amount": str(credit_amount),
        "qty": str(max(1, qty)),
    }

    session = stripe.checkout.Session.create(
        customer=tenant.stripe_customer_id,
        mode="payment",
        success_url=f"{frontend}/billing?addon_success=1&session_id={{CHECKOUT_SESSION_ID}}",
        cancel_url=f"{frontend}/billing?addon_cancelled=1",
        line_items=[
            {
                "price_data": {
                    "currency": "usd",
                    "unit_amount": int(round(unit_price * 100)),
                    "product_data": {
                        "name": addon.name,
                        "description": addon.description
                        or f"{_pack_quantity(addon, qty):,} {unit_label} - one-time add-on",
                    },
                },
                "quantity": max(1, qty),
            }
        ],
        metadata=md,
    )

    try:
        from app.services.payment_activity_log import record_billing_api_activity

        record_billing_api_activity(
            tenant.id,
            http_path="/billing/create-addon-checkout",
            log_kind="checkout_journey",
            request_body={
                "addon_slug": addon_slug,
                "qty": qty,
                "feature_key": addon.feature_key,
                "credit_amount": credit_amount,
            },
            response_body={"stripe_session_id": session.id, "checkout_url": session.url},
            http_status=200,
            summary=f"Addon checkout created: {addon.name}",
            audience_title="Add-on checkout started",
            audience_description=f"Customer opened Stripe to buy {addon.name}.",
        )
    except Exception:
        pass

    return {
        "checkout_url": session.url,
        "stripe_session_id": session.id,
        "token_amount": credit_amount,
        "credit_amount": credit_amount,
        "feature_key": addon.feature_key,
        "addon_slug": addon.slug,
    }


def apply_addon_checkout_session(
    db: Session,
    tenant: Tenant,
    session_data: dict[str, Any],
    metadata: dict[str, Any],
) -> dict[str, Any]:
    """Idempotent credit after paid Stripe add-on checkout."""
    session_id = str(session_data.get("id") or "").strip()
    if not session_id:
        raise ValueError("Missing session id")

    existing = (
        db.query(ChatTokenAddonPurchase)
        .filter(ChatTokenAddonPurchase.stripe_session_id == session_id)
        .first()
    )
    if existing:
        from app.models.addon_order import AddonOrder

        ao = (
            db.query(AddonOrder)
            .filter(AddonOrder.stripe_session_id == session_id)
            .first()
        )
        return {
            "already_applied": True,
            "token_amount": existing.token_amount,
            "credit_amount": existing.token_amount,
            "addon_slug": existing.addon_slug,
            "addon_order_id": str(ao.id) if ao else None,
        }

    addon_slug = str(metadata.get("addon_slug") or "unknown")
    addon = db.query(Addon).filter(Addon.slug == addon_slug).first()

    credit_amount = int(metadata.get("credit_amount") or metadata.get("token_amount") or 0)
    if credit_amount <= 0 and addon:
        qty = int(metadata.get("qty") or 1)
        credit_amount = _credit_amount_for_addon(addon, qty)

    if credit_amount <= 0:
        raise ValueError("Invalid credit amount on addon checkout")

    feature_key = str(metadata.get("feature_key") or (addon.feature_key if addon else ""))

    amount_cents = session_data.get("amount_total")
    db.add(
        ChatTokenAddonPurchase(
            tenant_id=tenant.id,
            stripe_session_id=session_id,
            addon_slug=addon_slug,
            token_amount=credit_amount,
            amount_cents=int(amount_cents) if amount_cents is not None else None,
        )
    )

    pack_qty = int(addon.quantity or 0) * max(1, int(metadata.get("qty") or 1)) if addon else credit_amount
    unit_label = (addon.unit if addon else "units") or "units"
    from app.services.addon_order_service import record_addon_order
    from app.services.addon_entitlement_usage import entitlement_context_for_tenant

    ctx = entitlement_context_for_tenant(tenant)
    addon_order = record_addon_order(
        db,
        tenant_id=tenant.id,
        stripe_session_id=session_id,
        addon=addon,
        addon_slug=addon_slug,
        credit_amount=credit_amount,
        pack_quantity=pack_qty,
        amount_cents=int(amount_cents) if amount_cents is not None else None,
        feature_key=feature_key or (addon.feature_key if addon else ""),
        unit=unit_label,
        entitlement_id=ctx.get("entitlement_id"),
        stripe_subscription_id=ctx.get("stripe_subscription_id"),
    )

    if addon and _is_chat_token_pool_addon(addon):
        ChatTokenService(db).credit_addon(tenant.id, credit_amount)
    elif feature_key:
        credit_tenant_feature_addon(db, tenant, feature_key, credit_amount)
    else:
        raise ValueError("Missing feature_key for addon checkout")

    db.commit()

    logger.info(
        "Credited add-on %s (%s units) to tenant %s (session %s)",
        addon_slug,
        credit_amount,
        tenant.id,
        session_id,
    )
    return {
        "already_applied": False,
        "token_amount": credit_amount,
        "credit_amount": credit_amount,
        "addon_slug": addon_slug,
        "feature_key": feature_key,
        "addon_order_id": str(addon_order.id),
    }
