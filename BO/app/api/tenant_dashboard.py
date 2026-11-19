"""Tenant dashboard widgets (appointments, chat handoffs)."""
from datetime import datetime, timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_, and_
from sqlalchemy.orm import Session

from app.database import get_db
from sqlalchemy.orm import joinedload

from app.models.call import Call
from app.models.chat_appointment import ChatAppointment
from app.models.chat_conversation import ChatConversation
from app.models.chat_project import ChatProject
from app.schemas.tenant_dashboard import (
    DashboardAppointmentItem,
    DashboardAppointmentsResponse,
    DashboardChatActivityItem,
    DashboardChatActivityResponse,
)
from app.utils.tenant_context import get_current_tenant_id

router = APIRouter()


@router.get("/appointments", response_model=DashboardAppointmentsResponse)
def dashboard_appointments(
    limit: int = Query(8, ge=1, le=50),
    days: int = Query(30, ge=1, le=90),
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    since = datetime.utcnow() - timedelta(days=days)
    chat_rows = (
        db.query(ChatAppointment, ChatProject.company_name)
        .join(ChatProject, ChatProject.id == ChatAppointment.chat_project_id)
        .filter(ChatAppointment.tenant_id == tenant_id)
        .filter(
            or_(
                ChatAppointment.start_at >= since,
                and_(ChatAppointment.start_at.is_(None), ChatAppointment.created_at >= since),
            )
        )
        .filter(ChatAppointment.status.notin_(["cancelled", "canceled"]))
        .all()
    )
    items: list[DashboardAppointmentItem] = [
        DashboardAppointmentItem(
            id=str(appt.id),
            chat_project_id=str(appt.chat_project_id),
            project_name=project_name or "Chat project",
            guest_name=appt.guest_name,
            guest_email=appt.guest_email,
            guest_phone=appt.guest_phone,
            start_at=appt.start_at,
            status=appt.status,
            channel=appt.channel or "embed",
        )
        for appt, project_name in chat_rows
    ]

    # Voice / AI calling meetings (same source as "Meetings booked" stat & activity feed).
    call_rows = (
        db.query(Call)
        .options(joinedload(Call.lead))
        .filter(Call.tenant_id == tenant_id, Call.meeting_time.isnot(None), Call.meeting_time >= since)
        .order_by(Call.meeting_time.desc())
        .limit(limit * 3)
        .all()
    )
    for call in call_rows:
        lead = call.lead
        direction = (call.direction or "outbound").strip().lower()
        items.append(
            DashboardAppointmentItem(
                id=f"call-{call.id}",
                chat_project_id="",
                project_name="AI calling",
                guest_name=lead.name if lead else None,
                guest_email=lead.email if lead else None,
                guest_phone=lead.phone if lead else (call.caller_number if direction == "inbound" else None),
                start_at=call.meeting_time,
                status=lead.status if lead and lead.status else "meeting_scheduled",
                channel="voice",
                direction=direction,
            )
        )

    items.sort(key=lambda x: x.start_at or datetime.min, reverse=True)
    items = items[:limit]
    return DashboardAppointmentsResponse(appointments=items, total=len(items))


@router.get("/chat-activity", response_model=DashboardChatActivityResponse)
def dashboard_chat_activity(
    limit: int = Query(8, ge=1, le=50),
    days: int = Query(30, ge=1, le=90),
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    since = datetime.utcnow() - timedelta(days=days)
    handoff_rows = (
        db.query(ChatConversation, ChatProject.company_name)
        .join(ChatProject, ChatProject.id == ChatConversation.chat_project_id)
        .filter(ChatConversation.tenant_id == tenant_id)
        .filter(
            or_(
                ChatConversation.status.in_(["handoff_pending", "human_active"]),
                ChatConversation.handoff_requested_at >= since,
            )
        )
        .order_by(
            ChatConversation.last_message_at.desc().nullslast(),
            ChatConversation.handoff_requested_at.desc().nullslast(),
            ChatConversation.created_at.desc(),
        )
        .limit(limit)
        .all()
    )
    items: list[DashboardChatActivityItem] = []
    seen_ids: set[str] = set()

    def _append(conv: ChatConversation, project_name: str | None) -> None:
        cid = str(conv.id)
        if cid in seen_ids:
            return
        seen_ids.add(cid)
        items.append(
            DashboardChatActivityItem(
                conversation_id=cid,
                chat_project_id=str(conv.chat_project_id),
                project_name=project_name or "Chat project",
                status=conv.status,
                channel=conv.channel,
                customer_label=conv.customer_label,
                customer_phone=conv.customer_phone,
                last_message_preview=(conv.last_message_preview or "")[:200] or None,
                handoff_requested_at=conv.handoff_requested_at,
                last_message_at=conv.last_message_at,
                pending_handoff=conv.status == "handoff_pending",
            )
        )

    for conv, project_name in handoff_rows:
        _append(conv, project_name)

    if len(items) < limit:
        recent_rows = (
            db.query(ChatConversation, ChatProject.company_name)
            .join(ChatProject, ChatProject.id == ChatConversation.chat_project_id)
            .filter(ChatConversation.tenant_id == tenant_id)
            .filter(ChatConversation.last_message_at.isnot(None))
            .filter(ChatConversation.last_message_at >= since)
            .order_by(ChatConversation.last_message_at.desc())
            .limit(limit * 2)
            .all()
        )
        for conv, project_name in recent_rows:
            _append(conv, project_name)
            if len(items) >= limit:
                break

    return DashboardChatActivityResponse(items=items, total=len(items))
