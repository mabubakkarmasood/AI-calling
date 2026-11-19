"""Zoho Calendar adapter (uses tenant Zoho OAuth + calendar id on project)."""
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


class ZohoCalendarAppointmentProvider(AppointmentProviderAdapter):
    provider_key = "zoho"

    def _calendar_id(self, project: ChatProject) -> str:
        cfg = load_project_appointment_config(project)
        return (cfg.get("zoho_calendar_id") or "").strip()

    def _access_token(self, tenant: Tenant, db: Session) -> str | None:
        if not tenant.zoho_credentials_encrypted:
            return None
        try:
            from app.utils.encryption import decrypt_data

            data = decrypt_data(tenant.zoho_credentials_encrypted)
            token = (data.get("access_token") or "").strip()
            return token or None
        except Exception as e:
            logger.warning("Zoho token read failed: %s", e)
            return None

    def is_configured(self, project: ChatProject, tenant: Tenant, db: Session) -> bool:
        return bool(tenant.zoho_credentials_encrypted and self._calendar_id(project))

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
            return SlotCheckResult(ok=False, message="Zoho Calendar is not configured.")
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
        token = self._access_token(tenant, db)
        cal_id = self._calendar_id(project)
        if not token or not cal_id:
            return CreateEventResult(ok=False, error="Zoho Calendar not configured")
        tz = project.appointment_timezone or "UTC"
        payload = {
            "title": summary or f"Meeting with {guest_name}",
            "dateandtime": {
                "start": start_at.strftime("%Y%m%dT%H%M%S"),
                "end": end_at.strftime("%Y%m%dT%H%M%S"),
                "timezone": tz,
            },
            "description": description,
        }
        if guest_email:
            payload["attendees"] = [{"email": guest_email, "status": "NEEDS-ACTION"}]
        headers = {"Authorization": f"Zoho-oauthtoken {token}", "Content-Type": "application/json"}
        try:
            with httpx.Client(timeout=30) as client:
                resp = client.post(
                    f"https://calendar.zoho.com/api/v1/calendars/{cal_id}/events",
                    headers=headers,
                    json=payload,
                )
            if resp.status_code >= 400:
                return CreateEventResult(ok=False, error=resp.text[:500])
            body = resp.json()
            ev = body.get("events") or body.get("event") or body
            eid = ""
            if isinstance(ev, list) and ev:
                eid = str(ev[0].get("uid") or ev[0].get("id") or "")
            elif isinstance(ev, dict):
                eid = str(ev.get("uid") or ev.get("id") or "")
            return CreateEventResult(ok=True, external_event_id=eid)
        except Exception as e:
            logger.error("Zoho calendar create failed: %s", e)
            return CreateEventResult(ok=False, error=str(e))
