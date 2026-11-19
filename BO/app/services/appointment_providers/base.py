"""Base types for chat appointment calendar providers."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.models.chat_project import ChatProject
from app.models.tenant import Tenant


@dataclass
class SlotCheckResult:
    ok: bool
    message: str = ""
    alternative_times: list[str] = field(default_factory=list)


@dataclass
class CreateEventResult:
    ok: bool
    external_event_id: str = ""
    error: str = ""


class AppointmentProviderAdapter(ABC):
    provider_key: str = ""

    @abstractmethod
    def is_configured(self, project: ChatProject, tenant: Tenant, db: Session) -> bool:
        ...

    @abstractmethod
    def check_slot(
        self,
        *,
        tenant: Tenant,
        project: ChatProject,
        db: Session,
        start_at: datetime,
        end_at: datetime,
    ) -> SlotCheckResult:
        ...

    @abstractmethod
    def create_event(
        self,
        *,
        tenant: Tenant,
        project: ChatProject,
        db: Session,
        start_at: datetime,
        end_at: datetime,
        guest_name: str,
        guest_email: str,
        guest_phone: str,
        guest_company: str,
        summary: str,
        description: str,
    ) -> CreateEventResult:
        ...

    def cancel_event(
        self,
        *,
        tenant: Tenant,
        project: ChatProject,
        db: Session,
        external_event_id: str,
    ) -> bool:
        return False

    def public_config_view(self, config: dict[str, Any]) -> dict[str, Any]:
        """Safe subset for API responses (no secrets)."""
        out: dict[str, Any] = {}
        for key in ("calendar_id", "calendly_event_type_uri", "timetree_calendar_id", "zoho_calendar_id"):
            if config.get(key):
                out[key] = config[key]
        if config.get("calendly_pat"):
            out["calendly_pat_set"] = True
        if config.get("timetree_access_token"):
            out["timetree_token_set"] = True
        return out
