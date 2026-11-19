"""Google Calendar adapter for chat appointments."""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.models.chat_project import ChatProject
from app.models.tenant import Tenant
from app.services.appointment_providers.base import (
    AppointmentProviderAdapter,
    CreateEventResult,
    SlotCheckResult,
)
from app.services.appointment_providers.appointment_config import load_project_appointment_config
from app.services.google_calendar import GoogleCalendarService
from app.utils.iana_timezone import rfc3339_in_timezone

logger = logging.getLogger(__name__)


class GoogleAppointmentProvider(AppointmentProviderAdapter):
    provider_key = "google"

    def _calendar_id(self, project: ChatProject) -> str:
        cfg = load_project_appointment_config(project)
        return (cfg.get("calendar_id") or "primary").strip() or "primary"

    def is_configured(self, project: ChatProject, tenant: Tenant, db: Session) -> bool:
        return bool(tenant.google_credentials_encrypted)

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
            return SlotCheckResult(ok=False, message="Google Calendar is not connected for this account.")
        date_str = start_at.strftime("%Y-%m-%d")
        time_str = start_at.strftime("%H:%M")
        svc = GoogleCalendarService()
        try:
            gsvc = svc._get_service(str(tenant.id), db)
            cal_id = self._calendar_id(project)
            tz = project.appointment_timezone or "UTC"
            time_min = rfc3339_in_timezone(start_at, tz)
            time_max = rfc3339_in_timezone(end_at, tz)
            events_result = gsvc.events().list(
                calendarId=cal_id,
                timeMin=time_min,
                timeMax=time_max,
                singleEvents=True,
            ).execute()
            items = events_result.get("items") or []
            if items:
                alts = svc.check_availability(str(tenant.id), date_str, db).get("available_slots") or []
                alts = [s for s in alts if s != time_str][:5]
                return SlotCheckResult(
                    ok=False,
                    message="That time is no longer available. Please pick another time.",
                    alternative_times=alts,
                )
            return SlotCheckResult(ok=True)
        except Exception as e:
            logger.warning("Google slot check failed (allowing booking): %s", e)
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
        if not self.is_configured(project, tenant, db):
            return CreateEventResult(ok=False, error="Google Calendar not connected")
        svc = GoogleCalendarService()
        try:
            gsvc = svc._get_service(str(tenant.id), db)
            cal_id = self._calendar_id(project)
            tz = project.appointment_timezone or "UTC"
            body: dict[str, Any] = {
                "summary": summary,
                "description": description,
                "start": {"dateTime": start_at.isoformat(), "timeZone": tz},
                "end": {"dateTime": end_at.isoformat(), "timeZone": tz},
            }
            attendees = []
            if guest_email:
                attendees.append({"email": guest_email})
            if guest_phone:
                body["description"] = (description or "") + f"\nPhone: {guest_phone}"
            if guest_company:
                body["description"] = (body.get("description") or "") + f"\nCompany: {guest_company}"
            if attendees:
                body["attendees"] = attendees
            created = gsvc.events().insert(
                calendarId=cal_id,
                body=body,
                sendNotifications=bool(guest_email),
            ).execute()
            return CreateEventResult(ok=True, external_event_id=str(created.get("id") or ""))
        except Exception as e:
            logger.error("Google create event failed: %s", e)
            return CreateEventResult(ok=False, error=str(e))

    def cancel_event(
        self,
        *,
        tenant: Tenant,
        project: ChatProject,
        db: Session,
        external_event_id: str,
    ) -> bool:
        if not external_event_id or not self.is_configured(project, tenant, db):
            return False
        try:
            svc = GoogleCalendarService()
            gsvc = svc._get_service(str(tenant.id), db)
            cal_id = self._calendar_id(project)
            gsvc.events().delete(calendarId=cal_id, eventId=external_event_id).execute()
            return True
        except Exception as e:
            logger.warning("Google cancel failed: %s", e)
            return False
