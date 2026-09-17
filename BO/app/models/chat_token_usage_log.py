"""Per-message chat token usage ledger."""
import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.database import Base


class ChatTokenUsageLog(Base):
    __tablename__ = "chat_token_usage_logs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    chat_project_id = Column(
        UUID(as_uuid=True), ForeignKey("chat_projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    input_tokens = Column(Integer, default=0, nullable=False)
    output_tokens = Column(Integer, default=0, nullable=False)
    cache_tokens = Column(Integer, default=0, nullable=False)
    total_tokens = Column(Integer, default=0, nullable=False)
    source = Column(String(20), default="subscription", nullable=False)  # subscription | addon
    channel = Column(String(20), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)

    tenant = relationship("Tenant", foreign_keys=[tenant_id])
    chat_project = relationship("ChatProject", foreign_keys=[chat_project_id])
