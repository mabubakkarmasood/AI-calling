import uuid
from datetime import datetime
from sqlalchemy import Column, String, DateTime, ForeignKey, Text, Integer, Float
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship
from app.database import Base


class Call(Base):
    __tablename__ = "calls"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    campaign_id = Column(UUID(as_uuid=True), ForeignKey("campaigns.id", ondelete="SET NULL"), nullable=True, index=True)
    lead_id = Column(UUID(as_uuid=True), ForeignKey("leads.id", ondelete="SET NULL"), nullable=True, index=True)
    vapi_call_id = Column(String(255), nullable=True, unique=True, index=True)
    direction = Column(String(10), default="outbound", index=True)  # "inbound" or "outbound"
    caller_number = Column(String(50), nullable=True)  # For inbound: the caller's phone number
    call_type = Column(String(50), default="cold_call", index=True)
    status = Column(String(50), default="initiated")
    # Statuses: initiated, ringing, in_progress, completed, failed, no_answer, busy, voicemail
    duration = Column(Integer, nullable=True)  # Talk time in seconds (UI / analytics)
    twilio_duration_sec = Column(Integer, nullable=True)  # Raw CallDuration from Twilio
    twilio_billable_duration_sec = Column(
        Integer, nullable=True
    )  # Per-minute package billing (min charge + 60s blocks)
    cost = Column(Float, nullable=True)  # Cost of the call
    transcript = Column(Text, nullable=True)
    summary = Column(Text, nullable=True)
    client_response = Column(Text, nullable=True)  # What the client said (key points)
    interest_level = Column(String(50), nullable=True)  # hot, warm, cold, not_interested
    meeting_time = Column(DateTime, nullable=True)
    meeting_notes = Column(Text, nullable=True)
    recording_url = Column(String(500), nullable=True)
    ai_notes = Column(JSONB, nullable=True)  # Structured AI notes from the call
    call_data = Column(JSONB, nullable=True)  # Raw call data from Vapi
    started_at = Column(DateTime, nullable=True)
    ended_at = Column(DateTime, nullable=True)
    transfer_status = Column(String(32), nullable=True)  # requested, completed, failed
    transferred_to = Column(String(50), nullable=True)
    ended_reason = Column(String(64), nullable=True)  # transferred, completed, ...
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    tenant = relationship("Tenant", back_populates="calls")
    campaign = relationship("Campaign", back_populates="calls")
    lead = relationship("Lead", back_populates="calls")
