"""Many-to-many: a lead can belong to multiple campaigns; each campaign keeps its own job state."""
import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.database import Base


class CampaignLead(Base):
    __tablename__ = "campaign_leads"
    __table_args__ = (
        UniqueConstraint("campaign_id", "lead_id", name="uq_campaign_leads_campaign_lead"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    campaign_id = Column(UUID(as_uuid=True), ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False, index=True)
    lead_id = Column(UUID(as_uuid=True), ForeignKey("leads.id", ondelete="CASCADE"), nullable=False, index=True)
    assigned_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    # Job state for THIS campaign only (not the shared lead identity).
    status = Column(String(50), default="queued", nullable=False, index=True)
    notes = Column(Text, nullable=True)
    call_attempts = Column(Integer, default=0, nullable=False)
    last_called_at = Column(DateTime, nullable=True)
    skip_reason = Column(String(255), nullable=True)

    campaign = relationship("Campaign", back_populates="campaign_lead_links")
    lead = relationship("Lead", back_populates="campaign_lead_links")
