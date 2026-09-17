"""Chat token pool - summary, allocate, deallocate, usage."""
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.chat_tokens import (
    ChatTokenAllocateRequest,
    ChatTokenDeallocateRequest,
    ChatTokenReallocateRequest,
    ChatTokenSummaryResponse,
    ChatTokenUsageResponse,
    ChatProjectTokenInfo,
    ChatProjectTokenLedgerResponse,
)
from app.services.chat_token_service import ChatTokenService
from app.utils.tenant_context import get_current_tenant_id

router = APIRouter()


def _to_summary_response(summary) -> ChatTokenSummaryResponse:
    return ChatTokenSummaryResponse(
        subscription_limit=summary.subscription_limit,
        subscription_used=summary.subscription_used,
        subscription_remaining=summary.subscription_remaining,
        subscription_resets_at=summary.subscription_resets_at,
        addon_balance=summary.addon_balance,
        addon_pool_locked=summary.addon_pool_locked,
        total_available=summary.total_available,
        total_allocated=summary.total_allocated,
        total_used=summary.total_used,
        total_remaining_in_projects=summary.total_remaining_in_projects,
        unallocated=summary.unallocated,
        projects=[
            ChatProjectTokenInfo(
                project_id=UUID(p.project_id),
                company_name=p.company_name,
                tokens_allocated=p.tokens_allocated,
                tokens_used=p.tokens_used,
                tokens_remaining=p.tokens_remaining,
                is_stopped=p.is_stopped,
            )
            for p in summary.projects
        ],
    )


@router.get("/summary", response_model=ChatTokenSummaryResponse)
def get_token_summary(
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    svc = ChatTokenService(db)
    return _to_summary_response(svc.get_summary(tenant_id))


@router.post("/allocate", response_model=ChatTokenSummaryResponse)
def allocate_tokens(
    body: ChatTokenAllocateRequest,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    try:
        summary = ChatTokenService(db).allocate(tenant_id, body.project_id, body.amount)
        return _to_summary_response(summary)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/deallocate", response_model=ChatTokenSummaryResponse)
def deallocate_tokens(
    body: ChatTokenDeallocateRequest,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    try:
        summary = ChatTokenService(db).deallocate(tenant_id, body.project_id, body.amount)
        return _to_summary_response(summary)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/reallocate", response_model=ChatTokenSummaryResponse)
def reallocate_tokens(
    body: ChatTokenReallocateRequest,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    try:
        summary = ChatTokenService(db).reallocate(
            tenant_id, body.from_project_id, body.to_project_id, body.amount
        )
        return _to_summary_response(summary)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/usage", response_model=ChatTokenUsageResponse)
def get_token_usage(
    project_id: Optional[UUID] = None,
    days: int = Query(30, ge=1, le=365),
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    report = ChatTokenService(db).get_usage_report(tenant_id, project_id=project_id, days=days)
    return ChatTokenUsageResponse(**report)


@router.get("/reallocations")
def list_reallocations(
    project_id: Optional[UUID] = None,
    limit: int = Query(50, ge=1, le=500),
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    rows = ChatTokenService(db).list_reallocations(
        tenant_id, project_id=project_id, limit=limit
    )
    return {"reallocations": rows}


@router.get("/projects/{project_id}/ledger", response_model=ChatProjectTokenLedgerResponse)
def get_project_token_ledger(
    project_id: UUID,
    days: int = Query(90, ge=1, le=365),
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    try:
        ledger = ChatTokenService(db).get_project_ledger(tenant_id, project_id, days=days)
        return ChatProjectTokenLedgerResponse(**ledger)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


# Add-on token credits are granted only by the Stripe webhook
# (app.services.chat_token_billing) or by a platform admin
# (POST /api/admin/tenants/{id}/chat-tokens/credit-addon). There is deliberately
# no tenant-facing endpoint: it would let any logged-in user mint paid tokens.
