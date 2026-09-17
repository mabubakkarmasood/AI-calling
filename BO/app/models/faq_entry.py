"""Pre-generated FAQ pairs for chat/product projects (token-saving answer cache)."""
import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID

from app.database import Base


class FaqEntry(Base):
    __tablename__ = "faq_entries"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    chat_project_id = Column(UUID(as_uuid=True), ForeignKey("chat_projects.id", ondelete="CASCADE"), nullable=True, index=True)
    product_project_id = Column(UUID(as_uuid=True), ForeignKey("product_projects.id", ondelete="CASCADE"), nullable=True, index=True)
    document_id = Column(UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=True)
    product_id = Column(UUID(as_uuid=True), ForeignKey("products.id", ondelete="CASCADE"), nullable=True)
    question = Column(Text, nullable=False)
    answer = Column(Text, nullable=False)
    question_embedding = Column(JSONB, nullable=True)
    source_type = Column(String(32), nullable=False, default="kb_document")  # kb_document | product
    created_at = Column(DateTime, default=datetime.utcnow)
