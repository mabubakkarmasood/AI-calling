"""Chat conversation, message, and handoff models."""
import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import relationship

from app.database import Base


class ChatConversation(Base):
    __tablename__ = "chat_conversations"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    chat_project_id = Column(UUID(as_uuid=True), ForeignKey("chat_projects.id", ondelete="CASCADE"), nullable=False, index=True)
    channel = Column(String(20), nullable=False, default="embed")  # embed | whatsapp
    customer_phone = Column(String(32), nullable=True, index=True)
    session_id = Column(String(64), nullable=True, index=True)
    customer_label = Column(String(255), nullable=True)
    status = Column(String(32), nullable=False, default="active")  # active | handoff_pending | human_active | closed
    handoff_requested_at = Column(DateTime, nullable=True)
    assigned_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    staff_unread_count = Column(Integer, nullable=False, default=0)
    last_message_at = Column(DateTime, nullable=True)
    last_message_preview = Column(Text, nullable=True)
    shopping_context = Column(JSONB, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    messages = relationship("ChatMessage", back_populates="conversation", cascade="all, delete-orphan")
    handoff_requests = relationship("ChatHandoffRequest", back_populates="conversation", cascade="all, delete-orphan")
    chat_project = relationship("ChatProject", backref="conversations")


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    conversation_id = Column(UUID(as_uuid=True), ForeignKey("chat_conversations.id", ondelete="CASCADE"), nullable=False, index=True)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    chat_project_id = Column(UUID(as_uuid=True), ForeignKey("chat_projects.id", ondelete="CASCADE"), nullable=False)
    sender_type = Column(String(20), nullable=False)  # customer | ai | human
    sender_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    body = Column(Text, nullable=False)
    products = Column(JSONB, nullable=True)
    media_metadata = Column(JSONB, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    conversation = relationship("ChatConversation", back_populates="messages")


class ChatHandoffRequest(Base):
    __tablename__ = "chat_handoff_requests"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    conversation_id = Column(UUID(as_uuid=True), ForeignKey("chat_conversations.id", ondelete="CASCADE"), nullable=False)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    chat_project_id = Column(UUID(as_uuid=True), ForeignKey("chat_projects.id", ondelete="CASCADE"), nullable=False, index=True)
    status = Column(String(20), nullable=False, default="pending")  # pending | assigned | resolved
    trigger_message = Column(Text, nullable=True)
    assigned_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    resolved_at = Column(DateTime, nullable=True)

    conversation = relationship("ChatConversation", back_populates="handoff_requests")
