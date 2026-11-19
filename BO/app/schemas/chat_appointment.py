from datetime import datetime
from typing import Any, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field

AppointmentProvider = Literal["google", "calendly", "timetree", "zoho"]


class ChatAppointmentSettingsResponse(BaseModel):
    enabled: bool = False
    provider: Optional[str] = None
    timezone: str = "UTC"
    duration_minutes: int = 30
    provider_connected: bool = False
    provider_config_public: dict[str, Any] = Field(default_factory=dict)
    email_configured: bool = False
    integrations_connected: dict[str, bool] = Field(default_factory=dict)


class ChatAppointmentSettingsUpdate(BaseModel):
    enabled: Optional[bool] = None
    provider: Optional[AppointmentProvider] = None
    timezone: Optional[str] = Field(default=None, max_length=64)
    duration_minutes: Optional[int] = Field(default=None, ge=15, le=240)
    provider_config: Optional[dict[str, Any]] = None


class ChatAppointmentProviderConfigUpdate(BaseModel):
    provider_config: dict[str, Any]


class ChatAppointmentListItem(BaseModel):
    id: UUID
    status: str
    channel: str
    guest_name: Optional[str] = None
    guest_company: Optional[str] = None
    guest_phone: Optional[str] = None
    guest_email: Optional[str] = None
    start_at: Optional[datetime] = None
    end_at: Optional[datetime] = None
    external_provider: Optional[str] = None
    external_event_id: Optional[str] = None
    created_at: Optional[datetime] = None
    confirmed_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class ChatAppointmentListResponse(BaseModel):
    appointments: list[ChatAppointmentListItem]
    total: int


class ChatAppointmentManualCreate(BaseModel):
    guest_name: str = Field(..., min_length=1, max_length=255)
    guest_email: EmailStr
    guest_phone: str = Field(..., min_length=7, max_length=64)
    guest_company: str | None = Field(default=None, max_length=255)
    date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    time: str = Field(..., pattern=r"^\d{1,2}:\d{2}$")
    confirm_immediately: bool = True
    send_confirmation_email: bool = False
