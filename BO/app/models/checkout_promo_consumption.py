"""Records which Stripe Checkout sessions already consumed promo/coupon redemptions."""
from datetime import datetime

from sqlalchemy import Column, DateTime, String

from app.database import Base


class CheckoutPromoConsumption(Base):
    """
    One row per paid checkout session that counted against coupon / package promotion limits.

    Used so `verify-checkout-session` and `checkout.session.completed` can both run without
    double-counting, while still incrementing counters when verify applies the tenant before
    the webhook arrives.
    """

    __tablename__ = "checkout_promo_consumption"

    checkout_session_id = Column(String(255), primary_key=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
