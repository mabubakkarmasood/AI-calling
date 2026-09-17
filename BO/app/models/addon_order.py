"""Commercial add-on purchase orders (one-time Stripe checkout, separate from subscription usage_log_orders)."""
import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.database import Base


class AddonOrder(Base):
    __tablename__ = "addon_orders"
    __table_args__ = (UniqueConstraint("stripe_session_id", name="uq_addon_orders_stripe_session"),)

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    stripe_session_id = Column(String(255), nullable=False)
    addon_slug = Column(String(100), nullable=False)
    addon_name = Column(String(200), nullable=False)
    feature_key = Column(String(80), nullable=False)
    unit = Column(String(40), nullable=False, default="units")
    pack_quantity = Column(Integer, nullable=False, default=0)
    credit_amount = Column(Integer, nullable=False, default=0)
    amount_cents = Column(Integer, nullable=True)
    currency = Column(String(8), nullable=False, default="usd")
    status = Column(String(20), nullable=False, default="paid")
    entitlement_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    stripe_subscription_id = Column(String(255), nullable=True)
    occurred_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    tenant = relationship("Tenant", foreign_keys=[tenant_id])
