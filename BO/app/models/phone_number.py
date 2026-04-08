"""Phone number inventory model for auto-provisioning."""
import uuid
from datetime import datetime
from sqlalchemy import Column, String, DateTime, ForeignKey, Enum, Float
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from app.database import Base
import enum


class PhoneNumberStatus(str, enum.Enum):
    """Phone number status."""
    AVAILABLE = "available"
    ASSIGNED = "assigned"
    RELEASED = "released"
    PENDING = "pending"  # Being provisioned


class PhoneNumberProvider(str, enum.Enum):
    """Telephony provider."""
    TWILIO = "twilio"
    VONAGE = "vonage"
    PLIVO = "plivo"
    BANDWIDTH = "bandwidth"


class PhoneNumber(Base):
    __tablename__ = "phone_numbers"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    phone_number = Column(String(50), nullable=False, unique=True, index=True)
    provider = Column(Enum(PhoneNumberProvider), nullable=False, default=PhoneNumberProvider.TWILIO)
    provider_sid = Column(String(255), nullable=True, index=True)  # Twilio SID, Vonage ID, etc.
    region = Column(String(10), nullable=False, default="US", index=True)  # US, CA, GB, etc.
    status = Column(Enum(PhoneNumberStatus), nullable=False, default=PhoneNumberStatus.AVAILABLE, index=True)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="SET NULL"), nullable=True, index=True)
    assigned_at = Column(DateTime, nullable=True)
    released_at = Column(DateTime, nullable=True)
    cost_per_month = Column(Float, nullable=False, default=1.0)  # Cost in USD
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    tenant = relationship("Tenant", foreign_keys=[tenant_id])  # No back_populates - Tenant uses auto_provisioned_phone_number_id FK
