"""Tenant-level chat token pool (addon balance + unallocated credits)."""
import uuid
from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.database import Base


class TenantChatTokenPool(Base):
    __tablename__ = "tenant_chat_token_pools"
    __table_args__ = (UniqueConstraint("tenant_id", name="uq_tenant_chat_token_pool"),)

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    addon_balance = Column(Integer, default=0, nullable=False)
    setup_tokens_consumed = Column(Integer, default=0, nullable=False)
    subscription_tokens_used = Column(Integer, default=0, nullable=False)
    addon_pool_locked = Column(Boolean, default=False, nullable=False)
    last_subscription_expiry_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    tenant = relationship("Tenant", foreign_keys=[tenant_id])
