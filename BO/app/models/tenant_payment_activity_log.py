"""Persisted payment gateway webhooks and billing API request/response logs per tenant."""
import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID

from app.database import Base


class TenantPaymentActivityLog(Base):
    __tablename__ = "tenant_payment_activity_logs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(
        UUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # payment_gateway | payment_success | payment_declined | payment_leave | billing_api
    log_kind = Column(String(40), nullable=False, index=True)
    stripe_event_id = Column(String(255), nullable=True, index=True)
    stripe_event_type = Column(String(120), nullable=True, index=True)
    summary = Column(Text, nullable=True)
    # Stripe webhook payload (sanitized/truncated) or billing request body
    request_body = Column(JSONB, nullable=True)
    # Handler outcome or HTTP response / error payload
    response_body = Column(JSONB, nullable=True)
    http_path = Column(String(500), nullable=True)
    http_status = Column(Integer, nullable=True, index=True)
    error_message = Column(Text, nullable=True)
    # Short heading + plain-language paragraph for admin order Log/history (non-technical readers)
    audience_title = Column(String(220), nullable=True)
    audience_description = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
