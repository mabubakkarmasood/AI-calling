"""Calendly adapter (PAT + event type URI)."""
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

CALENDLY_API = "https://api.calendly.com"


class CalendlyAppointmentProvider(AppointmentProviderAdapter):
    provider_key = "calendly"

    def _headers(self, project: ChatProject) -> dict[str, str] | None:
        cfg = load_project_appointment_config(project)
        pat = (cfg.get("calendly_pat") or "").strip()
        if not pat:
            return None
        return {"Authorization": f"Bearer {pat}", "Content-Type": "application/json"}

    def is_configured(self, project: ChatProject, tenant: Tenant, db: Session) -> bool:
        cfg = load_project_appointment_config(project)
        return bool((cfg.get("calendly_pat") or "").strip() and (cfg.get("calendly_event_type_uri") or "").strip())

    def check_slot(
        self,
        *,
        tenant: Tenant,
        project: ChatProject,
        db: Session,
        start_at: datetime,
        end_at: datetime,
    ) -> SlotCheckResult:
        headers = self._headers(project)
        cfg = load_project_appointment_config(project)
        event_type = (cfg.get("calendly_event_type_uri") or "").strip()
        if not headers or not event_type:
            return SlotCheckResult(ok=False, message="Calendly is not configured for this project.")
        try:
            params = {
                "event_type": event_type,
                "start_time": start_at.strftime("%Y-%m-%dT%H:%M:%S"),
                "end_time": end_at.strftime("%Y-%m-%dT%H:%M:%S"),
            }
            with httpx.Client(timeout=30) as client:
                resp = client.get(f"{CALENDLY_API}/event_type_available_times", headers=headers, params=params)
            if resp.status_code >= 400:
                return SlotCheckResult(ok=True)
            data = resp.json()
            times = data.get("collection") or []
            if not times:
                return SlotCheckResult(
                    ok=False,
                    message="That time is not available on Calendly. Try another time.",
                )
            return SlotCheckResult(ok=True)
        except Exception as e:
            logger.warning("Calendly availability check failed: %s", e)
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
        cfg = load_project_appointment_config(project)
        event_type = (cfg.get("calendly_event_type_uri") or "").strip()
        if not headers or not event_type:
            return CreateEventResult(ok=False, error="Calendly not configured")
        if not guest_email:
            return CreateEventResult(ok=False, error="Guest email required for Calendly")
        try:
            with httpx.Client(timeout=30) as client:
                me = client.get(f"{CALENDLY_API}/users/me", headers=headers)
                me.raise_for_status()
                user_uri = (me.json().get("resource") or {}).get("uri") or ""
                payload = {
                    "event_type": event_type,
                    "start_time": start_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "invitee": {
                        "email": guest_email,
                        "name": guest_name or guest_email,
                        "timezone": project.appointment_timezone or "UTC",
                    },
                }
                if guest_phone:
                    payload["invitee"]["text_reminder_number"] = guest_phone
                resp = client.post(
                    f"{CALENDLY_API}/scheduled_events",
                    headers=headers,
                    json=payload,
                )
            if resp.status_code >= 400:
                return CreateEventResult(ok=False, error=resp.text[:500])
            body = resp.json()
            resource = body.get("resource") or {}
            return CreateEventResult(ok=True, external_event_id=str(resource.get("uri") or resource.get("uuid") or ""))
        except Exception as e:
            logger.error("Calendly create failed: %s", e)
            return CreateEventResult(ok=False, error=str(e))
