from typing import List as PyList, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class ChatProjectTokenInfo(BaseModel):
    project_id: UUID
    company_name: str
    tokens_allocated: int
    tokens_used: int
    tokens_remaining: int
    is_stopped: bool


class ChatTokenSummaryResponse(BaseModel):
    subscription_limit: int
    subscription_used: int
    subscription_remaining: int
    subscription_resets_at: Optional[str] = None
    addon_balance: int
    addon_pool_locked: bool = False
    total_available: int
    total_allocated: int
    total_used: int
    total_remaining_in_projects: int
    unallocated: int
    projects: PyList[ChatProjectTokenInfo]


class ChatTokenAllocateRequest(BaseModel):
    project_id: UUID
    amount: int = Field(..., gt=0)


class ChatTokenDeallocateRequest(BaseModel):
    project_id: UUID
    amount: int = Field(..., gt=0)


class ChatTokenReallocateRequest(BaseModel):
    from_project_id: UUID
    to_project_id: UUID
    amount: int = Field(..., gt=0)


class ChatTokenCreditAddonRequest(BaseModel):
    amount: int = Field(..., gt=0)


class ChatTokenUsageProjectBreakdown(BaseModel):
    project_id: str
    company_name: str
    input_tokens: int
    output_tokens: int
    cache_tokens: int
    total_tokens: int
    message_count: int


class ChatTokenUsageResponse(BaseModel):
    period_days: int
    since: str
    totals: dict
    projects: PyList[ChatTokenUsageProjectBreakdown]


class ChatTokenUsageEntry(BaseModel):
    id: str
    created_at: Optional[str] = None
    input_tokens: int
    output_tokens: int
    cache_tokens: int
    total_tokens: int
    source: str
    channel: Optional[str] = None


class ChatTokenReallocationEntry(BaseModel):
    id: str
    action: str
    amount: int
    from_project_id: Optional[str] = None
    to_project_id: Optional[str] = None
    from_label: str
    to_label: str
    note: Optional[str] = None
    created_at: Optional[str] = None


class ChatProjectTokenLedgerResponse(BaseModel):
    project_id: str
    company_name: str
    period_days: int
    usage_totals: dict
    usage_entries: PyList[ChatTokenUsageEntry]
    reallocations: PyList[ChatTokenReallocationEntry]
