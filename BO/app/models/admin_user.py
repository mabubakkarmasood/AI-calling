"""Platform admin users - not tied to tenants."""
import uuid
from datetime import datetime
from sqlalchemy import Column, String, DateTime, Boolean
from sqlalchemy.dialects.postgresql import UUID, JSONB
from app.database import Base


class AdminUser(Base):
    __tablename__ = "admin_users"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    full_name = Column(String(255), nullable=False)
    # super_admin has all permissions; others have subset
    role = Column(String(50), default="admin")  # super_admin, billing_admin, users_admin, etc.
    # JSON array: ["billing", "users", "plans", "promos"] - super_admin ignores this
    permissions = Column(JSONB, default=list)  # e.g. ["billing", "users"]
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
