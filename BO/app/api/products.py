"""Tenant product catalog CRUD API."""
import json
import logging
from typing import Any, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.product import Product
from app.models.tenant import Tenant
from app.services.catalog_price_service import mark_product_price_synced
from app.services.product_import import (
    BATCH_SIZE,
    MAX_FILE_SIZE_BYTES,
    apply_product_mapping,
    build_import_warnings,
    fallback_map_product_columns,
    mapping_summary,
    merge_product_mappings,
    normalize_color_hex,
    normalize_meta_keywords,
    parse_upload_file,
    product_variant_key,
    import_patch_for_existing_row,
    strip_html_text,
)
from app.services.product_import_ai import ai_map_product_columns
from app.services.product_audience import resolve_product_audience
from app.services.products_catalog_limits import (
    cap_import_batch,
    catalog_limit_message,
)
from app.utils.auth_utils import get_current_user

logger = logging.getLogger(__name__)
router = APIRouter()


class ProductCreate(BaseModel):
    name: str
    brand: Optional[str] = None
    description: Optional[str] = None
    image_url: Optional[str] = None
    price: Optional[float] = None
    discount_price: Optional[float] = None
    currency: str = "USD"
    category: Optional[str] = None
    audience: Optional[str] = None
    color: Optional[str] = None
    color_hex: Optional[str] = None
    size: Optional[str] = None
    cup_size: Optional[str] = None
    meta_keywords: Optional[str] = None
    store_url: Optional[str] = None
    store_product_id: Optional[str] = Field(None, max_length=64)
    is_active: bool = True
    sort_order: int = 0
    product_project_id: Optional[UUID] = None


class ProductUpdate(BaseModel):
    name: Optional[str] = None
    brand: Optional[str] = None
    description: Optional[str] = None
    image_url: Optional[str] = None
    price: Optional[float] = None
    discount_price: Optional[float] = None
    currency: Optional[str] = None
    category: Optional[str] = None
    audience: Optional[str] = None
    color: Optional[str] = None
    color_hex: Optional[str] = None
    size: Optional[str] = None
    cup_size: Optional[str] = None
    meta_keywords: Optional[str] = None
    store_url: Optional[str] = None
    store_product_id: Optional[str] = Field(None, max_length=64)
    is_active: Optional[bool] = None
    sort_order: Optional[int] = None


def _registry(db: Session):
    from app.services.feature_usage_registry import FeatureUsageRegistry

    return FeatureUsageRegistry(db)


def _feature_limit_402(feature: str, err_msg: str, cur: int, lim: int | None) -> HTTPException:
    return HTTPException(
        status_code=402,
        detail={
            "error": err_msg,
            "feature": feature,
            "current_usage": cur,
            "limit": lim,
            "upgrade_url": "/billing",
        },
    )


def _catalog_usage_and_limit(db: Session, tenant_id: UUID) -> tuple[int, int | None]:
    reg = _registry(db)
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        return 0, None
    current = reg.measure_usage(tenant, "products_catalog")
    limit = reg.get_limit(tenant, "products_catalog")
    return current, limit


def _ensure_catalog_has_room(db: Session, tenant_id: UUID) -> None:
    current, limit = _catalog_usage_and_limit(db, tenant_id)
    if limit is not None and current >= limit:
        raise _feature_limit_402(
            "products_catalog",
            catalog_limit_message(current, limit),
            current,
            limit,
        )


def _serialize_product(p: Product) -> dict[str, Any]:
    price = float(p.price) if p.price is not None else None
    discount_price = float(p.discount_price) if p.discount_price is not None else None
    currency = (p.currency or "USD").upper().strip()
    desc = strip_html_text(p.description) if p.description else None
    return {
        "id": str(p.id),
        "name": p.name,
        "brand": (p.brand or "").strip() or None,
        "description": desc,
        "image_url": p.image_url,
        "price": price,
        "discount_price": discount_price,
        "currency": currency,
        "category": p.category,
        "color": p.color,
        "color_hex": p.color_hex,
        "size": p.size,
        "cup_size": p.cup_size,
        "meta_keywords": p.meta_keywords,
        "audience": p.audience,
        "store_url": p.store_url,
        "store_product_id": p.store_product_id,
        "is_active": p.is_active,
        "sort_order": p.sort_order,
        "product_project_id": str(p.product_project_id) if p.product_project_id else None,
        "created_at": p.created_at.isoformat() if p.created_at else None,
    }


async def _resolve_mapping(headers: list[str], sample_rows: list[dict[str, str]]) -> dict[str, str]:
    fallback = fallback_map_product_columns(headers)
    ai_mapping = await ai_map_product_columns(headers, sample_rows)
    return merge_product_mappings(ai_mapping, fallback)


def _parse_column_mapping(raw: str | None) -> dict[str, str] | None:
    if not raw or not raw.strip():
        return None
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            return {str(k): str(v) for k, v in data.items()}
    except json.JSONDecodeError:
        pass
    return None


@router.get("")
def list_products(
    product_project_id: Optional[UUID] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    search: Optional[str] = Query(None),
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Product).filter(Product.tenant_id == current_user.tenant_id)
    if product_project_id:
        q = q.filter(Product.product_project_id == product_project_id)
    if search and search.strip():
        term = f"%{search.strip()}%"
        q = q.filter(
            or_(
                Product.name.ilike(term),
                Product.brand.ilike(term),
                Product.store_product_id.ilike(term),
                Product.category.ilike(term),
                Product.meta_keywords.ilike(term),
            )
        )
    total = q.count()
    products = (
        q.order_by(Product.sort_order, Product.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    total_pages = max(1, (total + page_size - 1) // page_size)
    return {
        "products": [_serialize_product(p) for p in products],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
    }


@router.post("", status_code=201)
def create_product(
    body: ProductCreate,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _ensure_catalog_has_room(db, current_user.tenant_id)
    catalog_id = body.product_project_id
    if catalog_id:
        from app.models.product_project import ProductProject
        cat = (
            db.query(ProductProject)
            .filter(ProductProject.id == catalog_id, ProductProject.tenant_id == current_user.tenant_id)
            .first()
        )
        if not cat:
            raise HTTPException(status_code=404, detail="Product catalog not found")
    product = Product(
        tenant_id=current_user.tenant_id,
        product_project_id=catalog_id,
        name=body.name,
        brand=(body.brand or "").strip() or None,
        description=strip_html_text(body.description) if body.description else None,
        image_url=body.image_url,
        price=body.price,
        discount_price=body.discount_price,
        currency=body.currency,
        category=body.category,
        color=(body.color or "").strip() or None,
        color_hex=normalize_color_hex(body.color_hex),
        size=(body.size or "").strip() or None,
        cup_size=(body.cup_size or "").strip() or None,
        meta_keywords=normalize_meta_keywords(body.meta_keywords),
        audience=resolve_product_audience(
            body.audience,
            body.name,
            strip_html_text(body.description) if body.description else None,
        ),
        store_url=(body.store_url or "").strip() or None,
        store_product_id=(body.store_product_id or "").strip() or None,
        is_active=body.is_active,
        sort_order=body.sort_order,
    )
    if body.price is not None or body.discount_price is not None:
        mark_product_price_synced(product)
    db.add(product)
    db.commit()
    db.refresh(product)
    from app.workers.faq_worker import _queue_product_faqs

    _queue_product_faqs(str(product.id), str(current_user.tenant_id))
    if catalog_id:
        from app.models.product_project import ProductProject
        from app.services.catalog_api_service import sync_catalog_product_to_cache

        cat = db.query(ProductProject).filter(ProductProject.id == catalog_id).first()
        if cat:
            sync_catalog_product_to_cache(db, cat, product, action="add")
    return _serialize_product(product)


@router.post("/upload/preview")
async def preview_products_upload(
    file: UploadFile = File(...),
    current_user=Depends(get_current_user),
):
    """Analyze CSV/XLSX and return AI column mapping + sample rows before import."""
    filename = (file.filename or "").lower()
    if not filename.endswith((".csv", ".xlsx", ".xls")):
        raise HTTPException(status_code=400, detail="Only CSV and XLSX files are supported.")

    content = await file.read()
    if len(content) > MAX_FILE_SIZE_BYTES:
        mb = MAX_FILE_SIZE_BYTES // (1024 * 1024)
        raise HTTPException(status_code=400, detail=f"File too large. Maximum size is {mb} MB.")

    try:
        headers, raw_rows = parse_upload_file(content, filename)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error("Preview parse failed: %s", e)
        raise HTTPException(status_code=400, detail=f"Failed to parse file: {e}")

    if not headers or not raw_rows:
        raise HTTPException(status_code=400, detail="File is empty or has no readable data.")

    mapping = await _resolve_mapping(headers, raw_rows[:10])
    if "name" not in mapping.values():
        raise HTTPException(
            status_code=400,
            detail=f'Could not identify a "name" column. Headers: {headers[:25]}',
        )

    sample_products = apply_product_mapping(raw_rows[:5], mapping)
    warnings = build_import_warnings(raw_rows, mapping, apply_product_mapping(raw_rows[:100], mapping))

    return {
        "filename": file.filename,
        "total_rows": len(raw_rows),
        "column_mapping": {col: field for col, field in mapping.items()},
        "mapping_summary": mapping_summary(mapping),
        "sample_products": sample_products,
        "warnings": warnings,
    }


def _queue_categories_if_none(db: Session, catalog_id: UUID) -> bool:
    """After an import, derive categories if the source file supplied none.

    A catalog with no categories at all cannot use category search tiers and
    cannot tell a shopper what the store sells, so it is worth one LLM pass.
    Partially categorized catalogs are left alone - that is the merchant's data.
    """
    try:
        categorized = (
            db.query(Product.id)
            .filter(
                Product.product_project_id == catalog_id,
                Product.is_active.is_(True),
                Product.category.isnot(None),
                func.trim(Product.category) != "",
            )
            .limit(1)
            .first()
        )
        if categorized:
            return False

        from app.services.catalog_cache_service import claim_rebuild_slot

        if not claim_rebuild_slot(f"categories:{catalog_id}", 900):
            return False

        from app.workers.catalog_worker import queue_category_backfill

        return queue_category_backfill(catalog_id)
    except Exception as e:
        logger.warning("Could not queue category detection for %s: %s", catalog_id, e)
        return False


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_products_file(
    file: UploadFile = File(...),
    column_mapping: Optional[str] = Form(None),
    product_project_id: Optional[UUID] = Form(None),
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Import products from CSV/XLSX. Pass column_mapping JSON from preview to confirm mapping."""
    tenant_id = current_user.tenant_id
    catalog_id = product_project_id
    if catalog_id:
        from app.models.product_project import ProductProject
        cat = (
            db.query(ProductProject)
            .filter(ProductProject.id == catalog_id, ProductProject.tenant_id == tenant_id)
            .first()
        )
        if not cat:
            raise HTTPException(status_code=404, detail="Product catalog not found")
    filename = (file.filename or "").lower()
    if not filename.endswith((".csv", ".xlsx", ".xls")):
        raise HTTPException(status_code=400, detail="Only CSV and XLSX files are supported.")

    _ensure_catalog_has_room(db, tenant_id)

    content = await file.read()
    if len(content) > MAX_FILE_SIZE_BYTES:
        mb = MAX_FILE_SIZE_BYTES // (1024 * 1024)
        raise HTTPException(status_code=400, detail=f"File too large. Maximum size is {mb} MB.")

    try:
        headers, raw_rows = parse_upload_file(content, filename)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error("Failed to parse product file: %s", e)
        raise HTTPException(status_code=400, detail=f"Failed to parse file: {e}")

    if not headers or not raw_rows:
        raise HTTPException(status_code=400, detail="File is empty or has no readable data.")

    confirmed = _parse_column_mapping(column_mapping)
    if confirmed:
        mapping = confirmed
    else:
        mapping = await _resolve_mapping(headers, raw_rows[:10])

    if "name" not in mapping.values():
        raise HTTPException(
            status_code=400,
            detail=(
                f'Could not identify a "name" column. Detected columns: {headers[:20]}. '
                "Use upload preview first or download the example CSV."
            ),
        )

    products_data = apply_product_mapping(raw_rows, mapping)
    if not products_data:
        raise HTTPException(
            status_code=400,
            detail="No valid products found. Each row must have a product name.",
        )

    # Only the columns needed for dedupe - loading full ORM rows for a large
    # catalog is what makes a big import stall.
    existing_q = db.query(
        Product.id,
        Product.name,
        Product.color,
        Product.size,
        Product.cup_size,
        Product.brand,
        Product.meta_keywords,
        Product.store_product_id,
    ).filter(Product.tenant_id == tenant_id)
    if catalog_id:
        existing_q = existing_q.filter(Product.product_project_id == catalog_id)
    existing_by_key: dict[str, UUID] = {}
    existing_by_sku: dict[str, UUID] = {}
    existing_records: dict[UUID, dict[str, str | None]] = {}
    for pid, name, color, size, cup_size, brand, meta_keywords, store_product_id in existing_q.all():
        existing_records[pid] = {
            "brand": brand,
            "meta_keywords": meta_keywords,
        }
        key = product_variant_key(name or "", color, size, cup_size)
        existing_by_key[key] = pid
        sku = (store_product_id or "").strip()
        if sku:
            existing_by_sku[sku] = pid
    seen_in_file: set[str] = set()
    to_create: list[dict[str, Any]] = []
    skipped_duplicate = 0
    brand_updated = 0
    meta_updated = 0
    existing_updates: dict[UUID, dict[str, Any]] = {}
    row_errors: list[str] = []

    for i, pdata in enumerate(products_data, start=2):
        name = (pdata.get("name") or "").strip()
        if not name:
            row_errors.append(f"Row {i}: missing name")
            continue
        key = product_variant_key(name, pdata.get("color"), pdata.get("size"), pdata.get("cup_size"))
        if key in seen_in_file:
            skipped_duplicate += 1
            continue

        existing_id: UUID | None = None
        sku = (pdata.get("store_product_id") or "").strip()
        if sku and sku in existing_by_sku:
            existing_id = existing_by_sku[sku]
        elif key in existing_by_key:
            existing_id = existing_by_key[key]

        if existing_id is not None:
            rec = existing_records[existing_id]
            patch = import_patch_for_existing_row(
                pdata,
                existing_brand=rec.get("brand"),
                existing_meta=rec.get("meta_keywords"),
            )
            if patch.get("brand"):
                brand_updated += 1
            if patch.get("meta_keywords"):
                meta_updated += 1
            if patch:
                merged = {**existing_updates.get(existing_id, {}), **patch}
                existing_updates[existing_id] = merged
                existing_records[existing_id] = {
                    **rec,
                    **{k: str(v) if v is not None else None for k, v in patch.items()},
                }
            skipped_duplicate += 1
            continue
        seen_in_file.add(key)
        to_create.append(pdata)

    if existing_updates:
        for pid, fields in existing_updates.items():
            db.query(Product).filter(Product.id == pid).update(fields)
        db.commit()

    current, limit = _catalog_usage_and_limit(db, tenant_id)
    total_candidates = len(to_create)
    to_create, skipped_limit = cap_import_batch(to_create, current, limit)

    def _sync_import_updates(updated_ids: set[UUID]) -> None:
        if not catalog_id or not updated_ids:
            return
        from app.models.product_project import ProductProject
        from app.services.catalog_api_service import sync_catalog_product_to_cache

        cat = (
            db.query(ProductProject)
            .filter(ProductProject.id == catalog_id, ProductProject.tenant_id == tenant_id)
            .first()
        )
        if not cat:
            return
        updated = (
            db.query(Product)
            .filter(Product.id.in_(list(updated_ids)))
            .all()
        )
        for product in updated:
            sync_catalog_product_to_cache(
                db,
                cat,
                product,
                action="update",
                search_fields_changed=True,
            )

    if not to_create:
        _sync_import_updates(set(existing_updates.keys()))
        if total_candidates == 0:
            msg = f"No new products to import from {file.filename}"
            if brand_updated:
                msg += f" Updated brand on {brand_updated} existing product(s)."
            if meta_updated:
                msg += f" Updated meta keywords on {meta_updated} existing product(s)."
            return {
                "message": msg,
                "count": 0,
                "brand_updated": brand_updated,
                "meta_updated": meta_updated,
                "skipped_duplicate": skipped_duplicate,
                "skipped_limit": 0,
                "catalog_current": current,
                "catalog_limit": limit,
                "errors": row_errors[:50],
                "column_mapping": {col: field for col, field in mapping.items()},
                "mapping_summary": mapping_summary(mapping),
            }
        msg = catalog_limit_message(current, limit)
        if skipped_duplicate:
            msg += f" {skipped_duplicate} duplicate row(s) were also skipped."
        if brand_updated:
            msg += f" Updated brand on {brand_updated} existing product(s)."
        if meta_updated:
            msg += f" Updated meta keywords on {meta_updated} existing product(s)."
        return {
            "message": msg,
            "count": 0,
            "brand_updated": brand_updated,
            "meta_updated": meta_updated,
            "skipped_duplicate": skipped_duplicate,
            "skipped_limit": skipped_limit or total_candidates,
            "catalog_current": current,
            "catalog_limit": limit,
            "errors": row_errors[:50],
            "column_mapping": {col: field for col, field in mapping.items()},
            "mapping_summary": mapping_summary(mapping),
        }

    created = 0
    for start in range(0, len(to_create), BATCH_SIZE):
        batch = to_create[start : start + BATCH_SIZE]
        for pdata in batch:
            product = Product(
                tenant_id=tenant_id,
                product_project_id=catalog_id,
                name=pdata["name"],
                brand=(pdata.get("brand") or "").strip() or None,
                description=pdata.get("description"),
                image_url=pdata.get("image_url"),
                price=pdata.get("price"),
                discount_price=pdata.get("discount_price"),
                currency=pdata.get("currency") or "USD",
                category=pdata.get("category"),
                color=(pdata.get("color") or "").strip() or None,
                color_hex=normalize_color_hex(pdata.get("color_hex")),
                size=(pdata.get("size") or "").strip() or None,
                cup_size=(pdata.get("cup_size") or "").strip() or None,
                meta_keywords=normalize_meta_keywords(pdata.get("meta_keywords")),
                audience=pdata.get("audience"),
                store_url=(pdata.get("store_url") or "").strip() or None,
                store_product_id=(pdata.get("store_product_id") or "").strip() or None,
                is_active=pdata.get("is_active", True),
                sort_order=pdata.get("sort_order", 0),
            )
            if pdata.get("price") is not None or pdata.get("discount_price") is not None:
                mark_product_price_synced(product)
            db.add(product)
            created += 1
        db.commit()

    categories_queued = False
    if catalog_id and created:
        from app.services.catalog_api_service import schedule_dual_cache_rebuild

        schedule_dual_cache_rebuild(catalog_id)
        categories_queued = _queue_categories_if_none(db, catalog_id)
    if catalog_id and existing_updates and not created:
        _sync_import_updates(set(existing_updates.keys()))

    msg = f"Imported {created} product(s) from {file.filename}"
    if categories_queued:
        msg += " This file had no category column, so categories are being detected in the background."
    if brand_updated:
        msg += f" Updated brand on {brand_updated} existing product(s)."
    if meta_updated:
        msg += f" Updated meta keywords on {meta_updated} existing product(s)."
    if total_candidates > created or skipped_limit:
        skipped_limit = skipped_limit or (total_candidates - created)
        if limit is not None:
            msg += f" ({skipped_limit} skipped - plan limit is {limit} products"
            msg += f", {current + created}/{limit} in catalog"
            msg += "). Upgrade to import more."

    if skipped_duplicate:
        msg += f" {skipped_duplicate} duplicate row(s) skipped."

    return {
        "message": msg,
        "count": created,
        "brand_updated": brand_updated,
        "meta_updated": meta_updated,
        "skipped_duplicate": skipped_duplicate,
        "skipped_limit": skipped_limit,
        "catalog_current": current + created,
        "catalog_limit": limit,
        "categories_queued": categories_queued,
        "errors": row_errors[:50],
        "column_mapping": {col: field for col, field in mapping.items()},
        "mapping_summary": mapping_summary(mapping),
    }


@router.put("/{product_id}")
def update_product(
    product_id: UUID,
    body: ProductUpdate,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    product = (
        db.query(Product)
        .filter(Product.id == product_id, Product.tenant_id == current_user.tenant_id)
        .first()
    )
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    updates = body.model_dump(exclude_unset=True)
    if "description" in updates and updates["description"]:
        updates["description"] = strip_html_text(updates["description"])
    if "store_product_id" in updates:
        updates["store_product_id"] = (updates.get("store_product_id") or "").strip() or None
    if "price" in updates and updates["price"] is None:
        updates["price"] = None
    if "discount_price" in updates and updates["discount_price"] is None:
        updates["discount_price"] = None
    if "color" in updates:
        updates["color"] = (updates.get("color") or "").strip() or None
    if "color_hex" in updates:
        updates["color_hex"] = normalize_color_hex(updates.get("color_hex"))
    if "size" in updates:
        updates["size"] = (updates.get("size") or "").strip() or None
    if "cup_size" in updates:
        updates["cup_size"] = (updates.get("cup_size") or "").strip() or None
    if "meta_keywords" in updates:
        updates["meta_keywords"] = normalize_meta_keywords(updates.get("meta_keywords"))
    if "brand" in updates:
        updates["brand"] = (updates.get("brand") or "").strip() or None
    if "audience" in updates:
        name = updates.get("name") or product.name
        desc = updates.get("description") if "description" in updates else product.description
        updates["audience"] = resolve_product_audience(updates.get("audience"), name, desc)
    for field, value in updates.items():
        setattr(product, field, value)
    if "price" in updates or "discount_price" in updates:
        mark_product_price_synced(product)
    db.commit()
    db.refresh(product)
    from app.workers.faq_worker import _queue_product_faqs

    _queue_product_faqs(str(product.id), str(current_user.tenant_id))
    if product.product_project_id:
        from app.models.product_project import ProductProject
        from app.services.catalog_api_service import _payload_affects_search, sync_catalog_product_to_cache

        cat = (
            db.query(ProductProject)
            .filter(ProductProject.id == product.product_project_id)
            .first()
        )
        if cat:
            search_changed = _payload_affects_search(updates)
            if updates.get("is_active") is False:
                search_changed = True
            sync_catalog_product_to_cache(
                db,
                cat,
                product,
                action="update",
                search_fields_changed=search_changed,
            )
    return _serialize_product(product)


class BulkDeleteProductsRequest(BaseModel):
    product_ids: List[UUID]


@router.post("/bulk-delete", status_code=status.HTTP_200_OK)
def bulk_delete_products(
    body: BulkDeleteProductsRequest,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete multiple products for the current tenant."""
    if not body.product_ids:
        raise HTTPException(status_code=400, detail="No product IDs provided")
    affected = (
        db.query(Product)
        .filter(
            Product.id.in_(body.product_ids),
            Product.tenant_id == current_user.tenant_id,
        )
        .all()
    )
    catalog_ids = {p.product_project_id for p in affected if p.product_project_id}
    deleted = (
        db.query(Product)
        .filter(
            Product.id.in_(body.product_ids),
            Product.tenant_id == current_user.tenant_id,
        )
        .delete(synchronize_session=False)
    )
    db.commit()
    if deleted:
        from app.services.catalog_api_service import schedule_dual_cache_rebuild

        for catalog_id in catalog_ids:
            schedule_dual_cache_rebuild(catalog_id)
    return {"message": f"Deleted {deleted} product(s)", "count": deleted}


@router.post("/delete-all", status_code=status.HTTP_200_OK)
def delete_all_catalog_products(
    product_project_id: UUID = Query(..., description="Catalog UUID — deletes every product in this catalog"),
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete all products in one catalog for the current tenant."""
    from app.models.product_project import ProductProject

    catalog = (
        db.query(ProductProject)
        .filter(
            ProductProject.id == product_project_id,
            ProductProject.tenant_id == current_user.tenant_id,
        )
        .first()
    )
    if not catalog:
        raise HTTPException(status_code=404, detail="Product catalog not found")

    deleted = (
        db.query(Product)
        .filter(
            Product.tenant_id == current_user.tenant_id,
            Product.product_project_id == product_project_id,
        )
        .delete(synchronize_session=False)
    )
    db.commit()
    if deleted:
        from app.services.catalog_api_service import schedule_dual_cache_rebuild

        schedule_dual_cache_rebuild(product_project_id)
    return {
        "message": f"Deleted all {deleted} product(s) from catalog",
        "count": deleted,
    }


@router.delete("/{product_id}", status_code=204)
def delete_product(
    product_id: UUID,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    product = (
        db.query(Product)
        .filter(Product.id == product_id, Product.tenant_id == current_user.tenant_id)
        .first()
    )
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    catalog_id = product.product_project_id
    pid = str(product.id)
    db.delete(product)
    db.commit()
    if catalog_id:
        from app.services.catalog_cache_service import load_catalog_cache, remove_product_from_catalog_cache
        from app.services.catalog_embedding_service import schedule_catalog_product_embedding_update
        from app.services.catalog_api_service import schedule_dual_cache_rebuild

        if load_catalog_cache(catalog_id):
            remove_product_from_catalog_cache(catalog_id, pid)
            schedule_catalog_product_embedding_update(catalog_id, pid, remove=True)
        else:
            schedule_dual_cache_rebuild(catalog_id)
