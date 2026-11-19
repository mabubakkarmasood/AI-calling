"""Chat appointment bookings (per chat project, tenant-isolated)."""
import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.database import Base


class ChatAppointment(Base):
    __tablename__ = "chat_appointments"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    chat_project_id = Column(
        UUID(as_uuid=True), ForeignKey("chat_projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    conversation_id = Column(
        UUID(as_uuid=True), ForeignKey("chat_conversations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    channel = Column(String(32), nullable=False, default="embed")

    status = Column(String(32), nullable=False, default="collecting")
    guest_name = Column(String(255), nullable=True)
    guest_company = Column(String(255), nullable=True)
    guest_phone = Column(String(64), nullable=True)
    guest_email = Column(String(255), nullable=True)
    timezone = Column(String(64), nullable=False, default="UTC")
    start_at = Column(DateTime, nullable=True)
    end_at = Column(DateTime, nullable=True)

    confirmation_token = Column(String(64), nullable=True, unique=True, index=True)
    token_expires_at = Column(DateTime, nullable=True)
    confirmed_at = Column(DateTime, nullable=True)

    external_provider = Column(String(32), nullable=True)
    external_event_id = Column(String(255), nullable=True)
    error_message = Column(Text, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    chat_project = relationship("ChatProject", back_populates="appointments")
    conversation = relationship("ChatConversation")
