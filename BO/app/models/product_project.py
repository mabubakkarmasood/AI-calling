"""Product catalog project - isolated product inventory + ecommerce KB per client/store."""
import uuid
from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import relationship

from app.database import Base


class ProductProject(Base):
    __tablename__ = "product_projects"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    status = Column(String(20), nullable=False, default="active")
    ai_order_taking_enabled = Column(Boolean, default=False)
    show_store_links = Column(Boolean, default=False)
    google_sheet_orders_id = Column(String(255), nullable=True)
    google_sheet_orders_name = Column(String(255), nullable=True, default="Orders")
    store_domain = Column(String(512), nullable=True)
    checkout_base_url = Column(Text, nullable=True)
    checkout_url_pattern = Column(String(255), nullable=False, default="{base}{id}")
    buy_now_button_label = Column(String(40), nullable=False, default="Buy now")
    whatsapp_buy_now_enabled = Column(Boolean, default=False, nullable=False)
    catalog_sync_api_key = Column(String(128), nullable=True)
    catalog_last_sync_at = Column(DateTime, nullable=True)
    catalog_sync_meta = Column(Text, nullable=True)
    catalog_last_embedded_at = Column(DateTime, nullable=True)
    catalog_embedding_meta = Column(Text, nullable=True)
    catalog_sync_alert_last_at = Column(DateTime, nullable=True)
    catalog_file_url = Column(Text, nullable=True)
    catalog_file_fetch_auth = Column(Text, nullable=True)
    catalog_price_api_url = Column(Text, nullable=True)
    catalog_price_api_auth = Column(Text, nullable=True)
    # Request/response field mapping for the store's live price API.
    catalog_price_api_config = Column(JSONB, nullable=True)
    catalog_active_cache_slot = Column(String(2), nullable=False, default="c1")
    catalog_rebuild_status = Column(String(32), nullable=False, default="idle")
    catalog_cache_built_at = Column(DateTime, nullable=True)
    catalog_slot_c1_built_at = Column(DateTime, nullable=True)
    catalog_slot_c2_built_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    tenant = relationship("Tenant", back_populates="product_projects")
    products = relationship("Product", back_populates="product_project", cascade="all, delete-orphan")
    documents = relationship("Document", back_populates="product_project", cascade="all, delete-orphan")
    chat_projects = relationship("ChatProject", back_populates="linked_product_project")
