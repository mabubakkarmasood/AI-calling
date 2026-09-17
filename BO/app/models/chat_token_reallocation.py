"""Log of token allocate / deallocate / reallocate actions."""
import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.database import Base


class ChatTokenReallocation(Base):
    __tablename__ = "chat_token_reallocations"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    action = Column(String(20), nullable=False)  # allocate | deallocate | reallocate
    from_project_id = Column(UUID(as_uuid=True), ForeignKey("chat_projects.id", ondelete="SET NULL"), nullable=True)
    to_project_id = Column(UUID(as_uuid=True), ForeignKey("chat_projects.id", ondelete="SET NULL"), nullable=True)
    amount = Column(Integer, nullable=False)
    note = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    tenant = relationship("Tenant", foreign_keys=[tenant_id])
