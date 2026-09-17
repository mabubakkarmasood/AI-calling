"""Admin Chat Panel - calendar-range usage, cost, and project mirror."""
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.admin_user import AdminUser
from app.models.chat_project import ChatProject
from app.models.tenant import Tenant
from app.services.admin_chat_panel_service import (
    get_client_detail,
    get_clients_table,
    get_platform_overview,
    get_project_conversation_detail,
    get_project_detail,
    get_project_stats,
    list_project_conversations,
    parse_date_range,
)
from app.services.whatsapp_block_service import block_number, unblock_number
from app.models.chat_conversation import ChatConversation
from app.utils.admin_auth import require_permission
from app.utils.audit import log_admin_action

router = APIRouter()


class ChatProjectAdminUpdate(BaseModel):
    status: str | None = None
    embed_enabled: bool | None = None


def _range(from_date: str | None, to_date: str | None):
    return parse_date_range(from_date=from_date, to_date=to_date)


@router.get("/overview")
def chat_panel_overview(
    from_date: str | None = Query(None, alias="from"),
    to_date: str | None = Query(None, alias="to"),
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    since, until = _range(from_date, to_date)
    return get_platform_overview(db, since, until)


@router.get("/clients")
def chat_panel_clients(
    from_date: str | None = Query(None, alias="from"),
    to_date: str | None = Query(None, alias="to"),
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    since, until = _range(from_date, to_date)
    return {
        "clients": get_clients_table(db, since, until),
        "from_date": since.strftime("%Y-%m-%d"),
        "to_date": until.strftime("%Y-%m-%d"),
    }


@router.get("/clients/{tenant_id}")
def chat_panel_client_detail(
    tenant_id: UUID,
    from_date: str | None = Query(None, alias="from"),
    to_date: str | None = Query(None, alias="to"),
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    since, until = _range(from_date, to_date)
    detail = get_client_detail(db, tenant_id, since, until)
    if not detail:
        raise HTTPException(status_code=404, detail="Tenant not found")
    return detail


@router.get("/clients/{tenant_id}/projects/{project_id}")
def chat_panel_project_detail(
    tenant_id: UUID,
    project_id: UUID,
    from_date: str | None = Query(None, alias="from"),
    to_date: str | None = Query(None, alias="to"),
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    since, until = _range(from_date, to_date)
    detail = get_project_detail(db, tenant_id, project_id, since, until)
    if not detail:
        raise HTTPException(status_code=404, detail="Chat project not found")
    return detail


@router.patch("/clients/{tenant_id}/projects/{project_id}")
def chat_panel_update_project(
    tenant_id: UUID,
    project_id: UUID,
    body: ChatProjectAdminUpdate,
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    project = (
        db.query(ChatProject)
        .filter(ChatProject.id == project_id, ChatProject.tenant_id == tenant_id)
        .first()
    )
    if not project:
        raise HTTPException(status_code=404, detail="Chat project not found")

    if body.status is not None:
        status = body.status.strip().lower()
        if status not in ("active", "archived"):
            raise HTTPException(status_code=400, detail="status must be active or archived")
        project.status = status
    if body.embed_enabled is not None:
        project.embed_enabled = body.embed_enabled

    db.commit()
    db.refresh(project)
    log_admin_action(
        db,
        admin.id,
        admin.email,
        "chat_panel.update_project",
        "chat_project",
        str(project_id),
        body.model_dump(exclude_none=True),
        None,
    )
    return {
        "project_id": str(project.id),
        "status": project.status,
        "embed_enabled": bool(project.embed_enabled),
    }


@router.get("/clients/{tenant_id}/projects/{project_id}/stats")
def chat_panel_project_stats(
    tenant_id: UUID,
    project_id: UUID,
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    return get_project_stats(db, tenant_id, project_id)


@router.get("/clients/{tenant_id}/projects/{project_id}/contacts")
def chat_panel_list_contacts(
    tenant_id: UUID,
    project_id: UUID,
    from_date: datetime | None = Query(None, alias="from"),
    to_date: datetime | None = Query(None, alias="to"),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    from app.api.chat_conversations import _get_project
    from app.models.chat_project_contact import ChatProjectContact
    from app.schemas.chat_conversation import ChatProjectContactListResponse, ChatProjectContactResponse

    _get_project(db, tenant_id, project_id)
    q = db.query(ChatProjectContact).filter(
        ChatProjectContact.tenant_id == tenant_id,
        ChatProjectContact.chat_project_id == project_id,
    )
    if from_date:
        q = q.filter(ChatProjectContact.last_seen_at >= from_date)
    if to_date:
        q = q.filter(ChatProjectContact.last_seen_at <= to_date)
    total = q.count()
    rows = (
        q.order_by(ChatProjectContact.last_seen_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return ChatProjectContactListResponse(
        contacts=[ChatProjectContactResponse.model_validate(r) for r in rows],
        total=total,
    )


@router.get("/clients/{tenant_id}/projects/{project_id}/website-visitors")
def chat_panel_list_website_visitors(
    tenant_id: UUID,
    project_id: UUID,
    from_date: datetime | None = Query(None, alias="from"),
    to_date: datetime | None = Query(None, alias="to"),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    from app.api.chat_conversations import _get_project
    from app.services.chat_contact_service import list_website_visitors as _list_visitors

    _get_project(db, tenant_id, project_id)
    return _list_visitors(
        db,
        tenant_id,
        project_id,
        from_date=from_date,
        to_date=to_date,
        limit=limit,
        offset=offset,
    )


@router.get("/clients/{tenant_id}/projects/{project_id}/conversations")
def chat_panel_list_conversations(
    tenant_id: UUID,
    project_id: UUID,
    handoff_only: bool = Query(False),
    from_date: datetime | None = Query(None, alias="from"),
    to_date: datetime | None = Query(None, alias="to"),
    customer_phone: str | None = Query(None),
    session_id: str | None = Query(None),
    conversation_id: UUID | None = Query(None),
    limit: int = Query(200, ge=1, le=500),
    offset: int = Query(0, ge=0),
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    return list_project_conversations(
        db,
        tenant_id,
        project_id,
        handoff_only=handoff_only,
        from_date=from_date,
        to_date=to_date,
        customer_phone=customer_phone,
        session_id=session_id,
        conversation_id=conversation_id,
        limit=limit,
        offset=offset,
    )


@router.get("/clients/{tenant_id}/projects/{project_id}/conversations/{conversation_id}")
def chat_panel_get_conversation(
    tenant_id: UUID,
    project_id: UUID,
    conversation_id: UUID,
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    detail = get_project_conversation_detail(db, tenant_id, project_id, conversation_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return detail


@router.post("/clients/{tenant_id}/projects/{project_id}/conversations/{conversation_id}/block")
def chat_panel_block_conversation(
    tenant_id: UUID,
    project_id: UUID,
    conversation_id: UUID,
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    conv = (
        db.query(ChatConversation)
        .filter(
            ChatConversation.id == conversation_id,
            ChatConversation.tenant_id == tenant_id,
            ChatConversation.chat_project_id == project_id,
        )
        .first()
    )
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    if conv.channel != "whatsapp" or not conv.customer_phone:
        raise HTTPException(status_code=400, detail="Only WhatsApp conversations can be blocked")
    row = block_number(db, tenant_id, project_id, conv.customer_phone, reason="admin panel")
    return {"phone_e164": row.phone_e164, "id": str(row.id)}


@router.post("/clients/{tenant_id}/projects/{project_id}/conversations/{conversation_id}/unblock")
def chat_panel_unblock_conversation(
    tenant_id: UUID,
    project_id: UUID,
    conversation_id: UUID,
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    conv = (
        db.query(ChatConversation)
        .filter(
            ChatConversation.id == conversation_id,
            ChatConversation.tenant_id == tenant_id,
            ChatConversation.chat_project_id == project_id,
        )
        .first()
    )
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    if conv.channel != "whatsapp" or not conv.customer_phone:
        raise HTTPException(status_code=400, detail="Only WhatsApp conversations can be unblocked")
    if not unblock_number(db, tenant_id, project_id, conv.customer_phone):
        raise HTTPException(status_code=404, detail="Number not blocked")
    return {"status": "unblocked"}
