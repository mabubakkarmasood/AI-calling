"""Per-message orchestrator routing decision log."""
import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, Float, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID

from app.database import Base


class ConversationRoutingLog(Base):
    __tablename__ = "conversation_routing_logs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    chat_project_id = Column(
        UUID(as_uuid=True), ForeignKey("chat_projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    conversation_id = Column(
        UUID(as_uuid=True), ForeignKey("chat_conversations.id", ondelete="CASCADE"), nullable=True, index=True
    )
    customer_message_id = Column(
        UUID(as_uuid=True), ForeignKey("chat_messages.id", ondelete="SET NULL"), nullable=True
    )
    channel = Column(String(20), nullable=False, default="embed")
    message_preview = Column(Text, nullable=True)
    intent = Column(String(32), nullable=False, index=True)
    agent_preset_id = Column(String(50), nullable=False, index=True)
    agent_profile_id = Column(UUID(as_uuid=True), ForeignKey("agent_profiles.id", ondelete="SET NULL"), nullable=True)
    confidence = Column(Float, nullable=True)
    reason = Column(String(120), nullable=True)
    routing_payload = Column(JSONB, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
