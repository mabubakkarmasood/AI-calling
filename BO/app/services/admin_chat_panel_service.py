"""Admin Chat Panel - calendar-range usage, cost, and project mirror."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Optional
from uuid import UUID

from sqlalchemy import case, cast, func
from sqlalchemy.orm import Session
from sqlalchemy.types import Date

from app.models.chat_conversation import ChatConversation, ChatHandoffRequest, ChatMessage
from app.models.chat_project import ChatProject
from app.models.chat_token_addon_purchase import ChatTokenAddonPurchase
from app.models.chat_token_usage_log import ChatTokenUsageLog
from app.models.document import Document
from app.models.tenant import Tenant
from app.models.tenant_chat_token_pool import TenantChatTokenPool
from app.models.user import User
from app.models.whatsapp_blocked_number import WhatsappBlockedNumber
from app.services.chat_token_service import ChatTokenService
from app.services.chat_rate_limit import get_chat_project_stats
from app.utils.provider_pricing import load_provider_pricing


def parse_date_range(
    *,
    from_date: Optional[str] = None,
    to_date: Optional[str] = None,
) -> tuple[datetime, datetime]:
    """Parse YYYY-MM-DD calendar range. Defaults to last 30 days through today."""
    now = datetime.utcnow()
    end_of_today = now.replace(hour=23, minute=59, second=59, microsecond=999999)

    if from_date and to_date:
        try:
            since = datetime.strptime(from_date[:10], "%Y-%m-%d")
            until = datetime.strptime(to_date[:10], "%Y-%m-%d").replace(
                hour=23, minute=59, second=59, microsecond=999999
            )
        except ValueError:
            since = now - timedelta(days=30)
            until = end_of_today
        if until < since:
            until = end_of_today
        return since, until

    since = (now - timedelta(days=30)).replace(hour=0, minute=0, second=0, microsecond=0)
    return since, end_of_today


def estimate_openai_cost_usd(
    db: Session,
    *,
    input_tokens: int,
    output_tokens: int,
    cache_tokens: int,
) -> float:
    cfg = load_provider_pricing(db).openai
    per_token = cfg.wholesale_usd_per_token()
    billed = int(input_tokens or 0) + int(output_tokens or 0) + int(cache_tokens or 0)
    return round(billed * per_token, 4)


def _empty_usage_bucket() -> dict[str, Any]:
    return {
        "input_tokens": 0,
        "output_tokens": 0,
        "cache_tokens": 0,
        "total_tokens": 0,
        "message_count": 0,
        "cost_usd": 0.0,
    }


def _rows_to_bucket(db: Session, rows: list[ChatTokenUsageLog]) -> dict[str, Any]:
    bucket = _empty_usage_bucket()
    for row in rows:
        bucket["input_tokens"] += int(row.input_tokens or 0)
        bucket["output_tokens"] += int(row.output_tokens or 0)
        bucket["cache_tokens"] += int(row.cache_tokens or 0)
        bucket["total_tokens"] += int(row.total_tokens or 0)
        bucket["message_count"] += 1
    bucket["cost_usd"] = estimate_openai_cost_usd(
        db,
        input_tokens=bucket["input_tokens"],
        output_tokens=bucket["output_tokens"],
        cache_tokens=bucket["cache_tokens"],
    )
    return bucket


def aggregate_usage(
    db: Session,
    since: datetime,
    until: datetime,
    *,
    tenant_id: Optional[UUID] = None,
    project_id: Optional[UUID] = None,
) -> dict[str, Any]:
    q = db.query(ChatTokenUsageLog).filter(
        ChatTokenUsageLog.created_at >= since,
        ChatTokenUsageLog.created_at <= until,
    )
    if tenant_id:
        q = q.filter(ChatTokenUsageLog.tenant_id == tenant_id)
    if project_id:
        q = q.filter(ChatTokenUsageLog.chat_project_id == project_id)

    rows = q.all()
    subscription_rows = [r for r in rows if (r.source or "subscription") != "addon"]
    addon_rows = [r for r in rows if (r.source or "subscription") == "addon"]

    subscription = _rows_to_bucket(db, subscription_rows)
    addon = _rows_to_bucket(db, addon_rows)
    total = _rows_to_bucket(db, rows)

    return {
        "subscription": subscription,
        "addon": addon,
        "total": total,
        "subscription_tokens": subscription["total_tokens"],
        "addon_tokens": addon["total_tokens"],
        "total_tokens": total["total_tokens"],
        "cost_usd": total["cost_usd"],
        "subscription_cost_usd": subscription["cost_usd"],
        "addon_cost_usd": addon["cost_usd"],
        "message_count": total["message_count"],
    }


def get_daily_usage_series(
    db: Session,
    since: datetime,
    until: datetime,
    *,
    tenant_id: Optional[UUID] = None,
    project_id: Optional[UUID] = None,
) -> list[dict[str, Any]]:
    q = db.query(
        cast(ChatTokenUsageLog.created_at, Date).label("day"),
        func.sum(ChatTokenUsageLog.total_tokens).label("total_tokens"),
        func.sum(
            case((ChatTokenUsageLog.source == "addon", ChatTokenUsageLog.total_tokens), else_=0)
        ).label("addon_tokens"),
        func.sum(ChatTokenUsageLog.input_tokens).label("input_tokens"),
        func.sum(ChatTokenUsageLog.output_tokens).label("output_tokens"),
        func.sum(ChatTokenUsageLog.cache_tokens).label("cache_tokens"),
    ).filter(
        ChatTokenUsageLog.created_at >= since,
        ChatTokenUsageLog.created_at <= until,
    )
    if tenant_id:
        q = q.filter(ChatTokenUsageLog.tenant_id == tenant_id)
    if project_id:
        q = q.filter(ChatTokenUsageLog.chat_project_id == project_id)

    rows = q.group_by(cast(ChatTokenUsageLog.created_at, Date)).order_by("day").all()
    out: list[dict[str, Any]] = []
    for row in rows:
        day = row.day
        day_str = day.isoformat() if hasattr(day, "isoformat") else str(day)
        input_t = int(row.input_tokens or 0)
        output_t = int(row.output_tokens or 0)
        cache_t = int(row.cache_tokens or 0)
        total = int(row.total_tokens or 0)
        addon = int(row.addon_tokens or 0)
        out.append(
            {
                "date": day_str,
                "total_tokens": total,
                "subscription_tokens": total - addon,
                "addon_tokens": addon,
                "cost_usd": estimate_openai_cost_usd(
                    db, input_tokens=input_t, output_tokens=output_t, cache_tokens=cache_t
                ),
            }
        )
    return out


def get_usage_summary_table(usage: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "label": "Subscription",
            "tokens": usage["subscription"]["total_tokens"],
            "cost_usd": usage["subscription"]["cost_usd"],
        },
        {
            "label": "Addon",
            "tokens": usage["addon"]["total_tokens"],
            "cost_usd": usage["addon"]["cost_usd"],
        },
        {
            "label": "Total",
            "tokens": usage["total"]["total_tokens"],
            "cost_usd": usage["total"]["cost_usd"],
        },
    ]


def get_platform_overview(db: Session, since: datetime, until: datetime) -> dict[str, Any]:
    usage = aggregate_usage(db, since, until)
    addon_balance_total = (
        db.query(func.coalesce(func.sum(TenantChatTokenPool.addon_balance), 0)).scalar() or 0
    )
    addon_purchases_count = (
        db.query(func.count(ChatTokenAddonPurchase.id))
        .filter(
            ChatTokenAddonPurchase.created_at >= since,
            ChatTokenAddonPurchase.created_at <= until,
        )
        .scalar()
        or 0
    )
    addon_purchases_revenue_cents = (
        db.query(func.coalesce(func.sum(ChatTokenAddonPurchase.amount_cents), 0))
        .filter(
            ChatTokenAddonPurchase.created_at >= since,
            ChatTokenAddonPurchase.created_at <= until,
        )
        .scalar()
        or 0
    )

    return {
        "from_date": since.strftime("%Y-%m-%d"),
        "to_date": until.strftime("%Y-%m-%d"),
        "since": since.isoformat(),
        "until": until.isoformat(),
        "usage": usage,
        "summary_table": get_usage_summary_table(usage),
        "daily": get_daily_usage_series(db, since, until),
        "addon_balance_total": int(addon_balance_total),
        "addon_purchases_count": int(addon_purchases_count),
        "addon_purchases_revenue_usd": round(int(addon_purchases_revenue_cents) / 100.0, 2),
        "tenant_count": db.query(func.count(Tenant.id)).scalar() or 0,
        "chat_project_count": db.query(func.count(ChatProject.id)).scalar() or 0,
    }


def get_clients_table(db: Session, since: datetime, until: datetime) -> list[dict[str, Any]]:
    del since, until  # clients list is not filtered by usage - project count only
    project_counts = dict(
        db.query(ChatProject.tenant_id, func.count(ChatProject.id))
        .group_by(ChatProject.tenant_id)
        .all()
    )
    tenants = db.query(Tenant).order_by(Tenant.name.asc()).all()
    return [
        {
            "tenant_id": str(t.id),
            "tenant_name": t.name,
            "is_active": bool(t.is_active),
            "chat_project_count": int(project_counts.get(t.id, 0)),
        }
        for t in tenants
    ]


def _doc_count(db: Session, tenant_id: UUID, project_id: UUID) -> int:
    return (
        db.query(func.count(Document.id))
        .filter(
            Document.tenant_id == tenant_id,
            Document.chat_project_id == project_id,
            Document.knowledge_base_type == "chat_support",
        )
        .scalar()
        or 0
    )


def _project_card(
    db: Session,
    project: ChatProject,
    since: datetime,
    until: datetime,
) -> dict[str, Any]:
    usage = aggregate_usage(db, since, until, tenant_id=project.tenant_id, project_id=project.id)
    unread = (
        db.query(func.coalesce(func.sum(ChatConversation.staff_unread_count), 0))
        .filter(
            ChatConversation.tenant_id == project.tenant_id,
            ChatConversation.chat_project_id == project.id,
        )
        .scalar()
        or 0
    )
    pending_handoffs = (
        db.query(func.count(ChatHandoffRequest.id))
        .filter(
            ChatHandoffRequest.tenant_id == project.tenant_id,
            ChatHandoffRequest.chat_project_id == project.id,
            ChatHandoffRequest.status == "pending",
        )
        .scalar()
        or 0
    )
    manually_stopped = project.embed_enabled is False
    token_stopped = ChatTokenService.project_is_stopped(project)
    chat_running = not manually_stopped and not token_stopped

    return {
        "project_id": str(project.id),
        "company_name": project.company_name,
        "company_description": project.company_description,
        "agent_name": project.agent_name,
        "company_domain": project.company_domain,
        "status": project.status,
        "embed_enabled": bool(project.embed_enabled),
        "whatsapp_enabled": bool(project.whatsapp_enabled),
        "whatsapp_configured": bool(
            project.whatsapp_phone_number_id and project.whatsapp_access_token_encrypted
        ),
        "tokens_allocated": int(project.tokens_allocated or 0),
        "tokens_used": int(project.tokens_used or 0),
        "tokens_from_addon": int(project.tokens_from_addon or 0),
        "tokens_remaining": ChatTokenService.project_remaining(project),
        "is_token_stopped": token_stopped,
        "manually_stopped": manually_stopped,
        "chat_running": chat_running,
        "document_count": _doc_count(db, project.tenant_id, project.id),
        "staff_unread_count": int(unread),
        "pending_handoffs": int(pending_handoffs),
        "created_at": project.created_at.isoformat() if project.created_at else None,
        "usage_range": usage,
        "tokens_range": usage["total_tokens"],
        "subscription_tokens_range": usage["subscription_tokens"],
        "addon_tokens_range": usage["addon_tokens"],
        "cost_usd_range": usage["cost_usd"],
    }


def get_client_detail(
    db: Session,
    tenant_id: UUID,
    since: datetime,
    until: datetime,
) -> dict[str, Any]:
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        return {}

    usage = aggregate_usage(db, since, until, tenant_id=tenant_id)
    svc = ChatTokenService(db)
    summary = svc.get_summary(tenant_id)
    pool = db.query(TenantChatTokenPool).filter(TenantChatTokenPool.tenant_id == tenant_id).first()
    admin_user = db.query(User).filter(User.tenant_id == tenant_id, User.role == "admin").first()

    projects = (
        db.query(ChatProject)
        .filter(ChatProject.tenant_id == tenant_id)
        .order_by(ChatProject.company_name.asc())
        .all()
    )

    purchases = (
        db.query(ChatTokenAddonPurchase)
        .filter(
            ChatTokenAddonPurchase.tenant_id == tenant_id,
            ChatTokenAddonPurchase.created_at >= since,
            ChatTokenAddonPurchase.created_at <= until,
        )
        .order_by(ChatTokenAddonPurchase.created_at.desc())
        .limit(50)
        .all()
    )

    return {
        "tenant_id": str(tenant.id),
        "tenant_name": tenant.name,
        "is_active": bool(tenant.is_active),
        "contact_email": admin_user.email if admin_user else None,
        "from_date": since.strftime("%Y-%m-%d"),
        "to_date": until.strftime("%Y-%m-%d"),
        "since": since.isoformat(),
        "until": until.isoformat(),
        "usage": usage,
        "summary_table": get_usage_summary_table(usage),
        "daily": get_daily_usage_series(db, since, until, tenant_id=tenant_id),
        "token_pool": {
            "subscription_limit": summary.subscription_limit,
            "subscription_used": summary.subscription_used,
            "subscription_remaining": summary.subscription_remaining,
            "addon_balance": summary.addon_balance,
            "addon_pool_locked": bool(getattr(pool, "addon_pool_locked", False) if pool else False),
            "total_available": summary.total_available,
            "total_allocated": summary.total_allocated,
            "total_used": summary.total_used,
            "unallocated": summary.unallocated,
        },
        "projects": [_project_card(db, p, since, until) for p in projects],
        "addon_purchases": [
            {
                "id": str(p.id),
                "addon_slug": p.addon_slug,
                "token_amount": p.token_amount,
                "amount_cents": p.amount_cents,
                "created_at": p.created_at.isoformat() if p.created_at else None,
            }
            for p in purchases
        ],
        "reallocations": svc.list_reallocations(tenant_id, limit=30),
    }


def get_project_detail(
    db: Session,
    tenant_id: UUID,
    project_id: UUID,
    since: datetime,
    until: datetime,
) -> dict[str, Any]:
    project = (
        db.query(ChatProject)
        .filter(ChatProject.id == project_id, ChatProject.tenant_id == tenant_id)
        .first()
    )
    if not project:
        return {}

    usage = aggregate_usage(db, since, until, tenant_id=tenant_id, project_id=project_id)
    conv_q = db.query(ChatConversation).filter(
        ChatConversation.tenant_id == tenant_id,
        ChatConversation.chat_project_id == project_id,
    )
    conversations_total = conv_q.count()
    conversations_in_range = conv_q.filter(
        ChatConversation.created_at >= since,
        ChatConversation.created_at <= until,
    ).count()
    whatsapp_conversations = conv_q.filter(ChatConversation.channel == "whatsapp").count()
    website_conversations = conversations_total - whatsapp_conversations
    blocked_count = (
        db.query(func.count(WhatsappBlockedNumber.id))
        .filter(
            WhatsappBlockedNumber.tenant_id == tenant_id,
            WhatsappBlockedNumber.chat_project_id == project_id,
        )
        .scalar()
        or 0
    )

    card = _project_card(db, project, since, until)

    return {
        "from_date": since.strftime("%Y-%m-%d"),
        "to_date": until.strftime("%Y-%m-%d"),
        "project": card,
        "usage": usage,
        "summary_table": get_usage_summary_table(usage),
        "daily": get_daily_usage_series(db, since, until, tenant_id=tenant_id, project_id=project_id),
        "support": {
            "company_name": project.company_name,
            "company_description": project.company_description,
            "agent_name": project.agent_name,
            "company_domain": project.company_domain,
            "agent_system_prompt": project.agent_system_prompt,
            "embed_enabled": bool(project.embed_enabled),
            "embed_color": project.embed_color,
            "embed_template": project.embed_template,
            "embed_avatar": project.embed_avatar,
            "use_products_enabled": bool(project.use_products_enabled),
            "product_project_id": str(project.product_project_id) if project.product_project_id else None,
        },
        "records": {
            "conversations_total": conversations_total,
            "conversations_in_range": conversations_in_range,
            "whatsapp_conversations": whatsapp_conversations,
            "website_conversations": website_conversations,
            "pending_handoffs": card["pending_handoffs"],
            "staff_unread_count": card["staff_unread_count"],
        },
        "knowledge_base": {
            "document_count": card["document_count"],
            "knowledge_base_type": "chat_support",
        },
        "whatsapp": {
            "whatsapp_enabled": bool(project.whatsapp_enabled),
            "whatsapp_configured": card["whatsapp_configured"],
            "phone_number_id": project.whatsapp_phone_number_id,
            "blocked_numbers_count": int(blocked_count),
        },
        "embed_color": project.embed_color or "#6366f1",
    }


def list_project_conversations(
    db: Session,
    tenant_id: UUID,
    project_id: UUID,
    *,
    handoff_only: bool = False,
    from_date: datetime | None = None,
    to_date: datetime | None = None,
    customer_phone: str | None = None,
    session_id: str | None = None,
    conversation_id: UUID | None = None,
    limit: int = 200,
    offset: int = 0,
) -> dict[str, Any]:
    from app.api.chat_conversations import _conv_response, _get_project
    from app.services.chat_conversation_service import conversation_channel_totals, conversation_list_query
    from app.services.whatsapp_block_service import blocked_phones_for_project, normalize_whatsapp_phone

    _get_project(db, tenant_id, project_id)
    q = conversation_list_query(
        db,
        tenant_id,
        project_id,
        handoff_only=handoff_only,
        from_date=from_date,
        to_date=to_date,
        customer_phone=customer_phone,
        session_id=session_id,
        conversation_id=conversation_id,
    )
    total = q.count()
    channel_totals = conversation_channel_totals(
        db,
        tenant_id,
        project_id,
        handoff_only=handoff_only,
        from_date=from_date,
        to_date=to_date,
        customer_phone=customer_phone,
        session_id=session_id,
        conversation_id=conversation_id,
    )
    convs = (
        q.order_by(ChatConversation.last_message_at.desc().nullslast(), ChatConversation.created_at.desc())
        .offset(max(0, offset))
        .limit(min(max(1, limit), 500))
        .all()
    )
    wa_phones = [c.customer_phone for c in convs if c.channel == "whatsapp" and c.customer_phone]
    blocked = blocked_phones_for_project(db, tenant_id, project_id, wa_phones) if wa_phones else set()

    return {
        "conversations": [
            _conv_response(
                c,
                is_customer_blocked=(
                    c.channel == "whatsapp"
                    and bool(c.customer_phone)
                    and normalize_whatsapp_phone(c.customer_phone) in blocked
                ),
            ).model_dump(mode="json")
            for c in convs
        ],
        "total": total,
        "whatsapp_numbers_total": channel_totals["whatsapp_numbers_total"],
        "website_visitors_total": channel_totals["website_visitors_total"],
    }


def get_project_conversation_detail(
    db: Session,
    tenant_id: UUID,
    project_id: UUID,
    conversation_id: UUID,
) -> dict[str, Any]:
    from app.api.chat_conversations import _conv_response, _enrich_message_products, _get_project
    from app.schemas.chat_conversation import ChatMessageResponse
    from app.services.whatsapp_block_service import is_blocked as phone_is_blocked

    project = _get_project(db, tenant_id, project_id)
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
        return {}

    is_blocked = False
    if conv.channel == "whatsapp" and conv.customer_phone:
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
        msg_responses.append(row.model_copy(update={"products": enriched}).model_dump(mode="json"))

    data = _conv_response(conv, is_customer_blocked=is_blocked)
    return {**data.model_dump(mode="json"), "messages": msg_responses}


def get_project_stats(db: Session, tenant_id: UUID, project_id: UUID) -> dict[str, Any]:
    from app.api.chat_conversations import _get_project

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
    staff_unread = (
        db.query(func.coalesce(func.sum(ChatConversation.staff_unread_count), 0))
        .filter(
            ChatConversation.tenant_id == tenant_id,
            ChatConversation.chat_project_id == project_id,
        )
        .scalar()
        or 0
    )
    return {
        **redis_stats,
        "total_conversations": total_conversations,
        "pending_handoffs": pending_handoffs,
        "staff_unread_total": int(staff_unread),
    }
