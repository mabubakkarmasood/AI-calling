"""Voice call routing decision log (Phase 3)."""
import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID

from app.database import Base


class VoiceRoutingLog(Base):
    __tablename__ = "voice_routing_logs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    call_id = Column(UUID(as_uuid=True), ForeignKey("calls.id", ondelete="CASCADE"), nullable=True, index=True)
    campaign_id = Column(UUID(as_uuid=True), ForeignKey("campaigns.id", ondelete="SET NULL"), nullable=True, index=True)
    lead_id = Column(UUID(as_uuid=True), ForeignKey("leads.id", ondelete="SET NULL"), nullable=True)
    channel = Column(String(32), nullable=False, default="outbound_voice")
    call_type = Column(String(50), nullable=True)
    agent_preset_id = Column(String(50), nullable=False, index=True)
    agent_profile_id = Column(UUID(as_uuid=True), ForeignKey("agent_profiles.id", ondelete="SET NULL"), nullable=True)
    reason = Column(String(120), nullable=True)
    routing_payload = Column(JSONB, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
