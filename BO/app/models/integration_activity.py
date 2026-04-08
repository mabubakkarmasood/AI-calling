"""
Tracks every integration sync event (lead pushed, call logged, contact synced, etc.)
Used for dashboard analytics: how much data flows through each integration.
"""
import uuid
from datetime import datetime
from sqlalchemy import Column, String, DateTime, Integer, ForeignKey, Text
from sqlalchemy.dialects.postgresql import UUID
from app.database import Base


class IntegrationActivity(Base):
    __tablename__ = "integration_activities"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    integration = Column(String(50), nullable=False, index=True)
    # integration values: google_sheets, google_calendar, gmail, zoho, salesforce, hubspot, brevo, apollo
    action = Column(String(100), nullable=False)
    # action values: lead_pushed, lead_synced, call_logged, meeting_created, email_sent, contact_synced, document_processed
    status = Column(String(20), default="success")  # success, failed
    record_count = Column(Integer, default=1)  # how many records in this event
    details = Column(Text, nullable=True)  # optional description / error message
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
