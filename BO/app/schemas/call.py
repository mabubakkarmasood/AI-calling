from pydantic import BaseModel, model_validator
from typing import Optional, Dict, Any, List
from uuid import UUID
from datetime import datetime


class CallResponse(BaseModel):
    id: UUID
    tenant_id: UUID
    campaign_id: Optional[UUID] = None
    lead_id: Optional[UUID] = None
    vapi_call_id: Optional[str] = None
    direction: str = "outbound"
    caller_number: Optional[str] = None
    call_type: str = "cold_call"
    status: str
    duration: Optional[int] = None
    cost: Optional[float] = None
    transcript: Optional[str] = None
    summary: Optional[str] = None
    client_response: Optional[str] = None
    interest_level: Optional[str] = None
    meeting_time: Optional[datetime] = None
    meeting_notes: Optional[str] = None
    recording_url: Optional[str] = None
    ai_notes: Optional[Dict[str, Any]] = None
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None
    transfer_status: Optional[str] = None
    transferred_to: Optional[str] = None
    ended_reason: Optional[str] = None
    created_at: datetime

    @model_validator(mode="after")
    def sanitize_duration_for_unanswered(self) -> "CallResponse":
        """Hide legacy ring-time duration on unanswered calls (Twilio often reports ring seconds)."""
        if self.status in ("no_answer", "busy", "failed", "voicemail"):
            self.duration = 0
        elif self.status == "completed" and not self.started_at:
            self.duration = 0
        return self

    class Config:
        from_attributes = True


class CallListResponse(BaseModel):
    calls: List[CallResponse]
    total: int
    page: int
    page_size: int


class CallInitiate(BaseModel):
    lead_id: UUID
    campaign_id: Optional[UUID] = None
    call_type: str = "cold_call"
