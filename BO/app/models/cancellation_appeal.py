"""Tenant-initiated subscription cancellation appeals (admin review + chat)."""
import uuid
from datetime import datetime

from sqlalchemy import Column, String, DateTime, Text, Boolean, ForeignKey, Integer
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship

from app.database import Base


class CancellationAppeal(Base):
    __tablename__ = "cancellation_appeals"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reason = Column(Text, nullable=False)
    # pending | settlement | accepted | rejected
    status = Column(String(20), nullable=False, default="pending", index=True)
    admin_id = Column(UUID(as_uuid=True), ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True)
    admin_note = Column(Text, nullable=True)
    decided_at = Column(DateTime, nullable=True)
    stripe_refund_id = Column(String(255), nullable=True)
    stripe_charge_id = Column(String(255), nullable=True)
    refund_amount_cents = Column(Integer, nullable=True)
    settlement_accepted_at = Column(DateTime, nullable=True)
    settlement_remaining_snapshot = Column(JSONB, nullable=True)
    funds_released_at = Column(DateTime, nullable=True)
    access_revoked_at = Column(DateTime, nullable=True)
    # Frozen at appeal time — cancellations list must not show live tenant plan after revoke (free).
    cancelled_subscription_plan = Column(String(80), nullable=True)
    cancelled_plan_name = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)

    messages = relationship(
        "CancellationAppealMessage",
        back_populates="appeal",
        cascade="all, delete-orphan",
        order_by="CancellationAppealMessage.created_at",
    )


class CancellationAppealMessage(Base):
    __tablename__ = "cancellation_appeal_messages"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    appeal_id = Column(
        UUID(as_uuid=True),
        ForeignKey("cancellation_appeals.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    from_admin = Column(Boolean, nullable=False, default=False)
    admin_user_id = Column(UUID(as_uuid=True), ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True)
    tenant_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    body = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    appeal = relationship("CancellationAppeal", back_populates="messages")
