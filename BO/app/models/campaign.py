import uuid
from datetime import datetime
from sqlalchemy import Column, String, DateTime, ForeignKey, Text, Integer, Boolean
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship
from app.database import Base


class Campaign(Base):
    __tablename__ = "campaigns"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    list_id = Column(UUID(as_uuid=True), ForeignKey("lists.id", ondelete="SET NULL"), nullable=True, index=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    campaign_type = Column(String(50), default="new_leads", index=True)
    # Types: new_leads (cold calling), followup (email follow-up)
    status = Column(String(50), default="draft", index=True)
    # Statuses: draft, active, paused, completed, cancelled
    lead_filter = Column(JSONB, nullable=True)  # Filter criteria for selecting leads
    schedule_config = Column(JSONB, nullable=True)  # Time windows, days, timezone
    agent_prompt_override = Column(Text, nullable=True)  # Override default agent prompt
    agent_voice_preset = Column(String(50), nullable=True)  # cold_caller, warm_outreach, etc.
    knowledge_document_id = Column(
        UUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    product_project_id = Column(
        UUID(as_uuid=True),
        ForeignKey("product_projects.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    catalog_knowledge_document_id = Column(
        UUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    max_calls_per_day = Column(Integer, default=100)
    max_retries = Column(Integer, default=3)
    calls_per_minute = Column(Integer, default=2)
    total_leads = Column(Integer, default=0)
    completed_calls = Column(Integer, default=0)
    successful_calls = Column(Integer, default=0)
    meetings_booked = Column(Integer, default=0)
    is_active = Column(Boolean, default=False)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    tenant = relationship("Tenant", back_populates="campaigns")
    list = relationship("List", back_populates="campaigns")
    leads = relationship("Lead", back_populates="campaign", foreign_keys="Lead.campaign_id")
    campaign_lead_links = relationship(
        "CampaignLead", back_populates="campaign", cascade="all, delete-orphan"
    )
    calls = relationship("Call", back_populates="campaign", cascade="all, delete-orphan")
