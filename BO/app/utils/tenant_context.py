"""
Tenant context middleware and dependency injection.
Ensures every DB query is scoped to the current tenant.
"""
from uuid import UUID
from fastapi import Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.database import get_db
from app.utils.auth_utils import get_current_user
from app.models.user import User


def get_current_tenant_id(current_user: User = Depends(get_current_user)) -> UUID:
    """Extract tenant_id from the authenticated user."""
    return current_user.tenant_id


class TenantQuery:
    """
    Helper class to scope queries to the current tenant.
    Usage:
        leads = db.query(Lead).filter(Lead.tenant_id == tenant_id).all()
    """

    @staticmethod
    def filter_by_tenant(query, model, tenant_id: UUID):
        return query.filter(model.tenant_id == tenant_id)
