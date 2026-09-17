from datetime import datetime
from typing import List as PyList, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class ProductProjectCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    store_domain: str = Field(..., min_length=4, max_length=512)


class ProductProjectUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    status: Optional[str] = None
    ai_order_taking_enabled: Optional[bool] = None
    show_store_links: Optional[bool] = None
    google_sheet_orders_id: Optional[str] = None
    google_sheet_orders_name: Optional[str] = None
    store_domain: Optional[str] = Field(None, min_length=4, max_length=512)
    checkout_base_url: Optional[str] = None
    checkout_url_pattern: Optional[str] = Field(None, max_length=255)
    buy_now_button_label: Optional[str] = Field(None, min_length=1, max_length=40)
    whatsapp_buy_now_enabled: Optional[bool] = None


class ProductProjectResponse(BaseModel):
    id: UUID
    tenant_id: UUID
    name: str
    description: Optional[str] = None
    store_domain: Optional[str] = None
    status: str
    ai_order_taking_enabled: bool
    show_store_links: bool = False
    google_sheet_orders_id: Optional[str] = None
    google_sheet_orders_name: Optional[str] = None
    checkout_base_url: Optional[str] = None
    checkout_url_pattern: str = "{base}{id}"
    buy_now_button_label: str = "Buy now"
    whatsapp_buy_now_enabled: bool = False
    product_count: int = 0
    document_count: int = 0
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ProductProjectListResponse(BaseModel):
    projects: PyList[ProductProjectResponse]
    total: int
    page: int
    page_size: int
