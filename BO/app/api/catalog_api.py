"""Public catalog product API (sync key auth) - add / update / delete."""
from __future__ import annotations

import logging
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import AliasChoices, BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.services.catalog_api_service import (
    CatalogApiError,
    add_catalog_product,
    delete_catalog_product,
    update_catalog_product,
    verify_catalog_sync_auth,
)
from app.services.catalog_live_service import get_catalog_live_status

logger = logging.getLogger(__name__)
router = APIRouter()


class CatalogProductBody(BaseModel):
    store_product_id: str = Field(..., max_length=64)
    name: str = Field(..., max_length=255)
    description: Optional[str] = None
    image_url: Optional[str] = None
    price: Optional[float] = None
    discount_price: Optional[float] = None
    currency: str = "USD"
    category: Optional[str] = None
    color: Optional[str] = None
    color_hex: Optional[str] = None
    size: Optional[str] = None
    cup_size: Optional[str] = None
    meta_keywords: Optional[str] = None
    audience: Optional[str] = None
    product_url: Optional[str] = Field(
        None,
        validation_alias=AliasChoices("product_url", "store_url"),
        description="Link to this product page on your store (Buy now / View on website).",
    )
    is_active: bool = True
    sort_order: int = 0


class CatalogProductUpdateBody(BaseModel):
    name: Optional[str] = Field(None, max_length=255)
    description: Optional[str] = None
    image_url: Optional[str] = None
    price: Optional[float] = None
    discount_price: Optional[float] = None
    currency: Optional[str] = None
    category: Optional[str] = None
    color: Optional[str] = None
    color_hex: Optional[str] = None
    size: Optional[str] = None
    cup_size: Optional[str] = None
    meta_keywords: Optional[str] = None
    audience: Optional[str] = None
    product_url: Optional[str] = Field(
        None,
        validation_alias=AliasChoices("product_url", "store_url"),
        description="Link to this product page on your store.",
    )
    is_active: Optional[bool] = None
    sort_order: Optional[int] = None


def _catalog_id_header(x_catalog_id: str = Header(..., alias="X-Catalog-Id")) -> UUID:
    try:
        return UUID(str(x_catalog_id).strip())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid X-Catalog-Id") from exc


def _auth_project(
    catalog_id: UUID = Depends(_catalog_id_header),
    x_catalog_sync_key: str = Header(..., alias="X-Catalog-Sync-Key"),
    db: Session = Depends(get_db),
):
    try:
        return verify_catalog_sync_auth(db, catalog_id, x_catalog_sync_key)
    except CatalogApiError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


def _client_meta(request: Request) -> tuple[str | None, str | None]:
    ip = request.client.host if request.client else None
    ua = (request.headers.get("user-agent") or "")[:512] or None
    return ip, ua


@router.post("/products", status_code=201)
def catalog_add_product(
    body: CatalogProductBody,
    request: Request,
    project=Depends(_auth_project),
    db: Session = Depends(get_db),
):
    ip, ua = _client_meta(request)
    try:
        return add_catalog_product(
            db, project, body.model_dump(), client_ip=ip, user_agent=ua
        )
    except CatalogApiError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.put("/products/{store_product_id}")
def catalog_update_product(
    store_product_id: str,
    body: CatalogProductUpdateBody,
    request: Request,
    project=Depends(_auth_project),
    db: Session = Depends(get_db),
):
    ip, ua = _client_meta(request)
    try:
        return update_catalog_product(
            db,
            project,
            store_product_id,
            body.model_dump(exclude_unset=True),
            client_ip=ip,
            user_agent=ua,
        )
    except CatalogApiError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.delete("/products/{store_product_id}")
def catalog_delete_product(
    store_product_id: str,
    request: Request,
    hard: bool = False,
    project=Depends(_auth_project),
    db: Session = Depends(get_db),
):
    ip, ua = _client_meta(request)
    try:
        return delete_catalog_product(
            db,
            project,
            store_product_id,
            soft=not hard,
            client_ip=ip,
            user_agent=ua,
        )
    except CatalogApiError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.get("/sync/status")
def catalog_sync_status(
    catalog_id: UUID = Depends(_catalog_id_header),
    project=Depends(_auth_project),
    db: Session = Depends(get_db),
):
    return get_catalog_live_status(db, project)
