import uuid
from datetime import datetime
from sqlalchemy import Column, String, DateTime, Text, Boolean, ForeignKey, Integer, Numeric
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import relationship
from app.database import Base


class Product(Base):
    __tablename__ = "products"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    product_project_id = Column(UUID(as_uuid=True), ForeignKey("product_projects.id", ondelete="CASCADE"), nullable=True, index=True)
    name = Column(String(255), nullable=False)
    brand = Column(String(120), nullable=True, index=True)
    description = Column(Text, nullable=True)
    image_url = Column(Text, nullable=True)
    price = Column(Numeric(10, 2), nullable=True)
    discount_price = Column(Numeric(10, 2), nullable=True)
    price_synced_at = Column(DateTime, nullable=True, index=True)
    currency = Column(String(10), default="USD")
    category = Column(String(100), nullable=True)
    color = Column(String(100), nullable=True)
    color_hex = Column(String(7), nullable=True)
    size = Column(String(100), nullable=True)
    cup_size = Column(String(20), nullable=True)
    meta_keywords = Column(String(500), nullable=True)
    image_vision_metadata = Column(JSONB, nullable=True)
    audience = Column(String(20), nullable=True)
    store_url = Column(Text, nullable=True)
    store_product_id = Column(String(64), nullable=True)
    is_active = Column(Boolean, default=True)
    sort_order = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    tenant = relationship("Tenant", back_populates="products")
    product_project = relationship("ProductProject", back_populates="products")
