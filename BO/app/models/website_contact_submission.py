import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, String, Text, Index

from app.database import Base
from sqlalchemy.dialects.postgresql import UUID


class WebsiteContactSubmission(Base):
    __tablename__ = "website_contact_submissions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(200), nullable=False)
    email = Column(String(320), nullable=False, index=True)
    company = Column(String(200), nullable=True)
    topic = Column(String(32), nullable=False, index=True)
    message = Column(Text, nullable=False)
    status = Column(String(20), nullable=False, default="new", index=True)
    source_path = Column(String(255), nullable=True)
    ip_address = Column(String(64), nullable=True)
    user_agent = Column(String(512), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
    read_at = Column(DateTime, nullable=True)

    __table_args__ = (Index("ix_website_contact_created_status", "created_at", "status"),)
