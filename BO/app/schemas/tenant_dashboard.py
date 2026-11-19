from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel


class DashboardAppointmentItem(BaseModel):
    id: str
    chat_project_id: str
    project_name: str
    guest_name: Optional[str] = None
    guest_email: Optional[str] = None
    guest_phone: Optional[str] = None
    start_at: Optional[datetime] = None
    status: str
    channel: str
    direction: Optional[str] = None


class DashboardAppointmentsResponse(BaseModel):
    appointments: List[DashboardAppointmentItem]
    total: int


class DashboardChatActivityItem(BaseModel):
    conversation_id: str
    chat_project_id: str
    project_name: str
    status: str
    channel: str
    customer_label: Optional[str] = None
    customer_phone: Optional[str] = None
    last_message_preview: Optional[str] = None
    handoff_requested_at: Optional[datetime] = None
    last_message_at: Optional[datetime] = None
    pending_handoff: bool = False


class DashboardChatActivityResponse(BaseModel):
    items: List[DashboardChatActivityItem]
    total: int
