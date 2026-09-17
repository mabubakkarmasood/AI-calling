"""Per-agent monthly token usage rollup (Phase 4)."""
import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID

from app.database import Base


class AgentUsageLog(Base):
    __tablename__ = "agent_usage_logs"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "agent_preset_id",
            "channel",
            "period_month",
            name="uq_agent_usage_monthly",
        ),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    agent_profile_id = Column(
        UUID(as_uuid=True), ForeignKey("agent_profiles.id", ondelete="SET NULL"), nullable=True
    )
    agent_preset_id = Column(String(50), nullable=False)
    channel = Column(String(32), nullable=False, default="embed")
    period_month = Column(String(7), nullable=False, index=True)
    tokens_used = Column(Integer, nullable=False, default=0)
    message_count = Column(Integer, nullable=False, default=0)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
