"""Record of addon token purchases (Stripe idempotency)."""
import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.database import Base


class ChatTokenAddonPurchase(Base):
    __tablename__ = "chat_token_addon_purchases"
    __table_args__ = (UniqueConstraint("stripe_session_id", name="uq_chat_token_addon_stripe_session"),)

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    stripe_session_id = Column(String(255), nullable=False)
    addon_slug = Column(String(100), nullable=False)
    token_amount = Column(Integer, nullable=False)
    amount_cents = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    tenant = relationship("Tenant", foreign_keys=[tenant_id])
