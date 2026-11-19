"""Chat project - isolated customer-support agent workspace per client/brand."""
import uuid
from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import relationship

from app.database import Base


class ChatProject(Base):
    __tablename__ = "chat_projects"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    company_name = Column(String(255), nullable=False)
    company_description = Column(Text, nullable=True)
    agent_name = Column(String(100), nullable=False, default="Support")
    status = Column(String(20), nullable=False, default="active")  # active | archived
    embed_enabled = Column(Boolean, default=True)
    embed_color = Column(String(20), nullable=True, default="#6366f1")
    embed_template = Column(String(50), nullable=True, default="template_1")
    embed_avatar = Column(String(50), nullable=True, default="robot_wave")
    agent_system_prompt = Column(Text, nullable=True)
    agent_voice_preset = Column(String(50), nullable=True, default="customer_support")
    product_project_id = Column(UUID(as_uuid=True), ForeignKey("product_projects.id", ondelete="SET NULL"), nullable=True, index=True)
    use_products_enabled = Column(Boolean, default=False)
    whatsapp_phone_number_id = Column(String(255), nullable=True)
    whatsapp_access_token_encrypted = Column(Text, nullable=True)
    whatsapp_business_account_id = Column(String(255), nullable=True)
    whatsapp_enabled = Column(Boolean, default=False)
    whatsapp_image_enabled = Column(Boolean, default=True, nullable=False)
    whatsapp_voice_in_enabled = Column(Boolean, default=True, nullable=False)
    whatsapp_welcome_template_name = Column(String(128), nullable=True)
    whatsapp_welcome_template_language = Column(String(10), nullable=True)
    company_domain = Column(String(512), nullable=True)
    tokens_allocated = Column(Integer, default=0, nullable=False)
    tokens_used = Column(Integer, default=0, nullable=False)
    tokens_from_addon = Column(Integer, default=0, nullable=False)
    analytics_hybrid_enabled = Column(Boolean, default=False, nullable=False)
    analytics_geo_enabled = Column(Boolean, default=True, nullable=False)
    analytics_external_market_enabled = Column(Boolean, default=False, nullable=False)
    analytics_retention_days = Column(Integer, default=90, nullable=False)
    analytics_force_rules_only = Column(Boolean, default=False, nullable=False)
    analytics_train_schedule = Column(String(16), nullable=False, default="daily")
    analytics_train_time = Column(String(8), nullable=False, default="02:00")
    analytics_train_timezone = Column(String(64), nullable=False, default="UTC")
    analytics_last_train_started_at = Column(DateTime, nullable=True)
    analytics_last_train_finished_at = Column(DateTime, nullable=True)
    analytics_last_train_status = Column(String(32), nullable=True)
    analytics_last_train_message = Column(Text, nullable=True)
    kb_profile_markdown = Column(Text, nullable=True)
    kb_profile_json = Column(JSONB, nullable=True)
    kb_profile_updated_at = Column(DateTime, nullable=True)
    appointment_enabled = Column(Boolean, default=False, nullable=False)
    appointment_provider = Column(String(32), nullable=True)
    appointment_timezone = Column(String(64), nullable=False, default="UTC")
    appointment_duration_minutes = Column(Integer, nullable=False, default=30)
    appointment_config_encrypted = Column(Text, nullable=True)
    live_agent_available = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    tenant = relationship("Tenant", back_populates="chat_projects")
    appointments = relationship("ChatAppointment", back_populates="chat_project", cascade="all, delete-orphan")
    documents = relationship("Document", back_populates="chat_project", cascade="all, delete-orphan")
    linked_product_project = relationship("ProductProject", back_populates="chat_projects")
