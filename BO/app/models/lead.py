import uuid
from datetime import datetime
from sqlalchemy import Column, String, DateTime, ForeignKey, Text, Integer, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship
from app.database import Base


class Lead(Base):
    __tablename__ = "leads"
    __table_args__ = (UniqueConstraint("tenant_id", "phone", name="uq_leads_tenant_phone"),)

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    campaign_id = Column(UUID(as_uuid=True), ForeignKey("campaigns.id", ondelete="SET NULL"), nullable=True, index=True)
    name = Column(String(255), nullable=False)
    phone = Column(String(50), nullable=False)  # Mobile / primary contact number
    company_phone = Column(String(50), nullable=True)  # Company / office number
    email = Column(String(255), nullable=True)
    company = Column(String(255), nullable=True)
    title = Column(String(255), nullable=True)
    industry = Column(String(255), nullable=True, index=True)  # User-defined industry tag
    address = Column(Text, nullable=True)  # Full address
    integration_source = Column(String(50), nullable=True, index=True)  # Source CRM: zoho, salesforce, hubspot, brevo, apollo, google_sheets, manual
    status = Column(String(50), default="new", index=True)
    # Statuses: new, queued, calling, contacted, interested, meeting_scheduled, not_interested, no_answer, failed
    notes = Column(Text, nullable=True)
    metadata_json = Column(JSONB, nullable=True)
    google_sheet_row_id = Column(Integer, nullable=True)
    call_attempts = Column(Integer, default=0)
    last_called_at = Column(DateTime, nullable=True)
    meeting_time = Column(DateTime, nullable=True)
    timezone = Column(String(50), default="UTC")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    tenant = relationship("Tenant", back_populates="leads")
    campaign = relationship("Campaign", back_populates="leads", foreign_keys=[campaign_id])
    campaign_lead_links = relationship("CampaignLead", back_populates="lead", cascade="all, delete-orphan")
    calls = relationship("Call", back_populates="lead", cascade="all, delete-orphan")
    lists = relationship("List", secondary="lead_list_associations", back_populates="leads")
