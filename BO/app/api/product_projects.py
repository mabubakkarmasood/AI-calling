"""CRUD for product catalog projects (stores)."""
import logging
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.document import Document
from app.models.product import Product
from app.models.product_project import ProductProject
from app.schemas.product_project import (
    ProductProjectCreate,
    ProductProjectListResponse,
    ProductProjectResponse,
    ProductProjectUpdate,
)
from app.schemas.catalog_dictionary import CatalogDictionaryUpdate
from app.schemas.chat_conversation import ProductProjectCloneCreate
from app.utils.tenant_context import get_current_tenant_id
from app.utils.domain_utils import DomainValidationError, normalize_domain, store_domain_host

logger = logging.getLogger(__name__)
router = APIRouter()


def _response(project: ProductProject, product_count: int = 0, document_count: int = 0) -> ProductProjectResponse:
    data = ProductProjectResponse.model_validate(project)
    data.product_count = product_count
    data.document_count = document_count
    return data


def _check_create_limit(db: Session, tenant_id: UUID) -> None:
    from app.models.tenant import Tenant
    from app.services.feature_usage_registry import FeatureUsageRegistry

    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    reg = FeatureUsageRegistry(db)
    allowed, msg, cur, lim = reg.check_allowed(tenant_id, "product_projects")
    if not allowed:
        raise HTTPException(
            status_code=402,
            detail={
                "error": msg,
                "feature": "product_projects",
                "current_usage": cur,
                "limit": lim,
                "upgrade_url": "/billing",
            },
        )


@router.get("", response_model=ProductProjectListResponse)
def list_product_projects(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    search: Optional[str] = None,
    status: Optional[str] = None,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    query = db.query(ProductProject).filter(ProductProject.tenant_id == tenant_id)
    if status:
        if status not in ("active", "archived"):
            raise HTTPException(status_code=400, detail="status must be active or archived")
        query = query.filter(ProductProject.status == status)
    else:
        query = query.filter(ProductProject.status == "active")
    if search:
        term = f"%{search.strip()}%"
        query = query.filter(ProductProject.name.ilike(term))
    total = query.count()
    projects = (
        query.order_by(ProductProject.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    ids = [p.id for p in projects]
    product_counts = {}
    doc_counts = {}
    if ids:
        for row in (
            db.query(Product.product_project_id, func.count(Product.id))
            .filter(Product.product_project_id.in_(ids))
            .group_by(Product.product_project_id)
            .all()
        ):
            product_counts[row[0]] = row[1]
        for row in (
            db.query(Document.product_project_id, func.count(Document.id))
            .filter(
                Document.product_project_id.in_(ids),
                Document.knowledge_base_type == "ecommerce",
            )
            .group_by(Document.product_project_id)
            .all()
        ):
            doc_counts[row[0]] = row[1]
    return ProductProjectListResponse(
        projects=[
            _response(p, product_counts.get(p.id, 0), doc_counts.get(p.id, 0)) for p in projects
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=ProductProjectResponse, status_code=status.HTTP_201_CREATED)
def create_product_project(
    body: ProductProjectCreate,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    _check_create_limit(db, tenant_id)
    try:
        store_domain = normalize_domain(body.store_domain)
    except DomainValidationError as e:
        raise HTTPException(status_code=400, detail=str(e))

    project = ProductProject(
        tenant_id=tenant_id,
        name=body.name.strip(),
        description=(body.description or "").strip() or None,
        store_domain=store_domain,
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    return _response(project, 0, 0)


@router.get("/{project_id}", response_model=ProductProjectResponse)
def get_product_project(
    project_id: UUID,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    project = (
        db.query(ProductProject)
        .filter(ProductProject.id == project_id, ProductProject.tenant_id == tenant_id)
        .first()
    )
    if not project:
        raise HTTPException(status_code=404, detail="Product catalog not found")
    pc = db.query(func.count(Product.id)).filter(Product.product_project_id == project_id).scalar() or 0
    dc = (
        db.query(func.count(Document.id))
        .filter(Document.product_project_id == project_id, Document.knowledge_base_type == "ecommerce")
        .scalar()
        or 0
    )
    return _response(project, pc, dc)


@router.put("/{project_id}", response_model=ProductProjectResponse)
def update_product_project(
    project_id: UUID,
    body: ProductProjectUpdate,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    project = (
        db.query(ProductProject)
        .filter(ProductProject.id == project_id, ProductProject.tenant_id == tenant_id)
        .first()
    )
    if not project:
        raise HTTPException(status_code=404, detail="Product catalog not found")
    updates = body.model_dump(exclude_unset=True)
    if "status" in updates and updates["status"] not in ("active", "archived"):
        raise HTTPException(status_code=400, detail="status must be active or archived")

    if "store_domain" in updates:
        if project.store_domain:
            raise HTTPException(
                status_code=400,
                detail="Store domain cannot be changed. Create a new catalog for a different store.",
            )
        try:
            updates["store_domain"] = normalize_domain(updates["store_domain"])
        except DomainValidationError as e:
            raise HTTPException(status_code=400, detail=str(e))

    for key, value in updates.items():
        if isinstance(value, str) and key != "google_sheet_orders_id":
            value = value.strip()
        if key == "checkout_base_url" and value == "":
            value = None
        setattr(project, key, value)

    if project.checkout_base_url:
        from urllib.parse import urlparse

        parsed = urlparse(project.checkout_base_url if "://" in project.checkout_base_url else f"https://{project.checkout_base_url}")
        if not parsed.netloc:
            raise HTTPException(status_code=400, detail="checkout_base_url must be a valid URL")
        if project.store_domain:
            host = store_domain_host(parsed.netloc or parsed.path.split("/")[0])
            expected = store_domain_host(project.store_domain)
            if host != expected and not host.endswith(f".{expected}"):
                raise HTTPException(
                    status_code=400,
                    detail="checkout_base_url domain must match this catalog store_domain",
                )

    db.commit()
    db.refresh(project)
    pc = db.query(func.count(Product.id)).filter(Product.product_project_id == project_id).scalar() or 0
    dc = (
        db.query(func.count(Document.id))
        .filter(Document.product_project_id == project_id, Document.knowledge_base_type == "ecommerce")
        .scalar()
        or 0
    )
    return _response(project, pc, dc)


@router.get("/{project_id}/checkout-preview")
def checkout_url_preview(
    project_id: UUID,
    sample_id: str = Query("1", min_length=1, max_length=64),
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Preview Buy now URL for admin (base + sample product id)."""
    from app.services.catalog_checkout_url import preview_checkout_url, preview_checkout_warning

    project = (
        db.query(ProductProject)
        .filter(ProductProject.id == project_id, ProductProject.tenant_id == tenant_id)
        .first()
    )
    if not project:
        raise HTTPException(status_code=404, detail="Product catalog not found")
    url = preview_checkout_url(project, sample_product_id=sample_id)
    return {
        "preview_url": url,
        "preview_warning": preview_checkout_warning(project, sample_product_id=sample_id),
        "sample_product_id": sample_id,
        "whatsapp_buy_now_enabled": bool(project.whatsapp_buy_now_enabled),
    }


@router.post("/{project_id}/clone", response_model=ProductProjectResponse, status_code=status.HTTP_201_CREATED)
def clone_product_project(
    project_id: UUID,
    body: ProductProjectCloneCreate,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Clone catalog settings to a new catalog with a different store domain (products not copied)."""
    _check_create_limit(db, tenant_id)
    source = (
        db.query(ProductProject)
        .filter(ProductProject.id == project_id, ProductProject.tenant_id == tenant_id)
        .first()
    )
    if not source:
        raise HTTPException(status_code=404, detail="Product catalog not found")
    try:
        store_domain = normalize_domain(body.store_domain)
    except DomainValidationError as e:
        raise HTTPException(status_code=400, detail=str(e))

    clone = ProductProject(
        tenant_id=tenant_id,
        name=body.name.strip(),
        description=source.description,
        store_domain=store_domain,
        ai_order_taking_enabled=source.ai_order_taking_enabled,
        show_store_links=source.show_store_links,
        google_sheet_orders_id=source.google_sheet_orders_id,
        google_sheet_orders_name=source.google_sheet_orders_name,
        checkout_base_url=source.checkout_base_url,
        checkout_url_pattern=source.checkout_url_pattern,
        buy_now_button_label=source.buy_now_button_label,
        whatsapp_buy_now_enabled=source.whatsapp_buy_now_enabled,
    )
    db.add(clone)
    db.commit()
    db.refresh(clone)
    return _response(clone, 0, 0)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_product_project(
    project_id: UUID,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    project = (
        db.query(ProductProject)
        .filter(ProductProject.id == project_id, ProductProject.tenant_id == tenant_id)
        .first()
    )
    if not project:
        raise HTTPException(status_code=404, detail="Product catalog not found")
    from app.services.knowledge_base import KnowledgeBaseService

    docs = db.query(Document).filter(Document.product_project_id == project_id).all()
    try:
        kb = KnowledgeBaseService()
        for doc in docs:
            kb.delete_document_embeddings(
                str(tenant_id),
                str(doc.id),
                knowledge_base_type="ecommerce",
                product_project_id=str(project_id),
            )
    except Exception as e:
        logger.warning("Could not delete ecommerce KB for catalog %s: %s", project_id, e)
    db.delete(project)
    db.commit()


@router.get("/{project_id}/catalog-sync-key")
def get_catalog_sync_key(
    project_id: UUID,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Reveal the current catalog sync key (authenticated dashboard users only)."""
    project = (
        db.query(ProductProject)
        .filter(ProductProject.id == project_id, ProductProject.tenant_id == tenant_id)
        .first()
    )
    if not project:
        raise HTTPException(status_code=404, detail="Product catalog not found")
    key = (project.catalog_sync_api_key or "").strip()
    if not key:
        raise HTTPException(
            status_code=404,
            detail="Sync key not configured. Generate one first.",
        )
    logger.info("Catalog sync key revealed for catalog %s (tenant %s)", project_id, tenant_id)
    return {
        "catalog_id": str(project.id),
        "catalog_sync_api_key": key,
    }


@router.post("/{project_id}/catalog-sync-key")
def regenerate_catalog_sync_key(
    project_id: UUID,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Generate or rotate the API key clients use for catalog product APIs."""
    from app.services.catalog_api_service import generate_catalog_sync_key

    project = (
        db.query(ProductProject)
        .filter(ProductProject.id == project_id, ProductProject.tenant_id == tenant_id)
        .first()
    )
    if not project:
        raise HTTPException(status_code=404, detail="Product catalog not found")
    key = generate_catalog_sync_key()
    project.catalog_sync_api_key = key
    db.add(project)
    db.commit()
    logger.info("Catalog sync key rotated for catalog %s (tenant %s)", project_id, tenant_id)
    return {
        "catalog_id": str(project.id),
        "catalog_sync_api_key": key,
        "ping_url": "/api/catalog/v1/products",
        "add_url": "/api/catalog/v1/products",
        "update_url": "/api/catalog/v1/products/{store_product_id}",
        "delete_url": "/api/catalog/v1/products/{store_product_id}",
        "headers": {
            "X-Catalog-Id": str(project.id),
            "X-Catalog-Sync-Key": key,
        },
    }


class CatalogPriceApiConfig(BaseModel):
    """How this store's price API names things, when it differs from the default."""

    request_id_field: str | None = None
    numeric_ids: bool | None = None
    response_rows_fields: list[str] | None = None
    id_fields: list[str] | None = None
    price_field: str | None = None
    discount_price_field: str | None = None
    currency_field: str | None = None


class CatalogLiveConfigUpdate(BaseModel):
    catalog_price_api_url: str | None = None
    catalog_price_api_auth: str | None = None
    clear_price_api_auth: bool = False
    price_api_config: CatalogPriceApiConfig | None = None


@router.get("/{project_id}/catalog-live-status")
def catalog_live_status(
    project_id: UUID,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    from app.services.catalog_live_service import get_catalog_live_status

    project = (
        db.query(ProductProject)
        .filter(ProductProject.id == project_id, ProductProject.tenant_id == tenant_id)
        .first()
    )
    if not project:
        raise HTTPException(status_code=404, detail="Product catalog not found")
    return get_catalog_live_status(db, project)


@router.put("/{project_id}/catalog-live-config")
def update_catalog_live_config(
    project_id: UUID,
    body: CatalogLiveConfigUpdate,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    from app.services.catalog_live_service import get_catalog_live_status, update_catalog_live_config

    project = (
        db.query(ProductProject)
        .filter(ProductProject.id == project_id, ProductProject.tenant_id == tenant_id)
        .first()
    )
    if not project:
        raise HTTPException(status_code=404, detail="Product catalog not found")
    update_catalog_live_config(
        db,
        project,
        catalog_price_api_url=body.catalog_price_api_url,
        catalog_price_api_auth=body.catalog_price_api_auth,
        clear_price_api_auth=body.clear_price_api_auth,
        price_api_config_update=(
            body.price_api_config.model_dump(exclude_none=True)
            if body.price_api_config is not None
            else None
        ),
    )
    return get_catalog_live_status(db, project)


@router.get("/{project_id}/catalog-sync-history")
def catalog_sync_history_tenant(
    project_id: UUID,
    limit: int = 20,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    project = (
        db.query(ProductProject)
        .filter(ProductProject.id == project_id, ProductProject.tenant_id == tenant_id)
        .first()
    )
    if not project:
        raise HTTPException(status_code=404, detail="Product catalog not found")
    from app.services.catalog_live_service import get_catalog_live_history

    return get_catalog_live_history(db, project_id, limit=limit)


@router.post("/{project_id}/catalog-sync-test")
def catalog_sync_test_tenant(
    project_id: UUID,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    project = (
        db.query(ProductProject)
        .filter(ProductProject.id == project_id, ProductProject.tenant_id == tenant_id)
        .first()
    )
    if not project:
        raise HTTPException(status_code=404, detail="Product catalog not found")
    from app.services.catalog_live_service import test_catalog_live_setup

    return test_catalog_live_setup(db, project_id)


def _get_catalog_project(db: Session, tenant_id: UUID, project_id: UUID) -> ProductProject:
    project = (
        db.query(ProductProject)
        .filter(ProductProject.id == project_id, ProductProject.tenant_id == tenant_id)
        .first()
    )
    if not project:
        raise HTTPException(status_code=404, detail="Product catalog not found")
    return project


@router.get("/{project_id}/dictionary")
def catalog_dictionary_get(
    project_id: UUID,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    from app.schemas.catalog_dictionary import CatalogDictionaryConfig, CatalogDictionaryResponse
    from app.services.catalog_dictionary_service import get_catalog_dictionary
    from app.services.catalog_dictionary_storage import dictionary_project_file

    _get_catalog_project(db, tenant_id, project_id)
    dictionary = get_catalog_dictionary(project_id)
    configured = dictionary_project_file(project_id) is not None
    return CatalogDictionaryResponse(
        catalog_id=str(project_id),
        dictionary=CatalogDictionaryConfig.model_validate(dictionary),
        configured=configured,
    )


@router.put("/{project_id}/dictionary")
def catalog_dictionary_put(
    project_id: UUID,
    body: CatalogDictionaryUpdate,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    from app.schemas.catalog_dictionary import (
        CatalogDictionaryConfig,
        CatalogDictionaryResponse,
    )
    from app.services.catalog_cache_service import ensure_catalog_cache, refresh_catalog_cache_profile
    from app.services.catalog_dictionary_service import get_catalog_dictionary, save_catalog_dictionary

    _get_catalog_project(db, tenant_id, project_id)
    current = get_catalog_dictionary(project_id)
    payload = dict(current)
    updates = body.model_dump(exclude_unset=True)
    payload.update(updates)
    saved = save_catalog_dictionary(project_id, payload)
    if not refresh_catalog_cache_profile(project_id):
        ensure_catalog_cache(db, project_id)
    return CatalogDictionaryResponse(
        catalog_id=str(project_id),
        dictionary=CatalogDictionaryConfig.model_validate(saved),
        configured=True,
    )


@router.post("/{project_id}/rebuild-cache")
def catalog_rebuild_cache(
    project_id: UUID,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    from app.schemas.catalog_dictionary import CatalogCacheRebuildResponse
    from app.services.catalog_cache_service import rebuild_catalog_cache, schedule_catalog_rebuild

    _get_catalog_project(db, tenant_id, project_id)
    try:
        from app.workers.catalog_worker import queue_catalog_rebuild

        queued = queue_catalog_rebuild(project_id, cache_only=True)
    except Exception:
        queued = False
    if queued:
        return CatalogCacheRebuildResponse(
            catalog_id=str(project_id),
            queued=True,
            message="Catalog cache rebuild queued.",
        )
    rebuild_catalog_cache(db, project_id, embeddings_async=True)
    return CatalogCacheRebuildResponse(
        catalog_id=str(project_id),
        queued=False,
        message="Catalog cache rebuilt.",
    )

