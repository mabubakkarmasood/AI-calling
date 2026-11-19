"""Chat project appointment settings and booking admin APIs."""
from __future__ import annotations

import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.chat_appointment import ChatAppointment
from app.models.chat_project import ChatProject
from app.models.tenant import Tenant
from app.schemas.chat_appointment import (
    ChatAppointmentListItem,
    ChatAppointmentListResponse,
    ChatAppointmentManualCreate,
    ChatAppointmentProviderConfigUpdate,
    ChatAppointmentSettingsResponse,
    ChatAppointmentSettingsUpdate,
)
from app.services.chat_appointment_service import create_manual_appointment
from app.services.appointment_providers.factory import get_appointment_provider
from app.services.appointment_providers.appointment_config import (
    load_project_appointment_config,
    save_project_appointment_config,
)
from app.services.tenant_email_service import is_email_configured
from app.utils.iana_timezone import normalize_iana_timezone
from app.utils.tenant_context import get_current_tenant_id

logger = logging.getLogger(__name__)
router = APIRouter()


def _load_project(db: Session, tenant_id: UUID, project_id: UUID) -> ChatProject:
    project = (
        db.query(ChatProject)
        .filter(ChatProject.id == project_id, ChatProject.tenant_id == tenant_id)
        .first()
    )
    if not project:
        raise HTTPException(status_code=404, detail="Chat project not found")
    return project


def _settings_response(db: Session, tenant: Tenant, project: ChatProject) -> ChatAppointmentSettingsResponse:
    from app.services.appointment_providers.calendly import CalendlyAppointmentProvider
    from app.services.appointment_providers.google import GoogleAppointmentProvider
    from app.services.appointment_providers.timetree import TimeTreeAppointmentProvider
    from app.services.appointment_providers.zoho import ZohoCalendarAppointmentProvider

    provider = get_appointment_provider(project.appointment_provider)
    cfg = load_project_appointment_config(project)
    connected = bool(provider and provider.is_configured(project, tenant, db))
    public_cfg: dict = {}
    if cfg.get("calendar_id"):
        public_cfg["calendar_id"] = cfg["calendar_id"]
    if cfg.get("calendly_event_type_uri"):
        public_cfg["calendly_event_type_uri"] = cfg["calendly_event_type_uri"]
    if cfg.get("timetree_calendar_id"):
        public_cfg["timetree_calendar_id"] = cfg["timetree_calendar_id"]
    if cfg.get("zoho_calendar_id"):
        public_cfg["zoho_calendar_id"] = cfg["zoho_calendar_id"]
    if cfg.get("calendly_pat"):
        public_cfg["calendly_pat_set"] = True
    if cfg.get("timetree_access_token"):
        public_cfg["timetree_token_set"] = True
    integrations = {
        "google": GoogleAppointmentProvider().is_configured(project, tenant, db),
        "calendly": CalendlyAppointmentProvider().is_configured(project, tenant, db),
        "timetree": TimeTreeAppointmentProvider().is_configured(project, tenant, db),
        "zoho": ZohoCalendarAppointmentProvider().is_configured(project, tenant, db),
    }
    return ChatAppointmentSettingsResponse(
        enabled=bool(project.appointment_enabled),
        provider=project.appointment_provider,
        timezone=project.appointment_timezone or "UTC",
        duration_minutes=int(project.appointment_duration_minutes or 30),
        provider_connected=connected,
        provider_config_public=public_cfg,
        email_configured=is_email_configured(tenant),
        integrations_connected=integrations,
    )


@router.get("/{project_id}/appointments/settings", response_model=ChatAppointmentSettingsResponse)
def get_appointment_settings(
    project_id: UUID,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    project = _load_project(db, tenant_id, project_id)
    return _settings_response(db, tenant, project)


@router.put("/{project_id}/appointments/settings", response_model=ChatAppointmentSettingsResponse)
def update_appointment_settings(
    project_id: UUID,
    body: ChatAppointmentSettingsUpdate,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    project = _load_project(db, tenant_id, project_id)
    if body.enabled is not None:
        project.appointment_enabled = bool(body.enabled)
    if body.provider is not None:
        project.appointment_provider = body.provider
    if body.timezone is not None:
        try:
            project.appointment_timezone = normalize_iana_timezone(body.timezone.strip() or "UTC")
        except ValueError as e:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from e
    if body.duration_minutes is not None:
        project.appointment_duration_minutes = int(body.duration_minutes)
    if body.provider_config is not None:
        existing = load_project_appointment_config(project)
        merged = {**existing, **body.provider_config}
        save_project_appointment_config(project, merged)
    db.add(project)
    db.commit()
    db.refresh(project)
    return _settings_response(db, tenant, project)


@router.put("/{project_id}/appointments/provider-config", response_model=ChatAppointmentSettingsResponse)
def update_provider_config(
    project_id: UUID,
    body: ChatAppointmentProviderConfigUpdate,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    project = _load_project(db, tenant_id, project_id)
    existing = load_project_appointment_config(project)
    merged = {**existing, **body.provider_config}
    save_project_appointment_config(project, merged)
    db.add(project)
    db.commit()
    db.refresh(project)
    return _settings_response(db, tenant, project)


@router.get("/{project_id}/appointments/bookings", response_model=ChatAppointmentListResponse)
def list_appointments(
    project_id: UUID,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status_filter: str | None = Query(None, alias="status"),
    search: str | None = Query(None, max_length=200),
    channel: str | None = Query(None, max_length=32),
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    _load_project(db, tenant_id, project_id)
    q = db.query(ChatAppointment).filter(
        ChatAppointment.tenant_id == tenant_id,
        ChatAppointment.chat_project_id == project_id,
    )
    if status_filter:
        q = q.filter(ChatAppointment.status == status_filter.strip())
    search = (search or "").strip() if search else ""
    if search:
        like = f"%{search}%"
        from sqlalchemy import or_

        q = q.filter(
            or_(
                ChatAppointment.guest_name.ilike(like),
                ChatAppointment.guest_email.ilike(like),
                ChatAppointment.guest_phone.ilike(like),
                ChatAppointment.guest_company.ilike(like),
            )
        )
    channel_filter = (channel or "").strip() if channel else ""
    if channel_filter:
        q = q.filter(ChatAppointment.channel == channel_filter)
    total = q.count()
    rows = (
        q.order_by(ChatAppointment.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return ChatAppointmentListResponse(
        appointments=[ChatAppointmentListItem.model_validate(r) for r in rows],
        total=total,
    )


@router.post("/{project_id}/appointments/bookings/manual", response_model=ChatAppointmentListItem)
def create_manual_booking(
    project_id: UUID,
    body: ChatAppointmentManualCreate,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    project = _load_project(db, tenant_id, project_id)
    appt, message = create_manual_appointment(
        db,
        tenant,
        project,
        guest_name=body.guest_name,
        guest_email=str(body.guest_email),
        guest_phone=body.guest_phone,
        guest_company=body.guest_company or "",
        date_str=body.date,
        time_str=body.time,
        confirm_immediately=body.confirm_immediately,
        send_confirmation_email=body.send_confirmation_email,
    )
    if not appt:
        raise HTTPException(status_code=400, detail=message)
    if appt.status == "failed":
        raise HTTPException(status_code=400, detail=message)
    db.refresh(appt)
    item = ChatAppointmentListItem.model_validate(appt)
    return item


@router.post("/{project_id}/appointments/bookings/{appointment_id}/cancel")
def cancel_appointment(
    project_id: UUID,
    appointment_id: UUID,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    project = _load_project(db, tenant_id, project_id)
    appt = (
        db.query(ChatAppointment)
        .filter(
            ChatAppointment.id == appointment_id,
            ChatAppointment.tenant_id == tenant_id,
            ChatAppointment.chat_project_id == project_id,
        )
        .first()
    )
    if not appt:
        raise HTTPException(status_code=404, detail="Appointment not found")
    if appt.status == "cancelled":
        return {"ok": True, "status": "cancelled"}
    provider = get_appointment_provider(appt.external_provider or project.appointment_provider)
    if provider and appt.external_event_id:
        provider.cancel_event(
            tenant=tenant,
            project=project,
            db=db,
            external_event_id=appt.external_event_id,
        )
    appt.status = "cancelled"
    db.commit()
    return {"ok": True, "status": "cancelled"}
