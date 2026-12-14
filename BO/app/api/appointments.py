"""Unified appointments: campaign meetings, direct calling meetings, and chat bookings."""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models.call import Call
from app.models.campaign import Campaign
from app.models.chat_appointment import ChatAppointment
from app.models.chat_project import ChatProject
from app.schemas.appointments import AppointmentCounts, AppointmentListItem, AppointmentListResponse
from app.utils.tenant_context import get_current_tenant_id

router = APIRouter()

_CANCELLED = ("cancelled", "canceled")


def _matches(item: AppointmentListItem, needle: str) -> bool:
    blob = " ".join(
        part
        for part in (
            item.guest_name,
            item.guest_email,
            item.guest_phone,
            item.guest_company,
            item.campaign_name,
            item.project_name,
            item.notes,
            item.channel,
            item.direction,
        )
        if part
    ).lower()
    return needle in blob


def _call_item(call: Call) -> AppointmentListItem:
    lead = call.lead
    campaign = call.campaign
    direction = (call.direction or "outbound").strip().lower()
    source = "campaign" if call.campaign_id else "calling"
    phone = None
    if lead and lead.phone:
        phone = lead.phone
    elif direction == "inbound":
        phone = call.caller_number
    return AppointmentListItem(
        id=f"call-{call.id}",
        source=source,  # type: ignore[arg-type]
        guest_name=lead.name if lead else None,
        guest_email=lead.email if lead else None,
        guest_phone=phone,
        guest_company=lead.company if lead else None,
        start_at=call.meeting_time,
        status="meeting_scheduled",
        notes=(call.meeting_notes or call.summary or None),
        campaign_id=str(call.campaign_id) if call.campaign_id else None,
        campaign_name=campaign.name if campaign else None,
        call_id=str(call.id),
        direction=direction,
        channel="voice",
    )


def _chat_item(appt: ChatAppointment, project_name: str | None) -> AppointmentListItem:
    return AppointmentListItem(
        id=f"chat-{appt.id}",
        source="chat",
        guest_name=appt.guest_name,
        guest_email=appt.guest_email,
        guest_phone=appt.guest_phone,
        guest_company=appt.guest_company,
        start_at=appt.start_at or appt.confirmed_at or appt.created_at,
        status=appt.status or "booked",
        notes=appt.error_message,
        chat_project_id=str(appt.chat_project_id),
        project_name=project_name or "Chat",
        channel=appt.channel or "embed",
    )


@router.get("", response_model=AppointmentListResponse)
def list_appointments(
    source: str = Query("all", description="all | campaign | chat | calling"),
    campaign_id: UUID | None = Query(None),
    channel: str | None = Query(None, description="embed | whatsapp, used with source=chat"),
    direction: str | None = Query(None, description="inbound | outbound, used with source=calling"),
    search: str | None = Query(None),
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    source_key = (source or "all").strip().lower()
    if source_key not in ("all", "campaign", "chat", "calling"):
        raise HTTPException(status_code=400, detail="source must be all, campaign, chat, or calling")

    calls = (
        db.query(Call)
        .options(joinedload(Call.lead), joinedload(Call.campaign))
        .filter(Call.tenant_id == tenant_id, Call.meeting_time.isnot(None))
        .all()
    )
    call_items = [_call_item(c) for c in calls]
    campaign_items = [i for i in call_items if i.source == "campaign"]
    calling_items = [i for i in call_items if i.source == "calling"]

    chat_rows = (
        db.query(ChatAppointment, ChatProject.company_name)
        .join(ChatProject, ChatProject.id == ChatAppointment.chat_project_id)
        .filter(ChatAppointment.tenant_id == tenant_id)
        .filter(ChatAppointment.status.notin_(_CANCELLED))
        .all()
    )
    chat_items = [_chat_item(appt, name) for appt, name in chat_rows]

    counts = AppointmentCounts(
        campaign=len(campaign_items),
        chat=len(chat_items),
        calling=len(calling_items),
    )

    if source_key == "campaign":
        items = campaign_items
        if campaign_id:
            wanted = str(campaign_id)
            exists = (
                db.query(Campaign.id)
                .filter(Campaign.id == campaign_id, Campaign.tenant_id == tenant_id)
                .first()
            )
            if not exists:
                raise HTTPException(status_code=404, detail="Campaign not found")
            items = [i for i in items if i.campaign_id == wanted]
    elif source_key == "chat":
        items = chat_items
        channel_key = (channel or "").strip().lower()
        if channel_key in ("embed", "whatsapp"):
            items = [i for i in items if (i.channel or "").strip().lower() == channel_key]
    elif source_key == "calling":
        items = calling_items
        direction_key = (direction or "").strip().lower()
        if direction_key in ("inbound", "outbound"):
            items = [i for i in items if (i.direction or "outbound").strip().lower() == direction_key]
    else:
        items = campaign_items + calling_items + chat_items

    needle = (search or "").strip().lower()
    if needle:
        items = [i for i in items if _matches(i, needle)]

    items.sort(key=lambda i: i.start_at or datetime_min(), reverse=True)
    return AppointmentListResponse(appointments=items, total=len(items), counts=counts)


def datetime_min():
    from datetime import datetime

    return datetime.min
