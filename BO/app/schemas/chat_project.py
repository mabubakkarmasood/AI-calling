from datetime import datetime
from typing import List as PyList, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class ChatProjectCreate(BaseModel):
    company_name: str = Field(..., min_length=1, max_length=255)
    company_description: Optional[str] = None
    agent_name: str = Field(default="Support", min_length=1, max_length=100)
    company_domain: str = Field(..., min_length=4, max_length=512)
    agent_system_prompt: str = Field(..., min_length=10)


class ChatProjectUpdate(BaseModel):
    company_name: Optional[str] = Field(None, min_length=1, max_length=255)
    company_description: Optional[str] = None
    agent_name: Optional[str] = Field(None, min_length=1, max_length=100)
    status: Optional[str] = None
    embed_enabled: Optional[bool] = None
    embed_color: Optional[str] = None
    embed_template: Optional[str] = None
    embed_avatar: Optional[str] = None
    agent_system_prompt: Optional[str] = None
    agent_voice_preset: Optional[str] = None
    product_project_id: Optional[UUID] = None
    use_products_enabled: Optional[bool] = None
    whatsapp_phone_number_id: Optional[str] = None
    whatsapp_access_token: Optional[str] = None
    whatsapp_business_account_id: Optional[str] = None
    whatsapp_enabled: Optional[bool] = None
    whatsapp_image_enabled: Optional[bool] = None
    whatsapp_voice_in_enabled: Optional[bool] = None
    company_domain: Optional[str] = Field(None, min_length=4, max_length=512)
    live_agent_available: Optional[bool] = None


class ChatProjectResponse(BaseModel):
    id: UUID
    tenant_id: UUID
    company_name: str
    company_description: Optional[str] = None
    agent_name: str
    company_domain: Optional[str] = None
    status: str
    embed_enabled: bool
    embed_color: Optional[str] = None
    embed_template: Optional[str] = None
    embed_avatar: Optional[str] = None
    agent_system_prompt: Optional[str] = None
    agent_voice_preset: Optional[str] = None
    product_project_id: Optional[UUID] = None
    use_products_enabled: bool = False
    linked_catalog_name: Optional[str] = None
    whatsapp_enabled: bool = False
    whatsapp_configured: bool = False
    whatsapp_image_enabled: bool = True
    whatsapp_voice_in_enabled: bool = True
    live_agent_available: bool = True
    document_count: int = 0
    staff_unread_count: int = 0
    pending_handoffs: int = 0
    tokens_allocated: int = 0
    tokens_used: int = 0
    tokens_remaining: int = 0
    is_token_stopped: bool = False
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ChatProjectListResponse(BaseModel):
    projects: PyList[ChatProjectResponse]
    total: int
    page: int
    page_size: int
