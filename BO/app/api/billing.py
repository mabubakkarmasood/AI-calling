"""
Stripe billing endpoints for SaaS subscription management.
"""
import logging
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Request, Query
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.utils.plan_limits import enrich_plan_dict
from app.utils.package_promotions import (
    load_promotions_by_plan_ids,
    promotion_to_dict,
    is_promotion_usable,
    utc_now_naive,
    compute_effective_prices,
)
from app.models.tenant import Tenant
from app.models.user import User
from app.utils.auth_utils import get_current_user
from app.utils.tenant_context import get_current_tenant_id

settings = get_settings()
logger = logging.getLogger(__name__)
router = APIRouter()


def _checkout_coupon_effective_price(db: Session, promo_code: str, list_price_monthly: float):
    """
    Admin → Promotions → Coupon codes (promo_codes table).
    Returns (effective_monthly_price, coupon_row) or (None, None) if not applicable.
    """
    from app.models.promo_code import PromoCode

    needle = (promo_code or "").strip().upper()
    if not needle:
        return None, None
    coupon = db.query(PromoCode).filter(PromoCode.code == needle).first()
    if not coupon or not coupon.is_active:
        return None, None
    now = utc_now_naive()
    if coupon.valid_from and coupon.valid_from > now:
        return None, None
    if coupon.valid_until and coupon.valid_until < now:
        return None, None
    if coupon.usage_limit is not None and (coupon.used_count or 0) >= coupon.usage_limit:
        return None, None
    base = float(list_price_monthly)
    dv = float(coupon.discount_value)
    if coupon.discount_type == "percent":
        eff = base * (1 - max(0.0, min(100.0, dv)) / 100.0)
    else:
        eff = max(0.0, base - dv)
    return float(eff), coupon


# Fallback when plans table is empty
def _fallback_plan(pm: float, docs: int, calls: int, feats: list) -> dict:
    return {
        "name": "",
        "price_monthly": pm,
        "price_annually": None,
        "regular_price_monthly": pm,
        "regular_price_annually": None,
        "max_calls_per_month": calls,
        "max_documents": docs,
        "features": feats,
        "promotions": [],
    }


PLANS_FALLBACK = {
    "free": {**_fallback_plan(0, 0, 0, ["No calls", "No documents", "Basic features"]), "name": "Free"},
    "starter": {**_fallback_plan(49, 10, 500, ["500 calls/month", "10 documents", "Google Sheets", "Email support"]), "name": "Starter"},
    "pro": {**_fallback_plan(149, 50, 2000, ["2,000 calls/month", "50 documents", "All integrations", "Priority support"]), "name": "Professional"},
    "enterprise": {**_fallback_plan(499, 500, 10000, ["10,000 calls/month", "Unlimited documents", "Custom voice", "Dedicated support", "SLA"]), "name": "Enterprise"},
}


def _get_plans_dict(db: Session):
    """Get plans from DB or fallback."""
    from app.models.plan import Plan
    from app.utils.billing_period_price import compute_period_prices_snapshot

    plans = db.query(Plan).filter(Plan.is_active == True).order_by(Plan.sort_order, Plan.price_monthly).all()
    if plans:
        by_plan = load_promotions_by_plan_ids(db, [p.id for p in plans])
        now = utc_now_naive()
        result = {}
        for p in plans:
            bpm = getattr(p, "billing_period_months", None) or 1
            if bpm not in (1, 3, 9, 12):
                bpm = 1
            bpp = getattr(p, "billing_period_pricing", None) or {}
            if not isinstance(bpp, dict):
                bpp = {}
            base = enrich_plan_dict(
                {
                    "name": p.name,
                    "price_monthly": p.price_monthly,
                    "price_annually": p.price_annually,
                    "billing_period_months": bpm,
                    "billing_period_pricing": bpp,
                    "max_calls_per_month": p.max_calls_per_month,
                    "max_documents": p.max_documents,
                    "features": p.features or [],
                    "feature_limits": p.feature_limits or {},
                    "builder_line_items": p.builder_line_items or [],
                }
            )
            prs = by_plan.get(str(p.id), [])
            regular_m = float(p.price_monthly)
            regular_a = float(p.price_annually) if p.price_annually is not None else None
            promo_dicts = []
            for x in prs:
                if not is_promotion_usable(x, now):
                    continue
                d = promotion_to_dict(x, now)
                eff_m, eff_a = compute_effective_prices(x, regular_m, regular_a)
                d["regular_price_monthly"] = regular_m
                d["regular_price_annually"] = regular_a
                d["list_price_monthly"] = regular_m
                d["list_price_annually"] = regular_a
                d["promo_price_monthly"] = eff_m
                d["promo_price_annually"] = eff_a
                promo_dicts.append(d)
            base["promotions"] = promo_dicts

            eff_m = regular_m
            eff_a = regular_a
            for d in promo_dicts:
                if d.get("promo_price_monthly") is not None:
                    eff_m = float(d["promo_price_monthly"])
                    break
            for d in promo_dicts:
                if d.get("promo_price_annually") is not None:
                    eff_a = float(d["promo_price_annually"])
                    break
            base["regular_price_monthly"] = regular_m
            base["regular_price_annually"] = regular_a
            base["price_monthly"] = eff_m
            base["price_annually"] = eff_a
            # Per-period monthly prices (after promo on list price; bpp applied to eff_m)
            base["period_prices"] = compute_period_prices_snapshot(eff_m, bpp)
            result[p.slug] = base
        return result
    return PLANS_FALLBACK


@router.get("/plans")
def get_plans(db: Session = Depends(get_db)):
    """Get available subscription plans."""
    return {"plans": _get_plans_dict(db)}


@router.get("/addons")
def get_addons(db: Session = Depends(get_db)):
    """Get purchasable add-on items."""
    from app.models.plan import Addon
    addons = db.query(Addon).filter(Addon.is_active == True).order_by(Addon.sort_order, Addon.feature_key).all()
    return [
        {
            "id": str(a.id),
            "slug": a.slug,
            "feature_key": a.feature_key,
            "name": a.name,
            "description": a.description,
            "unit": a.unit,
            "quantity": a.quantity,
            "price": a.price,
            "individual_price": a.individual_price,
        }
        for a in addons
    ]


@router.post("/create-checkout")
async def create_checkout_session(
    plan: str,
    billing_period_months: int | None = Query(None, description="1, 3, 9, or 12 — selects per-period monthly price when set"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Create a Stripe Checkout session for subscription."""
    plans = _get_plans_dict(db)
    if plan not in plans:
        raise HTTPException(status_code=400, detail=f"Invalid plan: {plan}")

    if not settings.STRIPE_SECRET_KEY:
        raise HTTPException(status_code=500, detail="Stripe not configured")

    import stripe
    stripe.api_key = settings.STRIPE_SECRET_KEY

    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    # Create or retrieve Stripe customer
    if not tenant.stripe_customer_id:
        customer = stripe.Customer.create(
            email=current_user.email,
            name=tenant.name,
            metadata={"tenant_id": str(tenant.id)},
        )
        tenant.stripe_customer_id = customer.id
        db.commit()

    plan_data = plans[plan]
    from app.models.plan import Plan as PlanModel

    plan_row = db.query(PlanModel).filter(PlanModel.slug == plan).first()
    interval_count = 1
    if billing_period_months and billing_period_months in (1, 3, 9, 12):
        interval_count = billing_period_months
    elif plan_row and getattr(plan_row, "billing_period_months", None):
        ic = int(plan_row.billing_period_months)
        if ic in (1, 3, 9, 12):
            interval_count = ic
    pp = plan_data.get("period_prices") or {}
    checkout_monthly = float(pp.get(str(interval_count), plan_data["price_monthly"]))

    promo_id = ""
    for pr in plan_data.get("promotions") or []:
        if pr.get("promo_price_monthly") is not None:
            promo_id = str(pr.get("id", ""))
            break
    md = {"tenant_id": str(tenant.id), "plan": plan}
    if promo_id:
        md["promotion_id"] = promo_id

    session = stripe.checkout.Session.create(
        customer=tenant.stripe_customer_id,
        mode="subscription",
        line_items=[{
            "price_data": {
                "currency": "usd",
                "product_data": {
                    "name": f"AI Caller - {plan_data['name']}",
                    "description": ", ".join(str(x) for x in (plan_data.get("features") or [])[:8]),
                },
                "unit_amount": int(round(checkout_monthly * 100)),
                "recurring": {"interval": "month", "interval_count": interval_count},
            },
            "quantity": 1,
        }],
        success_url=f"{settings.FRONTEND_URL}/billing?success=1",
        cancel_url=f"{settings.FRONTEND_URL}/billing?cancelled=1",
        metadata=md,
    )

    return {"checkout_url": session.url}


@router.get("/stripe-key")
def get_stripe_publishable_key():
    """Return the publishable key for Stripe Elements on the frontend. Empty if not configured (checkout uses no-Stripe UI)."""
    pk = (settings.STRIPE_PUBLISHABLE_KEY or "").strip()
    return {"publishable_key": pk, "configured": bool(pk)}


@router.post("/setup-intent")
async def create_setup_intent(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Create a Stripe SetupIntent so the frontend can collect card details via Elements."""
    if not settings.STRIPE_SECRET_KEY:
        raise HTTPException(status_code=500, detail="Stripe not configured")

    import stripe
    stripe.api_key = settings.STRIPE_SECRET_KEY

    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    if not tenant.stripe_customer_id:
        customer = stripe.Customer.create(
            email=current_user.email,
            name=tenant.name,
            metadata={"tenant_id": str(tenant.id)},
        )
        tenant.stripe_customer_id = customer.id
        db.commit()

    intent = stripe.SetupIntent.create(
        customer=tenant.stripe_customer_id,
        payment_method_types=["card"],
        metadata={"tenant_id": str(tenant.id)},
    )

    return {"client_secret": intent.client_secret}


@router.post("/subscribe")
async def create_subscription(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Create a Stripe Subscription using a PaymentMethod collected via Elements.
    Body: { plan, billing_period_months, payment_method_id, promo_code? }
    """
    if not settings.STRIPE_SECRET_KEY:
        raise HTTPException(status_code=500, detail="Stripe not configured")

    body = await request.json()
    plan_slug = body.get("plan")
    billing_period = int(body.get("billing_period_months", 0)) or None
    payment_method_id = body.get("payment_method_id")
    promo_code = (body.get("promo_code") or "").strip()

    if not plan_slug or not payment_method_id:
        raise HTTPException(status_code=400, detail="plan and payment_method_id are required")

    plans = _get_plans_dict(db)
    if plan_slug not in plans:
        raise HTTPException(status_code=400, detail=f"Invalid plan: {plan_slug}")

    import stripe
    stripe.api_key = settings.STRIPE_SECRET_KEY

    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    if not tenant.stripe_customer_id:
        customer = stripe.Customer.create(
            email=current_user.email,
            name=tenant.name,
            metadata={"tenant_id": str(tenant.id)},
        )
        tenant.stripe_customer_id = customer.id
        db.commit()

    # Attach payment method to customer
    stripe.PaymentMethod.attach(payment_method_id, customer=tenant.stripe_customer_id)
    stripe.Customer.modify(
        tenant.stripe_customer_id,
        invoice_settings={"default_payment_method": payment_method_id},
    )

    plan_data = plans[plan_slug]

    from app.models.plan import Plan as PlanModel
    plan_row = db.query(PlanModel).filter(PlanModel.slug == plan_slug).first()

    # Determine billing interval
    if billing_period and billing_period in (1, 3, 9, 12):
        interval_count = billing_period
    elif plan_row and getattr(plan_row, "billing_period_months", None):
        ic = int(plan_row.billing_period_months)
        interval_count = ic if ic in (1, 3, 9, 12) else 1
    else:
        interval_count = 1

    pp = plan_data.get("period_prices") or {}
    list_m = float(pp.get(str(interval_count), plan_data["price_monthly"]))
    price_monthly = list_m

    # Resolve promo code → active PackagePromotion
    promo_id = ""
    applied_promo = None
    if promo_code and plan_row:
        from app.models.package_promotion import PackagePromotion
        from app.utils.package_promotions import is_promotion_usable, compute_effective_prices, utc_now_naive
        now = utc_now_naive()
        promos = (
            db.query(PackagePromotion)
            .filter(PackagePromotion.plan_id == plan_row.id, PackagePromotion.is_active == True)
            .all()
        )
        for pr in promos:
            if not is_promotion_usable(pr, now):
                continue
            if pr.name.lower().replace(" ", "") == promo_code.lower().replace(" ", ""):
                eff_m, _ = compute_effective_prices(pr, price_monthly, None)
                price_monthly = float(eff_m)
                promo_id = str(pr.id)
                applied_promo = pr
                break

    applied_coupon = None
    if not applied_promo and promo_code:
        eff_m, c = _checkout_coupon_effective_price(db, promo_code, list_m)
        if c is not None:
            price_monthly = float(eff_m)
            applied_coupon = c

    md = {"tenant_id": str(tenant.id), "plan": plan_slug}
    if promo_id:
        md["promotion_id"] = promo_id

    # Cancel existing subscription if upgrading
    if tenant.stripe_subscription_id:
        try:
            stripe.Subscription.cancel(tenant.stripe_subscription_id, prorate=True)
        except Exception as ex:
            logger.warning("Could not cancel old subscription: %s", ex)

    subscription = stripe.Subscription.create(
        customer=tenant.stripe_customer_id,
        items=[{
            "price_data": {
                "currency": "usd",
                "product_data": {
                    "name": f"AI Caller - {plan_data['name']}",
                    "description": ", ".join(str(x) for x in (plan_data.get("features") or [])[:8]),
                },
                "unit_amount": int(round(price_monthly * 100)),
                "recurring": {"interval": "month", "interval_count": interval_count},
            },
        }],
        default_payment_method=payment_method_id,
        metadata=md,
        expand=["latest_invoice.payment_intent"],
    )

    latest_invoice = subscription.get("latest_invoice", {})
    payment_intent = latest_invoice.get("payment_intent", {}) if isinstance(latest_invoice, dict) else {}

    pi_status = payment_intent.get("status") if isinstance(payment_intent, dict) else None
    client_secret = payment_intent.get("client_secret") if isinstance(payment_intent, dict) else None

    if pi_status == "succeeded" or subscription.get("status") == "active":
        # Activate immediately
        from app.services.plan_snapshot import apply_subscription_snapshot
        apply_subscription_snapshot(db, tenant, plan_slug)
        tenant.stripe_subscription_id = subscription["id"]
        if applied_promo:
            applied_promo.redemptions_used = (applied_promo.redemptions_used or 0) + 1
        if applied_coupon:
            applied_coupon.used_count = (applied_coupon.used_count or 0) + 1
        db.commit()
        logger.info(f"Tenant {tenant.id} subscribed to {plan_slug} via in-app checkout")

        if plan_slug != "free":
            try:
                from app.services.phone_number_inventory import PhoneNumberInventoryService
                inventory = PhoneNumberInventoryService(db)
                inventory.assign_to_tenant(tenant.id)
            except Exception as e:
                logger.error(f"Failed to auto-provision phone for {tenant.id}: {e}")

        return {"status": "active", "subscription_id": subscription["id"]}

    elif pi_status == "requires_action":
        return {
            "status": "requires_action",
            "client_secret": client_secret,
            "subscription_id": subscription["id"],
        }
    else:
        return {
            "status": pi_status or subscription.get("status", "incomplete"),
            "subscription_id": subscription["id"],
        }


@router.post("/validate-promo")
async def validate_promo_code(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Validate checkout discount: package promotion name match, or Admin coupon code (promo_codes).
    Body: { plan, promo_code }
    Returns the discounted price if valid.
    """
    body = await request.json()
    plan_slug = body.get("plan", "").strip()
    promo_code = body.get("promo_code", "").strip()

    if not plan_slug or not promo_code:
        raise HTTPException(status_code=400, detail="plan and coupon code are required")

    from app.models.plan import Plan as PlanModel
    from app.models.package_promotion import PackagePromotion
    from app.utils.package_promotions import is_promotion_usable, compute_effective_prices, utc_now_naive

    plan_row = db.query(PlanModel).filter(PlanModel.slug == plan_slug).first()
    if not plan_row:
        raise HTTPException(status_code=404, detail="Plan not found")

    now = utc_now_naive()
    promos = (
        db.query(PackagePromotion)
        .filter(PackagePromotion.plan_id == plan_row.id, PackagePromotion.is_active == True)
        .all()
    )

    for pr in promos:
        if not is_promotion_usable(pr, now):
            continue
        if pr.name.lower().replace(" ", "") == promo_code.lower().replace(" ", ""):
            eff_m, _ = compute_effective_prices(pr, float(plan_row.price_monthly), None)
            discount_amount = float(plan_row.price_monthly) - float(eff_m)
            return {
                "valid": True,
                "promo_name": pr.name,
                "discount_amount": round(discount_amount, 2),
                "effective_price": round(float(eff_m), 2),
                "original_price": float(plan_row.price_monthly),
            }

    eff_m, coupon = _checkout_coupon_effective_price(db, promo_code, float(plan_row.price_monthly))
    if coupon is not None:
        base = float(plan_row.price_monthly)
        discount_amount = base - float(eff_m)
        return {
            "valid": True,
            "promo_name": coupon.code,
            "discount_amount": round(discount_amount, 2),
            "effective_price": round(float(eff_m), 2),
            "original_price": base,
        }

    return {"valid": False, "message": "Invalid or expired coupon code"}


@router.post("/auto-renewal")
async def set_auto_renewal(
    enabled: bool = Query(..., description="True to turn on, False to turn off"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Turn auto-renewal on (enabled=True) or off (enabled=False). Off = cancel at period end."""
    if not settings.STRIPE_SECRET_KEY:
        raise HTTPException(status_code=500, detail="Stripe not configured")

    import stripe
    stripe.api_key = settings.STRIPE_SECRET_KEY

    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    if not tenant or not tenant.stripe_subscription_id:
        raise HTTPException(status_code=400, detail="No active subscription")

    stripe.Subscription.modify(
        tenant.stripe_subscription_id,
        cancel_at_period_end=not enabled,
    )
    return {"auto_renewal": enabled}


@router.post("/portal")
async def create_billing_portal(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Create a Stripe billing portal session."""
    if not settings.STRIPE_SECRET_KEY:
        raise HTTPException(status_code=500, detail="Stripe not configured")

    import stripe
    stripe.api_key = settings.STRIPE_SECRET_KEY

    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    if not tenant or not tenant.stripe_customer_id:
        raise HTTPException(status_code=400, detail="No billing account found")

    session = stripe.billing_portal.Session.create(
        customer=tenant.stripe_customer_id,
        return_url=f"{settings.FRONTEND_URL}/billing",
    )

    return {"portal_url": session.url}


@router.post("/webhook")
async def stripe_webhook(request: Request, db: Session = Depends(get_db)):
    """Handle Stripe webhook events."""
    if not settings.STRIPE_SECRET_KEY or not settings.STRIPE_WEBHOOK_SECRET:
        raise HTTPException(status_code=500, detail="Stripe not configured")

    import stripe
    stripe.api_key = settings.STRIPE_SECRET_KEY

    payload = await request.body()
    sig_header = request.headers.get("stripe-signature", "")

    try:
        event = stripe.Webhook.construct_event(
            payload, sig_header, settings.STRIPE_WEBHOOK_SECRET
        )
    except (ValueError, stripe.error.SignatureVerificationError):
        raise HTTPException(status_code=400, detail="Invalid webhook")

    if event["type"] == "checkout.session.completed":
        session = event["data"]["object"]
        tenant_id = session.get("metadata", {}).get("tenant_id")
        plan = session.get("metadata", {}).get("plan")

        if tenant_id and plan:
            tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
            if tenant:
                from app.services.plan_snapshot import apply_subscription_snapshot
                from app.models.package_promotion import PackagePromotion

                apply_subscription_snapshot(db, tenant, plan)
                tenant.stripe_subscription_id = session.get("subscription")
                promo_id_str = session.get("metadata", {}).get("promotion_id") or ""
                if promo_id_str:
                    try:
                        from uuid import UUID

                        pr = (
                            db.query(PackagePromotion)
                            .filter(PackagePromotion.id == UUID(promo_id_str))
                            .first()
                        )
                        if pr:
                            pr.redemptions_used = (pr.redemptions_used or 0) + 1
                    except Exception as ex:
                        logger.warning("Could not increment promotion redemption: %s", ex)
                db.commit()
                logger.info(f"Tenant {tenant_id} upgraded to {plan} (snapshot frozen)")

                # Auto-provision phone number for paid plans
                if plan != "free":
                    try:
                        from app.services.phone_number_inventory import PhoneNumberInventoryService
                        inventory = PhoneNumberInventoryService(db)
                        phone_number = inventory.assign_to_tenant(tenant.id)
                        logger.info(
                            f"Auto-provisioned phone number {phone_number.phone_number} "
                            f"for tenant {tenant_id} on {plan} subscription"
                        )
                    except Exception as e:
                        logger.error(f"Failed to auto-provision phone number for tenant {tenant_id}: {e}")
                        # Don't fail the webhook - mark as pending
                        tenant.phone_number_status = "pending"
                        db.commit()

    elif event["type"] == "customer.subscription.deleted":
        subscription = event["data"]["object"]
        tenant = db.query(Tenant).filter(
            Tenant.stripe_subscription_id == subscription["id"]
        ).first()
        if tenant:
            tenant.subscription_plan = "free"
            tenant.stripe_subscription_id = None
            tenant.subscription_plan_snapshot = None
            tenant.subscription_entitlement_id = None

            # Release phone number with grace period (30 days)
            try:
                from app.services.phone_number_inventory import PhoneNumberInventoryService
                inventory = PhoneNumberInventoryService(db)
                inventory.release_from_tenant(tenant.id, grace_period_days=30)
                logger.info(f"Tenant {tenant.id} subscription cancelled, phone number scheduled for release")
            except Exception as e:
                logger.error(f"Failed to release phone number for tenant {tenant.id}: {e}")
            
            db.commit()
            logger.info(f"Tenant {tenant.id} subscription cancelled")
    
    elif event["type"] == "customer.subscription.updated":
        # Handle plan upgrades/downgrades
        subscription = event["data"]["object"]
        tenant = db.query(Tenant).filter(
            Tenant.stripe_subscription_id == subscription["id"]
        ).first()
        if tenant:
            # Subscription status changed (e.g., active, past_due, canceled)
            status = subscription.get("status")
            plan = subscription.get("metadata", {}).get("plan") or tenant.subscription_plan
            
            if status == "active":
                # Ensure phone number is assigned for paid plans
                if plan != "free" and not tenant.auto_provisioned_phone_number_id:
                    try:
                        from app.services.phone_number_inventory import PhoneNumberInventoryService
                        inventory = PhoneNumberInventoryService(db)
                        phone_number = inventory.assign_to_tenant(tenant.id)
                        logger.info(f"Assigned phone number to tenant {tenant.id} on subscription update")
                    except Exception as e:
                        logger.error(f"Failed to assign phone number on subscription update: {e}")
                # Update plan if changed (freeze new snapshot for upgrades/downgrades)
                if plan != tenant.subscription_plan:
                    from app.services.plan_snapshot import apply_subscription_snapshot
                    apply_subscription_snapshot(db, tenant, plan)
                    logger.info(f"Tenant {tenant.id} plan updated to {plan} (snapshot refreshed)")
            elif status in ["past_due", "unpaid", "canceled"]:
                # Don't release number immediately - let grace period handle it
                # But mark subscription as inactive
                if status == "canceled":
                    tenant.subscription_plan = "free"
                    tenant.subscription_plan_snapshot = None
                    tenant.subscription_entitlement_id = None
                    logger.info(f"Tenant {tenant.id} subscription canceled, phone number will be released after grace period")
            
            db.commit()
    
    elif event["type"] == "invoice.payment_succeeded":
        # Monthly subscription payment succeeded - reset usage if needed
        subscription = event["data"]["object"].get("subscription")
        if subscription:
            tenant = db.query(Tenant).filter(
                Tenant.stripe_subscription_id == subscription
            ).first()
            if tenant:
                # Usage resets automatically via month_year tracking, but log renewal
                logger.info(f"Tenant {tenant.id} subscription renewed successfully")
    
    elif event["type"] == "customer.subscription.payment_failed":
        # Payment failed - mark as past_due, allow grace period
        subscription = event["data"]["object"]
        tenant = db.query(Tenant).filter(
            Tenant.stripe_subscription_id == subscription["id"]
        ).first()
        if tenant:
            # Don't downgrade immediately - Stripe will retry
            # After 3 failed attempts, Stripe sends subscription.deleted
            logger.warning(f"Payment failed for tenant {tenant.id}, subscription {subscription['id']}")
            # Optionally: Send email notification (use Stripe's built-in emails)

    return {"status": "ok"}


@router.get("/summary")
def get_billing_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get billing summary: spending, balance, auto-renewal from Stripe."""
    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    if not tenant:
        return {"spending": 0, "current_balance": 0, "auto_renewal": False, "next_billing_date": None}

    result = {
        "spending": 0,
        "current_balance": 0,
        "auto_renewal": False,
        "next_billing_date": None,
    }

    if not settings.STRIPE_SECRET_KEY or not tenant.stripe_customer_id:
        return result

    import stripe
    stripe.api_key = settings.STRIPE_SECRET_KEY

    try:
        # Get subscription info
        if tenant.stripe_subscription_id:
            sub = stripe.Subscription.retrieve(tenant.stripe_subscription_id)
            result["auto_renewal"] = sub.get("cancel_at_period_end") is False
            if sub.get("current_period_end"):
                from datetime import datetime
                result["next_billing_date"] = datetime.fromtimestamp(sub["current_period_end"]).strftime("%Y-%m-%d")

        # Upcoming invoice (next charge amount)
        try:
            upcoming = stripe.Invoice.upcoming(customer=tenant.stripe_customer_id)
            result["spending"] = (upcoming.get("amount_due", 0) or 0) / 100
        except stripe.error.InvoiceError:
            pass

        # Customer balance (credits)
        customer = stripe.Customer.retrieve(tenant.stripe_customer_id)
        result["current_balance"] = -(customer.get("balance", 0) or 0) / 100  # Stripe balance is negative for credit
    except Exception as e:
        logger.warning(f"Failed to fetch Stripe billing summary: {e}")

    return result


@router.get("/usage")
def get_usage(
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Get current month usage summary for the tenant."""
    from app.services.usage_service import UsageService
    usage_service = UsageService(db)
    return usage_service.get_usage_summary(tenant_id)
