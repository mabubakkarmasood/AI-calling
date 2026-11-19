from pydantic import BaseModel
from typing import Optional, Dict, Any, List
from uuid import UUID
from datetime import datetime


class CampaignCreate(BaseModel):
    name: str
    description: Optional[str] = None
    campaign_type: str = "new_leads"
    lead_filter: Optional[Dict[str, Any]] = None
    schedule_config: Optional[Dict[str, Any]] = None
    agent_prompt_override: Optional[str] = None
    agent_voice_preset: Optional[str] = None
    knowledge_document_id: Optional[UUID] = None
    product_project_id: Optional[UUID] = None
    catalog_knowledge_document_id: Optional[UUID] = None
    max_calls_per_day: int = 100
    max_retries: int = 3
    calls_per_minute: int = 2


class CampaignUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    campaign_type: Optional[str] = None
    status: Optional[str] = None
    lead_filter: Optional[Dict[str, Any]] = None
    schedule_config: Optional[Dict[str, Any]] = None
    agent_prompt_override: Optional[str] = None
    agent_voice_preset: Optional[str] = None
    knowledge_document_id: Optional[UUID] = None
    product_project_id: Optional[UUID] = None
    catalog_knowledge_document_id: Optional[UUID] = None
    max_calls_per_day: Optional[int] = None
    max_retries: Optional[int] = None
    calls_per_minute: Optional[int] = None


class CampaignResponse(BaseModel):
    id: UUID
    tenant_id: UUID
    list_id: Optional[UUID] = None
    name: str
    description: Optional[str] = None
    campaign_type: str = "new_leads"
    status: str
    lead_filter: Optional[Dict[str, Any]] = None
    schedule_config: Optional[Dict[str, Any]] = None
    agent_prompt_override: Optional[str] = None
    agent_voice_preset: Optional[str] = None
    knowledge_document_id: Optional[UUID] = None
    product_project_id: Optional[UUID] = None
    catalog_knowledge_document_id: Optional[UUID] = None
    max_calls_per_day: int
    max_retries: int
    calls_per_minute: int
    total_leads: int
    completed_calls: int
    successful_calls: int
    meetings_booked: int
    is_active: bool
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    created_at: datetime

    class Config:
        from_attributes = True


class CampaignListResponse(BaseModel):
    campaigns: List[CampaignResponse]
    total: int
