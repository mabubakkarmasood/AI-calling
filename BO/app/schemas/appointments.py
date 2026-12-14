from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel

AppointmentSource = Literal["campaign", "chat", "calling"]


class AppointmentListItem(BaseModel):
    id: str
    source: AppointmentSource
    guest_name: Optional[str] = None
    guest_email: Optional[str] = None
    guest_phone: Optional[str] = None
    guest_company: Optional[str] = None
    start_at: Optional[datetime] = None
    status: str
    notes: Optional[str] = None
    campaign_id: Optional[str] = None
    campaign_name: Optional[str] = None
    chat_project_id: Optional[str] = None
    project_name: Optional[str] = None
    call_id: Optional[str] = None
    direction: Optional[str] = None
    channel: Optional[str] = None


class AppointmentCounts(BaseModel):
    campaign: int = 0
    chat: int = 0
    calling: int = 0


class AppointmentListResponse(BaseModel):
    appointments: list[AppointmentListItem]
    total: int
    counts: AppointmentCounts
