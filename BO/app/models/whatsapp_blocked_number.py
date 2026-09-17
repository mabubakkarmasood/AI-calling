"""Blocked WhatsApp customer numbers per chat project."""
import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.database import Base


class WhatsappBlockedNumber(Base):
    __tablename__ = "whatsapp_blocked_numbers"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "chat_project_id",
            "phone_e164",
            name="uq_whatsapp_blocked_project_phone",
        ),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    chat_project_id = Column(
        UUID(as_uuid=True), ForeignKey("chat_projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    phone_e164 = Column(String(32), nullable=False, index=True)
    blocked_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reason = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    tenant = relationship("Tenant", foreign_keys=[tenant_id])
    chat_project = relationship("ChatProject", foreign_keys=[chat_project_id])
    blocked_by_user = relationship("User", foreign_keys=[blocked_by])
