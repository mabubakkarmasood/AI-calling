from pydantic import BaseModel
from typing import Optional, List
from uuid import UUID
from datetime import datetime


class DocumentResponse(BaseModel):
    id: UUID
    tenant_id: UUID
    filename: str
    original_filename: str
    file_type: str
    file_size: Optional[int] = None
    status: str
    knowledge_base_type: str = "calling"  # calling | chat_support
    chat_project_id: Optional[UUID] = None
    product_project_id: Optional[UUID] = None
    chunk_count: int
    error_message: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class DocumentListResponse(BaseModel):
    documents: List[DocumentResponse]
    total: int


class KnowledgeBaseQuery(BaseModel):
    query: str
    top_k: int = 5
    knowledge_base_type: str = "calling"  # calling | chat_support
    chat_project_id: Optional[UUID] = None
    product_project_id: Optional[UUID] = None


class KnowledgeBaseResult(BaseModel):
    content: str
    source: str
    score: float
