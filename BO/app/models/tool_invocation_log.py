"""Audit log for MCP / orchestrator tool invocations."""
import uuid
from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID

from app.database import Base


class ToolInvocationLog(Base):
    __tablename__ = "tool_invocation_logs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    chat_project_id = Column(
        UUID(as_uuid=True), ForeignKey("chat_projects.id", ondelete="CASCADE"), nullable=True, index=True
    )
    conversation_id = Column(
        UUID(as_uuid=True), ForeignKey("chat_conversations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    agent_preset_id = Column(String(50), nullable=True, index=True)
    tool_name = Column(String(80), nullable=False, index=True)
    source = Column(String(32), nullable=False, default="internal")  # internal | mcp_api | mcp_sse
    success = Column(Boolean, nullable=False, default=True)
    latency_ms = Column(Integer, nullable=True)
    error_message = Column(Text, nullable=True)
    request_summary = Column(Text, nullable=True)
    response_summary = Column(Text, nullable=True)
    metadata_json = Column(JSONB, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
