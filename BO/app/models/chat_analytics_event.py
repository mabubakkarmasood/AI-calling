"""Append-only analytics events for chat intelligence (per chat project)."""
import uuid
from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID

from app.database import Base


class ChatAnalyticsEvent(Base):
    __tablename__ = "chat_analytics_events"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    chat_project_id = Column(UUID(as_uuid=True), ForeignKey("chat_projects.id", ondelete="CASCADE"), nullable=False, index=True)
    conversation_id = Column(UUID(as_uuid=True), ForeignKey("chat_conversations.id", ondelete="CASCADE"), nullable=False, index=True)
    customer_message_id = Column(UUID(as_uuid=True), ForeignKey("chat_messages.id", ondelete="SET NULL"), nullable=True)
    ai_message_id = Column(UUID(as_uuid=True), ForeignKey("chat_messages.id", ondelete="SET NULL"), nullable=True)

    channel = Column(String(20), nullable=False, default="embed")
    customer_phone = Column(String(32), nullable=True, index=True)
    session_id = Column(String(64), nullable=True, index=True)
    country_code = Column(String(8), nullable=True)

    customer_body = Column(Text, nullable=True)
    search_intent = Column(Text, nullable=True)
    primary_keyword = Column(String(255), nullable=True, index=True)
    keywords = Column(JSONB, nullable=True)
    analysis_payload = Column(JSONB, nullable=True)

    reply_mode = Column(String(20), nullable=False, default="chat")
    conversation_type = Column(String(32), nullable=False, default="chat")
    search_catalog = Column(Boolean, nullable=False, default=False)
    search_docs = Column(Boolean, nullable=False, default=False)
    is_smalltalk = Column(Boolean, nullable=False, default=False)
    handoff_triggered = Column(Boolean, nullable=False, default=False)
    zero_result = Column(Boolean, nullable=False, default=False)

    products_shown_count = Column(Integer, nullable=False, default=0)
    product_ids = Column(JSONB, nullable=True)
    categories_shown = Column(JSONB, nullable=True)

    cache_hit = Column(Boolean, nullable=False, default=False)
    region = Column(String(64), nullable=True)
    city = Column(String(128), nullable=True)
    client_ip = Column(String(64), nullable=True)
    docs_query = Column(Text, nullable=True)
    refers_recent_product = Column(Boolean, nullable=False, default=False)
    price_min = Column(Float, nullable=True)
    price_max = Column(Float, nullable=True)
    query_style = Column(String(32), nullable=True)
    tokens_used = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)

    __table_args__ = (
        Index("ix_chat_analytics_project_created", "chat_project_id", "created_at"),
        Index("ix_chat_analytics_project_keyword", "chat_project_id", "primary_keyword"),
    )
