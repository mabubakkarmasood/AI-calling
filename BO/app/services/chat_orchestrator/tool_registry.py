"""MCP-compatible tool registry with invocation audit (Phase 2)."""
from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable

from sqlalchemy.orm import Session

from app.models.tool_invocation_log import ToolInvocationLog

logger = logging.getLogger(__name__)

MCP_TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "name": "kb_search",
        "description": "Search tenant/project knowledge base (policies, FAQ, support docs).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query"},
                "tenant_id": {"type": "string", "format": "uuid"},
                "chat_project_id": {"type": "string", "format": "uuid"},
            },
            "required": ["query", "tenant_id", "chat_project_id"],
        },
    },
    {
        "name": "faq_lookup",
        "description": "Lookup pre-generated FAQ cache for a chat project.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "tenant_id": {"type": "string", "format": "uuid"},
                "chat_project_id": {"type": "string", "format": "uuid"},
            },
            "required": ["query", "tenant_id", "chat_project_id"],
        },
    },
    {
        "name": "client_config",
        "description": "Brand name, locale, and project settings for replies.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tenant_id": {"type": "string", "format": "uuid"},
                "chat_project_id": {"type": "string", "format": "uuid"},
            },
            "required": ["tenant_id", "chat_project_id"],
        },
    },
    {
        "name": "handoff",
        "description": "Request human agent handoff for a conversation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "conversation_id": {"type": "string", "format": "uuid"},
                "trigger_message": {"type": "string"},
            },
            "required": ["conversation_id"],
        },
    },
    {
        "name": "catalog_search",
        "description": "Search product catalog (read-only; uses existing search pipeline).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "tenant_id": {"type": "string", "format": "uuid"},
                "chat_project_id": {"type": "string", "format": "uuid"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 10},
            },
            "required": ["query", "tenant_id", "chat_project_id"],
        },
    },
    {
        "name": "crm_lookup",
        "description": "Look up a lead by phone or id for voice/outbound agents.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tenant_id": {"type": "string", "format": "uuid"},
                "phone": {"type": "string"},
                "lead_id": {"type": "string", "format": "uuid"},
            },
            "required": ["tenant_id"],
        },
    },
    {
        "name": "lead_update",
        "description": "Update lead status, notes, or interest level after a call.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tenant_id": {"type": "string", "format": "uuid"},
                "lead_id": {"type": "string", "format": "uuid"},
                "status": {"type": "string"},
                "notes": {"type": "string"},
                "interest_level": {"type": "string"},
            },
            "required": ["tenant_id", "lead_id"],
        },
    },
    {
        "name": "call_script",
        "description": "Return voice agent style instructions and talk track for a preset.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "preset_id": {"type": "string"},
                "tenant_id": {"type": "string", "format": "uuid"},
            },
            "required": ["preset_id", "tenant_id"],
        },
    },
    {
        "name": "escalate_to_agent",
        "description": "Escalate conversation from shop agent to support specialist.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "conversation_id": {"type": "string", "format": "uuid"},
                "tenant_id": {"type": "string", "format": "uuid"},
                "chat_project_id": {"type": "string", "format": "uuid"},
                "from_preset_id": {"type": "string"},
                "to_preset_id": {"type": "string"},
                "trigger_message": {"type": "string"},
            },
            "required": ["conversation_id", "tenant_id", "chat_project_id"],
        },
    },
]


@dataclass
class ToolContext:
    tenant_id: uuid.UUID
    chat_project_id: uuid.UUID | None = None
    conversation_id: uuid.UUID | None = None
    agent_preset_id: str | None = None
    allowed_tools: set[str] = field(default_factory=set)
    source: str = "internal"


def list_tool_schemas() -> list[dict[str, Any]]:
    return list(MCP_TOOL_SCHEMAS)


def _summarize(value: Any, max_len: int = 200) -> str:
    text = str(value) if value is not None else ""
    text = text.replace("\n", " ").strip()
    return text[:max_len] + ("..." if len(text) > max_len else "")


def _audit_log(
    db: Session,
    ctx: ToolContext,
    *,
    tool_name: str,
    success: bool,
    latency_ms: int,
    request_summary: str,
    response_summary: str,
    error_message: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> None:
    try:
        db.add(
            ToolInvocationLog(
                id=uuid.uuid4(),
                tenant_id=ctx.tenant_id,
                chat_project_id=ctx.chat_project_id,
                conversation_id=ctx.conversation_id,
                agent_preset_id=ctx.agent_preset_id,
                tool_name=tool_name,
                source=ctx.source,
                success=success,
                latency_ms=latency_ms,
                error_message=error_message,
                request_summary=request_summary,
                response_summary=response_summary,
                metadata_json=metadata,
            )
        )
        db.commit()
    except Exception:
        logger.debug("tool invocation audit failed", exc_info=True)
        db.rollback()


def invoke_tool(
    db: Session,
    tool_name: str,
    arguments: dict[str, Any],
    ctx: ToolContext,
) -> Any:
    """Invoke a registered tool with entitlement check + audit."""
    name = (tool_name or "").strip()
    if ctx.allowed_tools and name not in ctx.allowed_tools:
        raise PermissionError(f"Tool not allowed: {name}")

    handlers: dict[str, Callable[..., Any]] = {
        "kb_search": lambda: _run_kb_search(db, arguments, ctx),
        "faq_lookup": lambda: _run_faq_lookup(db, arguments, ctx),
        "client_config": lambda: _run_client_config(db, arguments, ctx),
        "handoff": lambda: _run_handoff(db, arguments, ctx),
        "catalog_search": lambda: _run_catalog_search(db, arguments, ctx),
        "crm_lookup": lambda: _run_crm_lookup(db, arguments, ctx),
        "lead_update": lambda: _run_lead_update(db, arguments, ctx),
        "call_script": lambda: _run_call_script(db, arguments, ctx),
        "escalate_to_agent": lambda: _run_escalate_to_agent(db, arguments, ctx),
    }
    if name not in handlers:
        raise ValueError(f"Unknown tool: {name}")

    start = time.perf_counter()
    success = True
    error_message: str | None = None
    result: Any = None
    try:
        result = handlers[name]()
    except Exception as exc:
        success = False
        error_message = str(exc)[:500]
        raise
    finally:
        latency_ms = int((time.perf_counter() - start) * 1000)
        _audit_log(
            db,
            ctx,
            tool_name=name,
            success=success,
            latency_ms=latency_ms,
            request_summary=_summarize(arguments),
            response_summary=_summarize(result) if success else "",
            error_message=error_message,
        )
    return result


def _load_tenant_project(db: Session, tenant_id: uuid.UUID, chat_project_id: uuid.UUID):
    from app.models.chat_project import ChatProject
    from app.models.tenant import Tenant

    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    project = db.query(ChatProject).filter(ChatProject.id == chat_project_id).first()
    if not tenant or not project or project.tenant_id != tenant.id:
        raise ValueError("Invalid tenant_id or chat_project_id")
    return tenant, project


def _run_kb_search(db: Session, arguments: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    from app.services.chat_orchestrator.tools import kb_search

    tenant_id = uuid.UUID(str(arguments["tenant_id"]))
    project_id = uuid.UUID(str(arguments["chat_project_id"]))
    if tenant_id != ctx.tenant_id:
        raise PermissionError("tenant_id mismatch")
    if ctx.chat_project_id and project_id != ctx.chat_project_id:
        raise PermissionError("chat_project_id mismatch")
    tenant, project = _load_tenant_project(db, tenant_id, project_id)
    text = kb_search(db, tenant, project, str(arguments.get("query") or ""))
    return {"content": text, "length": len(text or "")}


def _run_faq_lookup(db: Session, arguments: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    from app.services.chat_orchestrator.tools import faq_lookup

    tenant_id = uuid.UUID(str(arguments["tenant_id"]))
    project_id = uuid.UUID(str(arguments["chat_project_id"]))
    if tenant_id != ctx.tenant_id:
        raise PermissionError("tenant_id mismatch")
    answer = faq_lookup(db, tenant_id, project_id, str(arguments.get("query") or ""))
    return {"answer": answer, "hit": answer is not None}


def _run_client_config(db: Session, arguments: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    tenant_id = uuid.UUID(str(arguments["tenant_id"]))
    project_id = uuid.UUID(str(arguments["chat_project_id"]))
    tenant, project = _load_tenant_project(db, tenant_id, project_id)
    if tenant_id != ctx.tenant_id:
        raise PermissionError("tenant_id mismatch")
    return {
        "company_name": project.company_name,
        "agent_name": project.agent_name,
        "use_products_enabled": project.use_products_enabled,
        "product_project_id": str(project.product_project_id) if project.product_project_id else None,
        "store_language": getattr(tenant, "store_language", None),
        "store_currency": getattr(tenant, "store_currency", None),
    }


def _run_handoff(db: Session, arguments: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    from app.models.chat_conversation import ChatConversation
    from app.models.chat_project import ChatProject

    conv_id = uuid.UUID(str(arguments["conversation_id"]))
    conv = db.query(ChatConversation).filter(ChatConversation.id == conv_id).first()
    if not conv or conv.tenant_id != ctx.tenant_id:
        raise ValueError("Conversation not found")

    project_id = ctx.chat_project_id or conv.chat_project_id
    project = (
        db.query(ChatProject).filter(ChatProject.id == project_id, ChatProject.tenant_id == ctx.tenant_id).first()
        if project_id
        else None
    )
    trigger = str(arguments.get("trigger_message") or "")
    try:
        from app.services.chat_live_agent_service import begin_live_agent_contact_flow, live_agent_available

        queue_on = bool(project and live_agent_available(project))
        begin_live_agent_contact_flow(
            db,
            conv,
            trigger_message=trigger,
            channel=conv.channel or "embed",
            queue_available=queue_on,
        )
    except ImportError:
        from app.services.chat_conversation_service import request_handoff

        request_handoff(db, conv, trigger or "Live agent")
        return {
            "status": "handoff_pending",
            "conversation_id": str(conv_id),
            "customer_message": "A team member will join this chat shortly. Please stay on this page.",
        }
    channel = (conv.channel or "embed").strip().lower()
    if channel == "whatsapp":
        customer_message = (
            "Ask the customer to reply in chat with their email address and phone number "
            "(both required) before handoff completes."
        )
    else:
        customer_message = (
            "Ask the customer to submit their email and phone in the live agent contact form "
            "(both fields are required) before handoff completes."
        )
    return {
        "status": "live_agent_contact_pending",
        "conversation_id": str(conv_id),
        "customer_message": customer_message,
    }


def _run_catalog_search(db: Session, arguments: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    from app.services.support_chat_service import QueryAnalysis, search_catalog_products

    tenant_id = uuid.UUID(str(arguments["tenant_id"]))
    project_id = uuid.UUID(str(arguments["chat_project_id"]))
    tenant, project = _load_tenant_project(db, tenant_id, project_id)
    if tenant_id != ctx.tenant_id:
        raise PermissionError("tenant_id mismatch")
    if not project.use_products_enabled or not project.product_project_id:
        return {"products": [], "count": 0}
    query = str(arguments.get("query") or "")
    limit = min(int(arguments.get("limit") or 5), 10)
    analysis = QueryAnalysis(search_catalog=True, product_search_terms=[query])
    products = search_catalog_products(
        db,
        project.product_project_id,
        query,
        limit=limit,
        analysis=analysis,
    )
    slim = [
        {
            "id": str(p.get("id")),
            "name": p.get("name"),
            "price": p.get("price"),
            "currency": p.get("currency"),
        }
        for p in products
    ]
    return {"products": slim, "count": len(slim)}


def _run_crm_lookup(db: Session, arguments: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    from app.models.lead import Lead

    tenant_id = uuid.UUID(str(arguments["tenant_id"]))
    if tenant_id != ctx.tenant_id:
        raise PermissionError("tenant_id mismatch")
    q = db.query(Lead).filter(Lead.tenant_id == tenant_id)
    lead_id = arguments.get("lead_id")
    phone = (arguments.get("phone") or "").strip()
    if lead_id:
        q = q.filter(Lead.id == uuid.UUID(str(lead_id)))
    elif phone:
        q = q.filter(Lead.phone == phone)
    else:
        raise ValueError("phone or lead_id required")
    lead = q.first()
    if not lead:
        return {"found": False}
    return {
        "found": True,
        "lead": {
            "id": str(lead.id),
            "name": lead.name,
            "phone": lead.phone,
            "email": lead.email,
            "company": lead.company,
            "status": lead.status,
            "notes": lead.notes,
        },
    }


def _run_lead_update(db: Session, arguments: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    from app.models.lead import Lead

    tenant_id = uuid.UUID(str(arguments["tenant_id"]))
    lead_id = uuid.UUID(str(arguments["lead_id"]))
    if tenant_id != ctx.tenant_id:
        raise PermissionError("tenant_id mismatch")
    lead = db.query(Lead).filter(Lead.id == lead_id, Lead.tenant_id == tenant_id).first()
    if not lead:
        raise ValueError("Lead not found")
    if arguments.get("status"):
        lead.status = str(arguments["status"])[:50]
    if arguments.get("notes"):
        lead.notes = str(arguments["notes"])[:5000]
    if arguments.get("interest_level"):
        pass  # stored on call record in realtime bridge; optional future field
    db.add(lead)
    db.commit()
    return {"updated": True, "lead_id": str(lead.id), "status": lead.status}


def _run_call_script(db: Session, arguments: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    from app.agent_voices import get_preset, get_default_preset

    tenant_id = uuid.UUID(str(arguments["tenant_id"]))
    if tenant_id != ctx.tenant_id:
        raise PermissionError("tenant_id mismatch")
    preset_id = str(arguments.get("preset_id") or ctx.agent_preset_id or "")
    preset = get_preset(preset_id) or get_default_preset()
    return {
        "preset_id": preset["id"],
        "name": preset["name"],
        "voice": preset["voice"],
        "style_instructions": preset.get("style_instructions", "").strip(),
    }


def _run_escalate_to_agent(db: Session, arguments: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
    import uuid as _uuid

    from app.models.agent_escalation_log import AgentEscalationLog

    tenant_id = _uuid.UUID(str(arguments["tenant_id"]))
    if tenant_id != ctx.tenant_id:
        raise PermissionError("tenant_id mismatch")
    conv_id = _uuid.UUID(str(arguments["conversation_id"]))
    project_id = _uuid.UUID(str(arguments["chat_project_id"]))
    from_preset = str(arguments.get("from_preset_id") or ctx.agent_preset_id or "ecommerce_order_taker")
    to_preset = str(arguments.get("to_preset_id") or "customer_support")
    trigger = str(arguments.get("trigger_message") or "")

    db.add(
        AgentEscalationLog(
            id=_uuid.uuid4(),
            tenant_id=tenant_id,
            chat_project_id=project_id,
            conversation_id=conv_id,
            channel="embed",
            from_agent_preset_id=from_preset,
            to_agent_preset_id=to_preset,
            trigger_message=trigger[:500],
            reason="tool_escalate_to_agent",
        )
    )
    db.commit()
    return {
        "status": "escalated",
        "from_agent": from_preset,
        "to_agent": to_preset,
        "conversation_id": str(conv_id),
    }
