"""API schemas for chat conversations and messages."""
from datetime import datetime
from typing import Any, List as PyList, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class ChatMessageResponse(BaseModel):
    id: UUID
    conversation_id: UUID
    sender_type: str
    body: str
    products: Optional[list[dict[str, Any]]] = None
    created_at: datetime

    class Config:
        from_attributes = True


class WhatsappBlockedNumberResponse(BaseModel):
    id: UUID
    phone_e164: str
    reason: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class WhatsappBlockCreate(BaseModel):
    phone: str = Field(..., min_length=5)
    reason: Optional[str] = None


class ChatConversationResponse(BaseModel):
    id: UUID
    chat_project_id: UUID
    channel: str
    customer_phone: Optional[str] = None
    session_id: Optional[str] = None
    customer_label: Optional[str] = None
    status: str
    staff_unread_count: int = 0
    last_message_at: Optional[datetime] = None
    last_message_preview: Optional[str] = None
    created_at: datetime
    pending_handoff: bool = False
    is_customer_blocked: bool = False

    class Config:
        from_attributes = True


class ChatConversationDetailResponse(ChatConversationResponse):
    messages: PyList[ChatMessageResponse] = []


class ChatConversationListResponse(BaseModel):
    conversations: PyList[ChatConversationResponse]
    total: int
    whatsapp_numbers_total: int = 0
    website_visitors_total: int = 0


class ChatProjectContactResponse(BaseModel):
    id: UUID
    phone_e164: str
    label: Optional[str] = None
    first_seen_at: datetime
    last_seen_at: datetime
    message_count: int = 0
    last_message_preview: Optional[str] = None

    class Config:
        from_attributes = True


class ChatProjectContactListResponse(BaseModel):
    contacts: PyList[ChatProjectContactResponse]
    total: int


class ChatWebsiteVisitorResponse(BaseModel):
    id: UUID
    session_id: Optional[str] = None
    conversation_id: UUID
    label: str
    last_seen_at: Optional[datetime] = None
    last_message_preview: Optional[str] = None


class ChatWebsiteVisitorListResponse(BaseModel):
    visitors: PyList[ChatWebsiteVisitorResponse]
    total: int


class StaffMessageCreate(BaseModel):
    body: str = Field(..., min_length=1)


class ChatProjectStatsResponse(BaseModel):
    messages_today: int = 0
    cache_hits_today: int = 0
    tokens_today: int = 0
    cache_hit_rate: float = 0.0
    total_conversations: int = 0
    pending_handoffs: int = 0
    staff_unread_total: int = 0


class ChatProjectCloneCreate(BaseModel):
    company_name: str = Field(..., min_length=1, max_length=255)
    company_domain: str = Field(..., min_length=4, max_length=512)
    agent_name: Optional[str] = None


class ProductProjectCloneCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    store_domain: str = Field(..., min_length=4, max_length=512)
