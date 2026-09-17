"""Audit log for external catalog sync API pushes."""
import uuid
from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID

from app.database import Base


class CatalogSyncLog(Base):
    __tablename__ = "catalog_sync_logs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    product_project_id = Column(
        UUID(as_uuid=True),
        ForeignKey("product_projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    mode = Column(String(16), nullable=False)
    created_count = Column(Integer, default=0, nullable=False)
    updated_count = Column(Integer, default=0, nullable=False)
    deactivated_count = Column(Integer, nullable=True)
    failed_count = Column(Integer, default=0, nullable=False)
    active_products = Column(Integer, default=0, nullable=False)
    errors_json = Column(Text, nullable=True)
    client_ip = Column(String(64), nullable=True)
    user_agent = Column(String(512), nullable=True)
    ok = Column(Boolean, default=True, nullable=False)
    target_slot = Column(String(2), nullable=True)
    duration_ms = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
