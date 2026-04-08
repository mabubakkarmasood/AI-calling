"""
Lead List model - allows grouping leads into reusable lists for campaign assignment.
"""
import uuid
from datetime import datetime
from sqlalchemy import Column, String, DateTime, ForeignKey, Table, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from app.database import Base

# Association table for many-to-many relationship between Lists and Leads
lead_list_association = Table(
    "lead_list_associations",
    Base.metadata,
    Column("list_id", UUID(as_uuid=True), ForeignKey("lists.id", ondelete="CASCADE"), primary_key=True),
    Column("lead_id", UUID(as_uuid=True), ForeignKey("leads.id", ondelete="CASCADE"), primary_key=True),
)


class List(Base):
    __tablename__ = "lists"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    tenant = relationship("Tenant", back_populates="lists")
    leads = relationship("Lead", secondary=lead_list_association, back_populates="lists")
    campaigns = relationship("Campaign", back_populates="list")
