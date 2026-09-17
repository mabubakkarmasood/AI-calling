"""Chat conversation records, live handoff, staff replies."""
import logging
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.chat_conversation import ChatConversation, ChatHandoffRequest, ChatMessage
from app.models.chat_project import ChatProject
from app.schemas.chat_conversation import (
    ChatConversationDetailResponse,
    ChatConversationListResponse,
    ChatConversationResponse,
    ChatMessageResponse,
    ChatProjectContactListResponse,
    ChatProjectContactResponse,
    ChatProjectStatsResponse,
    ChatWebsiteVisitorListResponse,
    ChatWebsiteVisitorResponse,
    StaffMessageCreate,
    WhatsappBlockCreate,
    WhatsappBlockedNumberResponse,
)
from app.services.chat_conversation_service import (
    add_message,
    close_handoff,
    conversation_channel_totals,
    conversation_list_query,
    export_whatsapp_chats_csv,
    mark_all_conversations_read,
    mark_conversation_read,
    resolve_handoff,
)
from app.services.chat_rate_limit import get_chat_project_stats
from app.utils.auth_utils import get_current_user
from app.utils.tenant_context import get_current_tenant_id

logger = logging.getLogger(__name__)
router = APIRouter()


def _conv_response(conv: ChatConversation, *, is_customer_blocked: bool = False) -> ChatConversationResponse:
    pending = conv.status == "handoff_pending"
    return ChatConversationResponse(
        id=conv.id,
        chat_project_id=conv.chat_project_id,
        channel=conv.channel,
        customer_phone=conv.customer_phone,
        session_id=conv.session_id,
        customer_label=conv.customer_label,
        status=conv.status,
        staff_unread_count=conv.staff_unread_count or 0,
        last_message_at=conv.last_message_at,
        last_message_preview=conv.last_message_preview,
        created_at=conv.created_at,
        pending_handoff=pending,
        is_customer_blocked=is_customer_blocked,
    )


def _get_project(db: Session, tenant_id: UUID, project_id: UUID) -> ChatProject:
    project = (
        db.query(ChatProject)
        .filter(ChatProject.id == project_id, ChatProject.tenant_id == tenant_id)
        .first()
    )
    if not project:
        raise HTTPException(status_code=404, detail="Chat project not found")
    return project


def _enrich_message_products(
    db: Session,
    project: ChatProject,
    channel: str,
    products: list | None,
) -> list | None:
    """Ensure stored message products include checkout_url for staff inbox preview."""
    if not products or not project.use_products_enabled or not project.product_project_id:
        return products
    from app.services.support_chat_service import _attach_checkout_urls

    items = [dict(p) for p in products if isinstance(p, dict)]
    if not items:
        return products
    ch = "embed" if (channel or "").strip().lower() == "embed" else None
    return _attach_checkout_urls(db, project.product_project_id, items, channel=ch)


@router.get("/{project_id}/contacts", response_model=ChatProjectContactListResponse)
def list_whatsapp_contacts(
    project_id: UUID,
    from_date: datetime | None = Query(None, alias="from"),
    to_date: datetime | None = Query(None, alias="to"),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    from app.models.chat_project_contact import ChatProjectContact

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


@router.get("/{project_id}/website-visitors", response_model=ChatWebsiteVisitorListResponse)
def list_website_visitors(
    project_id: UUID,
    from_date: datetime | None = Query(None, alias="from"),
    to_date: datetime | None = Query(None, alias="to"),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    from app.services.chat_contact_service import list_website_visitors as _list_visitors

    _get_project(db, tenant_id, project_id)
    result = _list_visitors(
        db,
        tenant_id,
        project_id,
        from_date=from_date,
        to_date=to_date,
        limit=limit,
        offset=offset,
    )
    return ChatWebsiteVisitorListResponse(**result)


@router.get("/{project_id}/conversations/export/whatsapp")
def export_whatsapp_conversations(
    project_id: UUID,
    handoff_only: bool = Query(False),
    from_date: datetime | None = Query(None, alias="from"),
    to_date: datetime | None = Query(None, alias="to"),
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    _get_project(db, tenant_id, project_id)
    csv_text = export_whatsapp_chats_csv(
        db,
        tenant_id,
        project_id,
        handoff_only=handoff_only,
        from_date=from_date,
        to_date=to_date,
    )
    filename = f"whatsapp-numbers-{project_id}.csv"
    return PlainTextResponse(
        csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{project_id}/conversations", response_model=ChatConversationListResponse)
def list_conversations(
    project_id: UUID,
    status: str | None = Query(None),
    handoff_only: bool = Query(False),
    from_date: datetime | None = Query(None, alias="from"),
    to_date: datetime | None = Query(None, alias="to"),
    customer_phone: str | None = Query(None),
    phone_search: str | None = Query(None),
    session_id: str | None = Query(None),
    conversation_id: UUID | None = Query(None),
    limit: int = Query(200, ge=1, le=500),
    offset: int = Query(0, ge=0),
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    _get_project(db, tenant_id, project_id)
    q = conversation_list_query(
        db,
        tenant_id,
        project_id,
        status=status,
        handoff_only=handoff_only,
        from_date=from_date,
        to_date=to_date,
        customer_phone=customer_phone,
        phone_search=phone_search,
        session_id=session_id,
        conversation_id=conversation_id,
    )
    total = q.count()
    channel_totals = conversation_channel_totals(
        db,
        tenant_id,
        project_id,
        status=status,
        handoff_only=handoff_only,
        from_date=from_date,
        to_date=to_date,
        customer_phone=customer_phone,
        phone_search=phone_search,
        session_id=session_id,
        conversation_id=conversation_id,
    )
    convs = (
        q.order_by(ChatConversation.last_message_at.desc().nullslast(), ChatConversation.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    wa_phones = [c.customer_phone for c in convs if c.channel == "whatsapp" and c.customer_phone]
    blocked = set()
    if wa_phones:
        from app.services.whatsapp_block_service import blocked_phones_for_project, normalize_whatsapp_phone

        blocked = blocked_phones_for_project(db, tenant_id, project_id, wa_phones)

    return ChatConversationListResponse(
        conversations=[
            _conv_response(
                c,
                is_customer_blocked=(
                    c.channel == "whatsapp"
                    and bool(c.customer_phone)
                    and normalize_whatsapp_phone(c.customer_phone) in blocked
                ),
            )
            for c in convs
        ],
        total=total,
        whatsapp_numbers_total=channel_totals["whatsapp_numbers_total"],
        website_visitors_total=channel_totals["website_visitors_total"],
    )


@router.post("/{project_id}/conversations/mark-all-read")
def mark_all_read(
    project_id: UUID,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    _get_project(db, tenant_id, project_id)
    count = mark_all_conversations_read(db, tenant_id, project_id)
    return {"ok": True, "marked_read": count}


@router.get("/{project_id}/conversations/{conversation_id}", response_model=ChatConversationDetailResponse)
def get_conversation(
    project_id: UUID,
    conversation_id: UUID,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    _get_project(db, tenant_id, project_id)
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
    mark_conversation_read(db, conv)
    db.refresh(conv)
    project = _get_project(db, tenant_id, project_id)
    is_blocked = False
    if conv.channel == "whatsapp" and conv.customer_phone:
        from app.services.whatsapp_block_service import is_blocked as phone_is_blocked

        is_blocked = phone_is_blocked(db, tenant_id, project_id, conv.customer_phone)
    messages = (
        db.query(ChatMessage)
        .filter(ChatMessage.conversation_id == conv.id)
        .order_by(ChatMessage.created_at.asc())
        .all()
    )
    msg_responses = []
    for m in messages:
        row = ChatMessageResponse.model_validate(m)
        enriched = _enrich_message_products(db, project, conv.channel, row.products)
        msg_responses.append(row.model_copy(update={"products": enriched}))
    data = _conv_response(conv, is_customer_blocked=is_blocked)
    return ChatConversationDetailResponse(
        **data.model_dump(),
        messages=msg_responses,
    )


@router.post("/{project_id}/conversations/{conversation_id}/messages", response_model=ChatMessageResponse)
async def staff_reply(
    project_id: UUID,
    conversation_id: UUID,
    body: StaffMessageCreate,
    tenant_id: UUID = Depends(get_current_tenant_id),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _get_project(db, tenant_id, project_id)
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

    if conv.channel == "whatsapp" and conv.customer_phone:
        from app.services.whatsapp_block_service import is_blocked as phone_is_blocked

        if phone_is_blocked(db, tenant_id, project_id, conv.customer_phone):
            raise HTTPException(status_code=403, detail="This WhatsApp number is blocked")

    if conv.status == "handoff_pending":
        resolve_handoff(db, conv, user.id)

    msg = add_message(
        db,
        conv,
        sender_type="human",
        body=body.body.strip(),
        sender_user_id=user.id,
    )

    if conv.channel == "whatsapp" and conv.customer_phone:
        project = _get_project(db, tenant_id, project_id)
        if project.whatsapp_phone_number_id and project.whatsapp_access_token_encrypted:
            try:
                from app.models.tenant import Tenant
                from app.services.whatsapp_service import WhatsAppService
                from app.services.store_locale import store_country

                wa = WhatsAppService(
                    phone_number_id=project.whatsapp_phone_number_id,
                    access_token=project.whatsapp_access_token_encrypted,
                    default_country=store_country(
                        db.query(Tenant).filter(Tenant.id == tenant_id).first()
                    ),
                )
                await wa.send_text_message(conv.customer_phone, body.body.strip())
            except Exception as e:
                logger.warning("staff whatsapp reply failed: %s", e)

    try:
        from app.api.ws import notify_chat_message

        await notify_chat_message(
            str(tenant_id),
            {
                "project_id": str(project_id),
                "conversation_id": str(conv.id),
                "message": ChatMessageResponse.model_validate(msg).model_dump(mode="json"),
            },
        )
    except Exception as e:
        logger.warning("ws notify failed: %s", e)

    return ChatMessageResponse.model_validate(msg)


@router.get("/{project_id}/whatsapp/blocked-numbers", response_model=list[WhatsappBlockedNumberResponse])
def list_whatsapp_blocked(
    project_id: UUID,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    _get_project(db, tenant_id, project_id)
    from app.services.whatsapp_block_service import list_blocked

    rows = list_blocked(db, tenant_id, project_id)
    return [WhatsappBlockedNumberResponse.model_validate(r) for r in rows]


@router.post("/{project_id}/whatsapp/blocked-numbers", response_model=WhatsappBlockedNumberResponse)
def block_whatsapp_number(
    project_id: UUID,
    body: WhatsappBlockCreate,
    tenant_id: UUID = Depends(get_current_tenant_id),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _get_project(db, tenant_id, project_id)
    from app.services.whatsapp_block_service import block_number

    try:
        row = block_number(
            db,
            tenant_id,
            project_id,
            body.phone,
            blocked_by=user.id,
            reason=body.reason,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return WhatsappBlockedNumberResponse.model_validate(row)


@router.delete("/{project_id}/whatsapp/blocked-numbers/{phone}")
def unblock_whatsapp_number(
    project_id: UUID,
    phone: str,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    _get_project(db, tenant_id, project_id)
    from app.services.whatsapp_block_service import unblock_number

    if not unblock_number(db, tenant_id, project_id, phone):
        raise HTTPException(status_code=404, detail="Number not blocked")
    return {"status": "unblocked"}


@router.post("/{project_id}/conversations/{conversation_id}/block", response_model=WhatsappBlockedNumberResponse)
def block_conversation_customer(
    project_id: UUID,
    conversation_id: UUID,
    tenant_id: UUID = Depends(get_current_tenant_id),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _get_project(db, tenant_id, project_id)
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

    from app.services.whatsapp_block_service import block_number

    row = block_number(
        db,
        tenant_id,
        project_id,
        conv.customer_phone,
        blocked_by=user.id,
    )
    return WhatsappBlockedNumberResponse.model_validate(row)


@router.post("/{project_id}/conversations/{conversation_id}/unblock")
def unblock_conversation_customer(
    project_id: UUID,
    conversation_id: UUID,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    _get_project(db, tenant_id, project_id)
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

    from app.services.whatsapp_block_service import unblock_number

    if not unblock_number(db, tenant_id, project_id, conv.customer_phone):
        raise HTTPException(status_code=404, detail="Number not blocked")
    return {"status": "unblocked"}


@router.post("/{project_id}/conversations/{conversation_id}/resolve-handoff")
def resolve_handoff_endpoint(
    project_id: UUID,
    conversation_id: UUID,
    tenant_id: UUID = Depends(get_current_tenant_id),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _get_project(db, tenant_id, project_id)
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
    close_handoff(db, conv)
    return {"status": "resolved"}


@router.get("/{project_id}/stats", response_model=ChatProjectStatsResponse)
def project_stats(
    project_id: UUID,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    _get_project(db, tenant_id, project_id)
    redis_stats = get_chat_project_stats(str(project_id))
    total_conversations = (
        db.query(ChatConversation)
        .filter(ChatConversation.tenant_id == tenant_id, ChatConversation.chat_project_id == project_id)
        .count()
    )
    pending_handoffs = (
        db.query(ChatHandoffRequest)
        .filter(
            ChatHandoffRequest.tenant_id == tenant_id,
            ChatHandoffRequest.chat_project_id == project_id,
            ChatHandoffRequest.status == "pending",
        )
        .count()
    )
    from sqlalchemy import func

    staff_unread = (
        db.query(func.coalesce(func.sum(ChatConversation.staff_unread_count), 0))
        .filter(
            ChatConversation.tenant_id == tenant_id,
            ChatConversation.chat_project_id == project_id,
        )
        .scalar()
        or 0
    )
    return ChatProjectStatsResponse(
        **redis_stats,
        total_conversations=total_conversations,
        pending_handoffs=pending_handoffs,
        staff_unread_total=int(staff_unread),
    )
