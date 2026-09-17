"""Per-entitlement usage counters (scoped to subscription purchase, not calendar month)."""
import uuid
from datetime import datetime

from sqlalchemy import Column, String, DateTime, Integer, ForeignKey, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship

from app.database import Base


class TenantEntitlementUsage(Base):
    __tablename__ = "tenant_entitlement_usage"
    __table_args__ = (
        UniqueConstraint("tenant_id", "entitlement_id", name="uq_tenant_entitlement_usage"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    entitlement_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    calls_count = Column(Integer, default=0, nullable=False)
    documents_count = Column(Integer, default=0, nullable=False)
    tokens_used = Column(Integer, default=0, nullable=False)
    feature_usage_counts = Column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )
    period_started_at = Column(DateTime, nullable=True)
    period_ends_at = Column(DateTime, nullable=True)
    monthly_bucket_state = Column(
        JSONB,
        nullable=False,
        server_default=text("'{\"current_month_index\": 0, \"history\": []}'::jsonb"),
    )
    addon_usage_counts = Column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    tenant = relationship("Tenant", foreign_keys=[tenant_id])
