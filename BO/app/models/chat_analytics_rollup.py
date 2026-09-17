"""Pre-aggregated read models for chat analysis dashboards."""
import uuid
from datetime import datetime, date

from sqlalchemy import Column, Date, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID

from app.database import Base


class AnalyticsDailyRollup(Base):
    __tablename__ = "analytics_daily_rollups"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    chat_project_id = Column(UUID(as_uuid=True), ForeignKey("chat_projects.id", ondelete="CASCADE"), nullable=False, index=True)
    day = Column(Date, nullable=False, index=True)
    channel = Column(String(20), nullable=False, default="all")
    event_count = Column(Integer, nullable=False, default=0)
    shop_count = Column(Integer, nullable=False, default=0)
    faq_count = Column(Integer, nullable=False, default=0)
    chat_count = Column(Integer, nullable=False, default=0)
    handoff_count = Column(Integer, nullable=False, default=0)
    zero_result_count = Column(Integer, nullable=False, default=0)
    unique_phones = Column(Integer, nullable=False, default=0)
    unique_sessions = Column(Integer, nullable=False, default=0)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        UniqueConstraint("chat_project_id", "day", "channel", name="uq_analytics_daily_project_day_channel"),
    )


class AnalyticsKeywordRollup(Base):
    __tablename__ = "analytics_keyword_rollups"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    chat_project_id = Column(UUID(as_uuid=True), ForeignKey("chat_projects.id", ondelete="CASCADE"), nullable=False, index=True)
    day = Column(Date, nullable=False, index=True)
    keyword = Column(String(255), nullable=False)
    channel = Column(String(20), nullable=False, default="all")
    count = Column(Integer, nullable=False, default=0)
    zero_results = Column(Integer, nullable=False, default=0)
    shop_count = Column(Integer, nullable=False, default=0)
    handoff_count = Column(Integer, nullable=False, default=0)
    score = Column(Float, nullable=True)
    top_product_ids = Column(JSONB, nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        UniqueConstraint("chat_project_id", "day", "keyword", "channel", name="uq_analytics_kw_project_day"),
    )


class AnalyticsNumberRollup(Base):
    __tablename__ = "analytics_number_rollups"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    chat_project_id = Column(UUID(as_uuid=True), ForeignKey("chat_projects.id", ondelete="CASCADE"), nullable=False, index=True)
    phone_e164 = Column(String(32), nullable=False, index=True)
    message_count = Column(Integer, nullable=False, default=0)
    shop_count = Column(Integer, nullable=False, default=0)
    faq_count = Column(Integer, nullable=False, default=0)
    handoff_count = Column(Integer, nullable=False, default=0)
    zero_result_count = Column(Integer, nullable=False, default=0)
    top_keywords = Column(JSONB, nullable=True)
    intent_score_rule = Column(Float, nullable=True)
    intent_score_ml = Column(Float, nullable=True)
    confidence = Column(String(16), nullable=True)
    country_code = Column(String(8), nullable=True)
    first_seen_at = Column(DateTime, nullable=True)
    last_seen_at = Column(DateTime, nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        UniqueConstraint("chat_project_id", "phone_e164", name="uq_analytics_number_project_phone"),
    )


class AnalyticsSessionRollup(Base):
    __tablename__ = "analytics_session_rollups"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    chat_project_id = Column(UUID(as_uuid=True), ForeignKey("chat_projects.id", ondelete="CASCADE"), nullable=False, index=True)
    session_id = Column(String(64), nullable=False, index=True)
    message_count = Column(Integer, nullable=False, default=0)
    shop_count = Column(Integer, nullable=False, default=0)
    faq_count = Column(Integer, nullable=False, default=0)
    handoff_count = Column(Integer, nullable=False, default=0)
    top_keywords = Column(JSONB, nullable=True)
    intent_score_rule = Column(Float, nullable=True)
    country_code = Column(String(8), nullable=True)
    region = Column(String(64), nullable=True)
    first_seen_at = Column(DateTime, nullable=True)
    last_seen_at = Column(DateTime, nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        UniqueConstraint("chat_project_id", "session_id", name="uq_analytics_session_project"),
    )


class AnalyticsGeoRollup(Base):
    __tablename__ = "analytics_geo_rollups"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    chat_project_id = Column(UUID(as_uuid=True), ForeignKey("chat_projects.id", ondelete="CASCADE"), nullable=False, index=True)
    country_code = Column(String(8), nullable=False, default="")
    region = Column(String(64), nullable=False, default="")
    keyword = Column(String(255), nullable=True)
    event_count = Column(Integer, nullable=False, default=0)
    unique_phones = Column(Integer, nullable=False, default=0)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        UniqueConstraint(
            "chat_project_id", "country_code", "region", "keyword",
            name="uq_analytics_geo_project_region_kw",
        ),
    )
