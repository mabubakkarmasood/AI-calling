from pydantic import BaseModel
from typing import Optional, List as PyList
from uuid import UUID
from datetime import datetime


class ListCreate(BaseModel):
    name: str
    description: Optional[str] = None


class ListUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None


class ListResponse(BaseModel):
    id: UUID
    tenant_id: UUID
    name: str
    description: Optional[str] = None
    lead_count: int = 0
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ListDetailResponse(ListResponse):
    leads: PyList[dict] = []  # Will be populated with lead summaries


class ListListResponse(BaseModel):
    lists: PyList[ListResponse]
    total: int
    page: int
    page_size: int


class AddLeadsToListRequest(BaseModel):
    lead_ids: PyList[UUID]


class RemoveLeadsFromListRequest(BaseModel):
    lead_ids: PyList[UUID]
