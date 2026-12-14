from pydantic import BaseModel
from typing import Optional, Dict, Any, List
from uuid import UUID
from datetime import datetime


class LeadCreate(BaseModel):
    name: str
    phone: str
    company_phone: Optional[str] = None
    email: Optional[str] = None
    company: Optional[str] = None
    title: Optional[str] = None
    industry: Optional[str] = None
    address: Optional[str] = None
    integration_source: Optional[str] = None  # zoho, salesforce, hubspot, brevo, apollo, google_sheets, manual
    notes: Optional[str] = None
    metadata_json: Optional[Dict[str, Any]] = None
    timezone: str = "UTC"


class LeadUpdate(BaseModel):
    campaign_id: Optional[UUID] = None
    name: Optional[str] = None
    phone: Optional[str] = None
    company_phone: Optional[str] = None
    email: Optional[str] = None
    company: Optional[str] = None
    title: Optional[str] = None
    industry: Optional[str] = None
    address: Optional[str] = None
    integration_source: Optional[str] = None
    status: Optional[str] = None
    notes: Optional[str] = None
    metadata_json: Optional[Dict[str, Any]] = None
    timezone: Optional[str] = None


class LeadResponse(BaseModel):
    id: UUID
    tenant_id: UUID
    campaign_id: Optional[UUID] = None
    name: str
    phone: str
    company_phone: Optional[str] = None
    email: Optional[str] = None
    company: Optional[str] = None
    title: Optional[str] = None
    industry: Optional[str] = None
    address: Optional[str] = None
    integration_source: Optional[str] = None
    status: str
    notes: Optional[str] = None
    metadata_json: Optional[Dict[str, Any]] = None
    call_attempts: int
    last_called_at: Optional[datetime] = None
    meeting_time: Optional[datetime] = None
    timezone: str
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class LeadBulkImport(BaseModel):
    leads: List[LeadCreate]


class LeadListResponse(BaseModel):
    leads: List[LeadResponse]
    total: int
    page: int
    page_size: int
