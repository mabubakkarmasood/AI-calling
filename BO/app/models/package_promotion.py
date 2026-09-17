"""Time-bound marketing promotions attached to a subscription package (plan)."""
import uuid
from datetime import datetime
from sqlalchemy import Column, String, DateTime, Boolean, ForeignKey, Text, Float, Integer
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship, backref
from app.database import Base


class PackagePromotion(Base):
    __tablename__ = "package_promotions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(150), nullable=False)
    description = Column(Text, nullable=True)
    plan_id = Column(UUID(as_uuid=True), ForeignKey("plans.id", ondelete="CASCADE"), nullable=False, index=True)
    starts_at = Column(DateTime(timezone=False), nullable=False)
    ends_at = Column(DateTime(timezone=False), nullable=False)
    is_active = Column(Boolean, default=True)
    # discount_mode: "percent" | "amount" - amount = fixed $ off list price for that period.
    discount_mode = Column(String(20), nullable=True)
    discount_amount_monthly = Column(Float, nullable=True)
    discount_amount_annually = Column(Float, nullable=True)
    # Optional % off the plan's list price (0-100). Used when discount_mode is percent or null+legacy.
    discount_percent_monthly = Column(Float, nullable=True)
    discount_percent_annually = Column(Float, nullable=True)
    # Legacy: fixed sale prices during promo (used when discount percents are null).
    promo_price_monthly = Column(Float, nullable=True)
    promo_price_annually = Column(Float, nullable=True)
    # How many subscriptions may use this promo (null = unlimited).
    max_redemptions = Column(Integer, nullable=True)
    redemptions_used = Column(Integer, nullable=False, default=0)
    # Per-period rules: keys "1","3","9","12" -> {"mode":"percent"|"amount","value":number}. Null = use legacy flat discount_*.
    period_discounts = Column(JSONB, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # passive_deletes: DB FK is ON DELETE CASCADE - do not emit UPDATE plan_id=NULL when Plan is deleted
    plan = relationship(
        "Plan",
        backref=backref("package_promotions", passive_deletes=True),
        passive_deletes=True,
    )
