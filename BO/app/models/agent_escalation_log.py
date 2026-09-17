"""Cross-agent escalation audit log (Phase 4)."""
import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID

from app.database import Base


class AgentEscalationLog(Base):
    __tablename__ = "agent_escalation_logs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    chat_project_id = Column(
        UUID(as_uuid=True), ForeignKey("chat_projects.id", ondelete="CASCADE"), nullable=True
    )
    conversation_id = Column(
        UUID(as_uuid=True), ForeignKey("chat_conversations.id", ondelete="CASCADE"), nullable=True, index=True
    )
    channel = Column(String(32), nullable=False, default="embed")
    from_agent_preset_id = Column(String(50), nullable=False)
    to_agent_preset_id = Column(String(50), nullable=False)
    trigger_message = Column(Text, nullable=True)
    reason = Column(String(120), nullable=True)
    metadata_json = Column(JSONB, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
