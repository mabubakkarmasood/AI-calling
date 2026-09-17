"""Routable agent profile (platform template or tenant/project override)."""
import uuid
from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import relationship

from app.database import Base


class AgentProfile(Base):
    __tablename__ = "agent_profiles"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "chat_project_id",
            "preset_id",
            name="uq_agent_profiles_scope_preset",
        ),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=True, index=True)
    chat_project_id = Column(
        UUID(as_uuid=True), ForeignKey("chat_projects.id", ondelete="CASCADE"), nullable=True, index=True
    )
    preset_id = Column(String(50), nullable=False, index=True)
    name = Column(String(150), nullable=False)
    description = Column(Text, nullable=True)
    feature_key = Column(String(80), nullable=False, index=True)
    channels = Column(JSONB, nullable=False, server_default='["embed","whatsapp"]')
    allowed_tools = Column(
        JSONB,
        nullable=False,
        server_default='["kb_search","faq_lookup","handoff","client_config"]',
    )
    is_default = Column(Boolean, default=False, nullable=False)
    is_platform_template = Column(Boolean, default=False, nullable=False)
    system_prompt_override = Column(Text, nullable=True)
    monthly_token_budget = Column(Integer, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    tenant = relationship("Tenant", foreign_keys=[tenant_id])
    chat_project = relationship("ChatProject", foreign_keys=[chat_project_id])
