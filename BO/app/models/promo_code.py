"""Promo codes for discounts."""
import uuid
from datetime import datetime
from sqlalchemy import Column, String, DateTime, Integer, Float, Boolean, ForeignKey
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship
from app.database import Base


class PromoCode(Base):
    __tablename__ = "promo_codes"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # Human-readable label in admin (e.g. "Spring launch"); customers still enter `code` at checkout.
    name = Column(String(200), nullable=True)
    code = Column(String(50), unique=True, nullable=False, index=True)
    discount_type = Column(String(20), nullable=False)  # percent, fixed
    discount_value = Column(Float, nullable=False)  # 10 for 10%, or 25 for $25
    usage_limit = Column(Integer, nullable=True)  # null = unlimited
    used_count = Column(Integer, default=0)
    valid_from = Column(DateTime, nullable=True)
    valid_until = Column(DateTime, nullable=True)
    is_active = Column(Boolean, default=True)
    # Checkout scope: default unrestricted (all packages, all billing lengths).
    apply_all_packages = Column(Boolean, default=True, nullable=False)
    plan_id = Column(UUID(as_uuid=True), ForeignKey("plans.id", ondelete="SET NULL"), nullable=True, index=True)
    apply_all_billing_periods = Column(Boolean, default=True, nullable=False)
    allowed_billing_period_months = Column(JSONB, nullable=True)  # e.g. [1, 3, 12]
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    restricted_plan = relationship("Plan", foreign_keys=[plan_id], viewonly=True)
