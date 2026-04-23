"""Configurable subscription billing lengths (renewal terms) for packages, promos, checkout."""
import uuid
from datetime import datetime
from sqlalchemy import Column, String, DateTime, Integer, Boolean, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from app.database import Base


class BillingPeriod(Base):
    """
    Offerable renewal lengths for packages (e.g. 1, 3, 9, 12 months).
    Rows may include 1 for an explicit monthly option; multi-month terms use interval_count > 1.
    """
    __tablename__ = "billing_periods"
    __table_args__ = (UniqueConstraint("months", name="uq_billing_periods_months"),)

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    months = Column(Integer, nullable=False)
    label = Column(String(120), nullable=True)
    sort_order = Column(Integer, default=0)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
