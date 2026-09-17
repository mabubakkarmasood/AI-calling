"""Admin API — orchestrator routing logs, tool logs, agent profiles."""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.admin_user import AdminUser
from app.models.chat_project import ChatProject
from app.services.agent_profile_service import list_profiles_for_project, profile_to_dict, seed_platform_agent_templates
from app.services.agent_analytics_service import agent_usage_summary, intent_distribution
from app.services.agent_escalation_service import list_escalation_logs
from app.services.chat_orchestrator.routing_log_service import list_routing_logs, list_tool_invocation_logs
from app.utils.admin_auth import require_permission

router = APIRouter()


@router.post("/agent-profiles/seed")
def seed_agent_templates(
    admin: AdminUser = Depends(require_permission("ai")),
    db: Session = Depends(get_db),
):
    count = seed_platform_agent_templates(db)
    return {"created": count}


@router.get("/chat-projects/{project_id}/agent-profiles")
def get_project_agent_profiles(
    project_id: UUID,
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    project = db.query(ChatProject).filter(ChatProject.id == project_id).first()
    if not project:
        return {"profiles": []}
    rows = list_profiles_for_project(db, project)
    return {"profiles": [profile_to_dict(r) for r in rows]}


@router.get("/voice-routing-logs")
def voice_routing_logs(
    tenant_id: UUID | None = None,
    call_id: UUID | None = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    from app.models.voice_routing_log import VoiceRoutingLog

    q = db.query(VoiceRoutingLog).order_by(VoiceRoutingLog.created_at.desc())
    if call_id:
        q = q.filter(VoiceRoutingLog.call_id == call_id)
    elif tenant_id:
        q = q.filter(VoiceRoutingLog.tenant_id == tenant_id)
    rows = q.offset(offset).limit(limit).all()
    return {
        "logs": [
            {
                "id": str(r.id),
                "tenant_id": str(r.tenant_id),
                "call_id": str(r.call_id) if r.call_id else None,
                "campaign_id": str(r.campaign_id) if r.campaign_id else None,
                "channel": r.channel,
                "call_type": r.call_type,
                "agent_preset_id": r.agent_preset_id,
                "reason": r.reason,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]
    }


@router.get("/routing-logs")
def routing_logs(
    chat_project_id: UUID | None = None,
    tenant_id: UUID | None = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    return {
        "logs": list_routing_logs(
            db,
            chat_project_id=chat_project_id,
            tenant_id=tenant_id,
            limit=limit,
            offset=offset,
        )
    }


@router.get("/tool-invocation-logs")
def tool_logs(
    chat_project_id: UUID | None = None,
    tenant_id: UUID | None = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    return {
        "logs": list_tool_invocation_logs(
            db,
            chat_project_id=chat_project_id,
            tenant_id=tenant_id,
            limit=limit,
            offset=offset,
        )
    }


@router.get("/analytics/summary")
def orchestrator_analytics_summary(
    tenant_id: UUID | None = None,
    days: int = Query(30, ge=1, le=365),
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    return agent_usage_summary(db, tenant_id=tenant_id, days=days)


@router.get("/analytics/intents")
def orchestrator_intent_distribution(
    tenant_id: UUID | None = None,
    chat_project_id: UUID | None = None,
    days: int = Query(30, ge=1, le=365),
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    return intent_distribution(
        db,
        tenant_id=tenant_id,
        chat_project_id=chat_project_id,
        days=days,
    )


@router.get("/escalation-logs")
def escalation_logs(
    tenant_id: UUID | None = None,
    conversation_id: UUID | None = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    return {
        "logs": list_escalation_logs(
            db,
            tenant_id=tenant_id,
            conversation_id=conversation_id,
            limit=limit,
            offset=offset,
        )
    }
