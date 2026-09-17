"""In-process tool facades for chat agents (Phase 1 — wraps existing services)."""
from __future__ import annotations

from typing import TYPE_CHECKING, Any
from uuid import UUID

if TYPE_CHECKING:
    from app.models.chat_project import ChatProject
    from app.models.tenant import Tenant
    from sqlalchemy.orm import Session


def kb_search(
    db: Session,
    tenant: Tenant,
    project: ChatProject,
    query: str,
) -> str:
    """Search chat/project knowledge base (Pinecone RAG)."""
    from app.services.knowledge_base import KnowledgeBaseService
    from app.services.support_chat_service import _query_knowledge_base

    kb = KnowledgeBaseService()
    return _query_knowledge_base(kb, str(tenant.id), query, project)


def faq_lookup(
    db: Session,
    tenant_id: UUID,
    project_id: UUID,
    query: str,
) -> str | None:
    """Pre-generated FAQ cache lookup."""
    from app.services.chat_answer_cache import lookup_cached_answer

    hit = lookup_cached_answer(db, tenant_id, project_id, query)
    if hit:
        return hit.get("answer")
    return None


def catalog_search(
    db: Session,
    *,
    catalog_id: UUID,
    search_message: str,
    analysis: Any,
    channel: str | None,
    client: Any,
    **kwargs: Any,
) -> list[dict[str, Any]]:
    """Product catalog search — delegates to existing pipeline (unchanged)."""
    from app.services.support_chat_service import search_catalog_products

    return search_catalog_products(
        db,
        catalog_id,
        search_message,
        channel=channel,
        client=client,
        analysis=analysis,
        **kwargs,
    )
