"""Phone number schemas."""
from pydantic import BaseModel
from typing import Optional
from uuid import UUID
from datetime import datetime


class PhoneNumberStatusResponse(BaseModel):
    """Response for tenant's phone number status."""
    phone_number: Optional[str] = None
    status: str  # pending, active, releasing, none
    region: Optional[str] = None
    provider: Optional[str] = None
    assigned_at: Optional[datetime] = None
    released_at: Optional[datetime] = None
    is_auto_provisioned: bool = False  # True if auto-provisioned, False if manual

    class Config:
        from_attributes = True


class PhoneNumberChangeRequest(BaseModel):
    """Request to change phone number."""
    region: str = "US"
    area_code: Optional[str] = None
