"""Billing plans - admin-managed, replaces hardcoded PLANS."""
import uuid
from datetime import datetime
from sqlalchemy import Column, String, DateTime, Integer, Float, Boolean, Index
from sqlalchemy.dialects.postgresql import UUID, JSONB
from app.database import Base


class Plan(Base):
    __tablename__ = "plans"
    __table_args__ = (Index("ix_plans_show_on_website", "show_on_website"),)

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    slug = Column(String(50), unique=True, nullable=False, index=True)
    name = Column(String(100), nullable=False)
    price_monthly = Column(Float, default=0)
    price_annually = Column(Float, nullable=True)           # legacy; prefer billing_period_months
    billing_period_months = Column(Integer, default=1)    # 1, 3, 9, or 12 - Stripe recurring interval_count
    max_calls_per_month = Column(Integer, default=0)
    max_documents = Column(Integer, default=0)
    features = Column(JSONB, default=list)                  # list of feature keys
    # Per-feature limits inside this package, e.g.:
    # {"outbound_calling": {"value": 1000, "unit": "calls"}, "whatsapp": {"value": 500, "unit": "messages"}}
    feature_limits = Column(JSONB, default=dict, nullable=True)
    # Package builder: selected feature properties with price/limit per line (used for totals)
    builder_line_items = Column(JSONB, default=list, nullable=True)
    # Per billing period (1,3,9,12): optional price/discount - see admin plan API
    billing_period_pricing = Column(JSONB, nullable=True)
    is_active = Column(Boolean, default=True)
    show_on_website = Column(Boolean, default=False, nullable=False)
    sort_order = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class Addon(Base):
    """Admin-managed add-on items users can purchase individually or as top-ups."""
    __tablename__ = "addons"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    slug = Column(String(80), unique=True, nullable=False, index=True)
    feature_key = Column(String(80), nullable=False, index=True)  # references FEATURES_CATALOG key
    name = Column(String(150), nullable=False)
    description = Column(String(500), nullable=True)
    unit = Column(String(50), nullable=False)            # calls / messages / leads / tokens / documents / emails
    quantity = Column(Integer, nullable=False, default=100)  # units per purchase
    price = Column(Float, nullable=False, default=0)     # price per purchase
    individual_price = Column(Float, nullable=True)      # standalone subscription price (if sold as a module)
    is_active = Column(Boolean, default=True)
    sort_order = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
