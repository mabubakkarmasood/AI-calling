"""Saved WhatsApp numbers per chat project."""
import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.database import Base


class ChatProjectContact(Base):
    __tablename__ = "chat_project_contacts"
    __table_args__ = (
        UniqueConstraint("chat_project_id", "phone_e164", name="uq_chat_project_contacts_phone"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    chat_project_id = Column(
        UUID(as_uuid=True), ForeignKey("chat_projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    phone_e164 = Column(String(32), nullable=False)
    label = Column(String(255), nullable=True)
    first_seen_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    last_seen_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    message_count = Column(Integer, nullable=False, default=0)
    last_message_preview = Column(Text, nullable=True)

    chat_project = relationship("ChatProject", backref="whatsapp_contacts")
