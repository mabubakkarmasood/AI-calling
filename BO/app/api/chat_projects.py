"""CRUD for chat projects (agency multi-client support workspaces)."""
import logging
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.chat_project import ChatProject
from app.models.document import Document
from app.models.product_project import ProductProject
from app.schemas.chat_project import (
    ChatProjectCreate,
    ChatProjectListResponse,
    ChatProjectResponse,
    ChatProjectUpdate,
)
from app.schemas.chat_conversation import ChatProjectCloneCreate
from app.services.chat_conversation_service import project_handoff_counts, project_unread_counts
from app.services.chat_token_service import ChatTokenService
from app.utils.tenant_context import get_current_tenant_id
from app.utils.domain_utils import DomainValidationError, normalize_domain

logger = logging.getLogger(__name__)
router = APIRouter()


def _project_response(
    project: ChatProject,
    document_count: int = 0,
    staff_unread: int = 0,
    pending_handoffs: int = 0,
) -> ChatProjectResponse:
    data = ChatProjectResponse.model_validate(project)
    data.document_count = document_count
    data.use_products_enabled = bool(project.use_products_enabled)
    data.whatsapp_enabled = bool(project.whatsapp_enabled)
    data.whatsapp_configured = bool(
        project.whatsapp_phone_number_id and project.whatsapp_access_token_encrypted
    )
    data.staff_unread_count = staff_unread
    data.pending_handoffs = pending_handoffs
    data.tokens_allocated = int(project.tokens_allocated or 0)
    data.tokens_used = int(project.tokens_used or 0)
    data.tokens_remaining = ChatTokenService.project_remaining(project)
    data.is_token_stopped = ChatTokenService.project_is_stopped(project)
    if project.linked_product_project:
        data.linked_catalog_name = project.linked_product_project.name
    return data


def _doc_counts(db: Session, tenant_id: UUID, project_ids: list[UUID]) -> dict[UUID, int]:
    if not project_ids:
        return {}
    rows = (
        db.query(Document.chat_project_id, func.count(Document.id))
        .filter(
            Document.tenant_id == tenant_id,
            Document.chat_project_id.in_(project_ids),
            Document.knowledge_base_type == "chat_support",
        )
        .group_by(Document.chat_project_id)
        .all()
    )
    return {row[0]: row[1] for row in rows}


def _check_create_limit(db: Session, tenant_id: UUID) -> None:
    from app.services.feature_usage_registry import FeatureUsageRegistry

    reg = FeatureUsageRegistry(db)
    allowed, msg, cur, lim = reg.check_allowed(tenant_id, "chat_projects")
    if not allowed:
        raise HTTPException(
            status_code=402,
            detail={
                "error": msg,
                "feature": "chat_projects",
                "current_usage": cur,
                "limit": lim,
                "upgrade_url": "/billing",
            },
        )


def _validate_catalog_link(db: Session, tenant_id: UUID, catalog_id: Optional[UUID]) -> None:
    if catalog_id is None:
        return
    cat = (
        db.query(ProductProject)
        .filter(ProductProject.id == catalog_id, ProductProject.tenant_id == tenant_id)
        .first()
    )
    if not cat:
        raise HTTPException(status_code=400, detail="Product catalog not found")


@router.get("", response_model=ChatProjectListResponse)
def list_chat_projects(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    search: Optional[str] = None,
    status: Optional[str] = None,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    query = db.query(ChatProject).filter(ChatProject.tenant_id == tenant_id)
    if status:
        if status not in ("active", "archived"):
            raise HTTPException(status_code=400, detail="status must be active or archived")
        query = query.filter(ChatProject.status == status)
    else:
        query = query.filter(ChatProject.status == "active")
    if search:
        term = f"%{search.strip()}%"
        query = query.filter(
            (ChatProject.company_name.ilike(term)) | (ChatProject.agent_name.ilike(term))
        )
    total = query.count()
    projects = (
        query.order_by(ChatProject.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    counts = _doc_counts(db, tenant_id, [p.id for p in projects])
    unread = project_unread_counts(db, tenant_id, [p.id for p in projects])
    handoffs = project_handoff_counts(db, tenant_id, [p.id for p in projects])
    return ChatProjectListResponse(
        projects=[
            _project_response(
                p,
                counts.get(p.id, 0),
                unread.get(p.id, 0),
                handoffs.get(p.id, 0),
            )
            for p in projects
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=ChatProjectResponse, status_code=status.HTTP_201_CREATED)
def create_chat_project(
    body: ChatProjectCreate,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    _check_create_limit(db, tenant_id)
    try:
        domain = normalize_domain(body.company_domain)
    except DomainValidationError as e:
        raise HTTPException(status_code=400, detail=str(e))

    project = ChatProject(
        tenant_id=tenant_id,
        company_name=body.company_name.strip(),
        company_description=(body.company_description or "").strip() or None,
        agent_name=body.agent_name.strip(),
        company_domain=domain,
        agent_system_prompt=body.agent_system_prompt.strip(),
        embed_enabled=True,
        embed_color="#6366f1",
        embed_template="template_1",
        embed_avatar="robot_wave",
        agent_voice_preset="customer_support",
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    logger.info("Created chat project %s for tenant %s", project.id, tenant_id)
    return _project_response(project, 0)


@router.get("/{project_id}", response_model=ChatProjectResponse)
def get_chat_project(
    project_id: UUID,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    project = (
        db.query(ChatProject)
        .filter(ChatProject.id == project_id, ChatProject.tenant_id == tenant_id)
        .first()
    )
    if not project:
        raise HTTPException(status_code=404, detail="Chat project not found")
    count = (
        db.query(func.count(Document.id))
        .filter(
            Document.tenant_id == tenant_id,
            Document.chat_project_id == project_id,
            Document.knowledge_base_type == "chat_support",
        )
        .scalar()
        or 0
    )
    return _project_response(project, count)


@router.put("/{project_id}", response_model=ChatProjectResponse)
def update_chat_project(
    project_id: UUID,
    body: ChatProjectUpdate,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    project = (
        db.query(ChatProject)
        .filter(ChatProject.id == project_id, ChatProject.tenant_id == tenant_id)
        .first()
    )
    if not project:
        raise HTTPException(status_code=404, detail="Chat project not found")

    updates = body.model_dump(exclude_unset=True)
    if "status" in updates and updates["status"] not in ("active", "archived"):
        raise HTTPException(status_code=400, detail="status must be active or archived")

    if "product_project_id" in updates:
        _validate_catalog_link(db, tenant_id, updates["product_project_id"])

    if "company_domain" in updates:
        if project.company_domain:
            raise HTTPException(
                status_code=400,
                detail="Company domain cannot be changed. Create a new chat project for a different domain.",
            )
        try:
            updates["company_domain"] = normalize_domain(updates["company_domain"])
        except DomainValidationError as e:
            raise HTTPException(status_code=400, detail=str(e))

    token = updates.pop("whatsapp_access_token", None)
    if token is not None:
        project.whatsapp_access_token_encrypted = token or None

    for key, value in updates.items():
        if isinstance(value, str) and key not in ("agent_system_prompt", "whatsapp_phone_number_id"):
            value = value.strip()
        setattr(project, key, value)

    if updates.get("use_products_enabled") and not project.product_project_id:
        raise HTTPException(
            status_code=400,
            detail="Link a product catalog before enabling product access",
        )

    db.commit()
    db.refresh(project)
    count = (
        db.query(func.count(Document.id))
        .filter(
            Document.tenant_id == tenant_id,
            Document.chat_project_id == project_id,
            Document.knowledge_base_type == "chat_support",
        )
        .scalar()
        or 0
    )
    return _project_response(project, count)


@router.post("/{project_id}/clone", response_model=ChatProjectResponse, status_code=status.HTTP_201_CREATED)
def clone_chat_project(
    project_id: UUID,
    body: ChatProjectCloneCreate,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Clone project settings to a new project with a different domain (KB/docs not copied)."""
    _check_create_limit(db, tenant_id)
    source = (
        db.query(ChatProject)
        .filter(ChatProject.id == project_id, ChatProject.tenant_id == tenant_id)
        .first()
    )
    if not source:
        raise HTTPException(status_code=404, detail="Chat project not found")
    try:
        domain = normalize_domain(body.company_domain)
    except DomainValidationError as e:
        raise HTTPException(status_code=400, detail=str(e))

    clone = ChatProject(
        tenant_id=tenant_id,
        company_name=body.company_name.strip(),
        company_description=source.company_description,
        agent_name=(body.agent_name or source.agent_name).strip(),
        company_domain=domain,
        agent_system_prompt=source.agent_system_prompt,
        embed_enabled=source.embed_enabled,
        embed_color=source.embed_color,
        embed_template=source.embed_template,
        embed_avatar=source.embed_avatar,
        agent_voice_preset=source.agent_voice_preset,
        product_project_id=source.product_project_id,
        use_products_enabled=source.use_products_enabled,
    )
    db.add(clone)
    db.commit()
    db.refresh(clone)
    logger.info("Cloned chat project %s -> %s", project_id, clone.id)
    return _project_response(clone, 0)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_chat_project(
    project_id: UUID,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    project = (
        db.query(ChatProject)
        .filter(ChatProject.id == project_id, ChatProject.tenant_id == tenant_id)
        .first()
    )
    if not project:
        raise HTTPException(status_code=404, detail="Chat project not found")

    unused = max(0, int(project.tokens_allocated or 0) - int(project.tokens_used or 0))
    if unused > 0:
        try:
            ChatTokenService(db).deallocate(tenant_id, project_id, unused)
        except Exception as e:
            logger.warning("Could not deallocate tokens for deleted project %s: %s", project_id, e)

    from app.services.knowledge_base import KnowledgeBaseService

    docs = (
        db.query(Document)
        .filter(Document.chat_project_id == project_id, Document.tenant_id == tenant_id)
        .all()
    )
    try:
        kb = KnowledgeBaseService()
        for doc in docs:
            kb.delete_document_embeddings(
                str(tenant_id),
                str(doc.id),
                knowledge_base_type="chat_support",
                chat_project_id=str(project_id),
            )
    except Exception as e:
        logger.warning("Could not delete KB embeddings for project %s: %s", project_id, e)

    db.delete(project)
    db.commit()
