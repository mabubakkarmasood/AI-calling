"""Admin-configurable pricing and limits per catalog feature (property)."""
import uuid
from datetime import datetime
from sqlalchemy import Column, String, DateTime, Integer, Float, Boolean, Text
from sqlalchemy.dialects.postgresql import UUID, JSONB
from app.database import Base


class FeatureModuleProperty(Base):
    """One row per feature key from the platform catalog (Calling -> outbound_calling, etc.)."""
    __tablename__ = "feature_module_properties"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    feature_key = Column(String(100), unique=True, nullable=False, index=True)
    category = Column(String(100), nullable=False, index=True)
    label = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    # How price is charged: flat | per_call | per_minute | per_month | per_unit
    price_unit = Column(String(50), nullable=False, default="flat")
    base_price_usd = Column(Float, nullable=False, default=0)
    # Standalone / add-on price when a tenant buys this feature outside a bundle (shown in package builder)
    individual_price_usd = Column(Float, nullable=False, default=0)
    # Default allowance when included in a package (0 = unlimited / not set)
    data_limit_default = Column(Integer, nullable=True)
    data_limit_unit = Column(String(50), nullable=True)
    extra_metadata = Column(JSONB, nullable=True)
    sort_order = Column(Integer, default=0)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
