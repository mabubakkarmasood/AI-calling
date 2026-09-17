"""Append-only commercial row for admin Usage log (frozen economics per Stripe invoice or checkout)."""
import uuid
from datetime import datetime

from sqlalchemy import Column, String, DateTime, Integer, ForeignKey
from sqlalchemy.dialects.postgresql import UUID, JSONB

from app.database import Base


class UsageLogOrder(Base):
    """
    One row per paid (or recorded) commercial event - keyed by Stripe invoice when present.
    Frozen JSON copies support refund policy without re-reading live catalog.
    """

    __tablename__ = "usage_log_orders"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    source = Column(String(40), nullable=False, default="stripe")  # stripe_checkout | stripe_invoice | verify_checkout
    stripe_invoice_id = Column(String(255), nullable=True, unique=True, index=True)
    stripe_subscription_id = Column(String(255), nullable=True, index=True)
    order_label = Column(String(120), nullable=True)
    occurred_at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)
    amount_cents = Column(Integer, nullable=True)
    currency = Column(String(8), nullable=False, default="usd")
    frozen_plan_snapshot = Column(JSONB, nullable=False)
    feature_rates_snapshot = Column(JSONB, nullable=False)
    # Additive: full FeatureModuleProperty row per feature at purchase (see usage_log_order_service).
    feature_module_catalog_snapshot = Column(JSONB, nullable=True)
    entitlement_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    status = Column(String(20), nullable=False, default="active")  # active | suspended
    ended_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
