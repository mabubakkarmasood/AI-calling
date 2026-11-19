"""TimeTree adapter (access token + calendar id)."""
from __future__ import annotations

import logging
from datetime import datetime

import httpx
from sqlalchemy.orm import Session

from app.models.chat_project import ChatProject
from app.models.tenant import Tenant
from app.services.appointment_providers.base import (
    AppointmentProviderAdapter,
    CreateEventResult,
    SlotCheckResult,
)
from app.services.appointment_providers.appointment_config import load_project_appointment_config

logger = logging.getLogger(__name__)

TIMETREE_API = "https://timetreeapis.com/v1"


class TimeTreeAppointmentProvider(AppointmentProviderAdapter):
    provider_key = "timetree"

    def _headers(self, project: ChatProject) -> dict[str, str] | None:
        cfg = load_project_appointment_config(project)
        token = (cfg.get("timetree_access_token") or "").strip()
        if not token:
            return None
        return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    def _calendar_id(self, project: ChatProject) -> str:
        cfg = load_project_appointment_config(project)
        return (cfg.get("timetree_calendar_id") or "").strip()

    def is_configured(self, project: ChatProject, tenant: Tenant, db: Session) -> bool:
        return bool(self._headers(project) and self._calendar_id(project))

    def check_slot(
        self,
        *,
        tenant: Tenant,
        project: ChatProject,
        db: Session,
        start_at: datetime,
        end_at: datetime,
    ) -> SlotCheckResult:
        if not self.is_configured(project, tenant, db):
            return SlotCheckResult(ok=False, message="TimeTree is not configured for this project.")
        return SlotCheckResult(ok=True)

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
        headers = self._headers(project)
        cal_id = self._calendar_id(project)
        if not headers or not cal_id:
            return CreateEventResult(ok=False, error="TimeTree not configured")
        note = description
        if guest_phone:
            note = f"{note}\nPhone: {guest_phone}"
        if guest_company:
            note = f"{note}\nCompany: {guest_company}"
        if guest_email:
            note = f"{note}\nEmail: {guest_email}"
        payload = {
            "data": {
                "title": summary or f"Meeting with {guest_name}",
                "note": note,
                "start_at": int(start_at.timestamp()),
                "end_at": int(end_at.timestamp()),
                "all_day": False,
            }
        }
        try:
            with httpx.Client(timeout=30) as client:
                resp = client.post(
                    f"{TIMETREE_API}/calendars/{cal_id}/events",
                    headers=headers,
                    json=payload,
                )
            if resp.status_code >= 400:
                return CreateEventResult(ok=False, error=resp.text[:500])
            data = resp.json().get("data") or {}
            return CreateEventResult(ok=True, external_event_id=str(data.get("id") or ""))
        except Exception as e:
            logger.error("TimeTree create failed: %s", e)
            return CreateEventResult(ok=False, error=str(e))
