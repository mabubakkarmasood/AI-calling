"""Tenant product catalog CRUD API."""
import json
import logging
from typing import Any, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.product import Product
from app.models.tenant import Tenant
from app.services.product_import import (
    BATCH_SIZE,
    MAX_FILE_SIZE_BYTES,
    apply_product_mapping,
    build_import_warnings,
    fallback_map_product_columns,
    mapping_summary,
    merge_product_mappings,
    parse_upload_file,
    strip_html_text,
)
from app.services.product_import_ai import ai_map_product_columns
from app.services.products_catalog_limits import (
    cap_import_batch,
    catalog_limit_message,
)
from app.utils.auth_utils import get_current_user

logger = logging.getLogger(__name__)
router = APIRouter()


class ProductCreate(BaseModel):
    name: str
    description: Optional[str] = None
    image_url: Optional[str] = None
    price: Optional[float] = None
    currency: str = "USD"
    category: Optional[str] = None
    is_active: bool = True
    sort_order: int = 0


class ProductUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    image_url: Optional[str] = None
    price: Optional[float] = None
    currency: Optional[str] = None
    category: Optional[str] = None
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
    currency = (p.currency or "USD").upper().strip()
    desc = strip_html_text(p.description) if p.description else None
    return {
        "id": str(p.id),
        "name": p.name,
        "description": desc,
        "image_url": p.image_url,
        "price": price,
        "currency": currency,
        "category": p.category,
        "is_active": p.is_active,
        "sort_order": p.sort_order,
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
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    products = (
        db.query(Product)
        .filter(Product.tenant_id == current_user.tenant_id)
        .order_by(Product.sort_order, Product.created_at.desc())
        .all()
    )
    return [_serialize_product(p) for p in products]


@router.post("", status_code=201)
def create_product(
    body: ProductCreate,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _ensure_catalog_has_room(db, current_user.tenant_id)
    product = Product(
        tenant_id=current_user.tenant_id,
        name=body.name,
        description=strip_html_text(body.description) if body.description else None,
        image_url=body.image_url,
        price=body.price,
        currency=body.currency,
        category=body.category,
        is_active=body.is_active,
        sort_order=body.sort_order,
    )
    db.add(product)
    db.commit()
    db.refresh(product)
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


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_products_file(
    file: UploadFile = File(...),
    column_mapping: Optional[str] = Form(None),
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Import products from CSV/XLSX. Pass column_mapping JSON from preview to confirm mapping."""
    tenant_id = current_user.tenant_id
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

    existing_names = {
        (n or "").strip().lower()
        for (n,) in db.query(Product.name).filter(Product.tenant_id == tenant_id).all()
    }
    seen_in_file: set[str] = set()
    to_create: list[dict[str, Any]] = []
    skipped_duplicate = 0
    row_errors: list[str] = []

    for i, pdata in enumerate(products_data, start=2):
        name = (pdata.get("name") or "").strip()
        if not name:
            row_errors.append(f"Row {i}: missing name")
            continue
        key = name.lower()
        if key in seen_in_file or key in existing_names:
            skipped_duplicate += 1
            continue
        seen_in_file.add(key)
        to_create.append(pdata)

    current, limit = _catalog_usage_and_limit(db, tenant_id)
    total_candidates = len(to_create)
    to_create, skipped_limit = cap_import_batch(to_create, current, limit)

    if not to_create:
        if total_candidates == 0:
            return {
                "message": f"No new products to import from {file.filename}",
                "count": 0,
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
        return {
            "message": msg,
            "count": 0,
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
                name=pdata["name"],
                description=pdata.get("description"),
                image_url=pdata.get("image_url"),
                price=pdata.get("price"),
                currency=pdata.get("currency") or "USD",
                category=pdata.get("category"),
                is_active=pdata.get("is_active", True),
                sort_order=pdata.get("sort_order", 0),
            )
            db.add(product)
            created += 1
        db.commit()

    msg = f"Imported {created} product(s) from {file.filename}"
    if total_candidates > created or skipped_limit:
        skipped_limit = skipped_limit or (total_candidates - created)
        if limit is not None:
            msg += f" ({skipped_limit} skipped — plan limit is {limit} products"
            msg += f", {current + created}/{limit} in catalog"
            msg += "). Upgrade to import more."

    if skipped_duplicate:
        msg += f" {skipped_duplicate} duplicate row(s) skipped."

    return {
        "message": msg,
        "count": created,
        "skipped_duplicate": skipped_duplicate,
        "skipped_limit": skipped_limit,
        "catalog_current": current + created,
        "catalog_limit": limit,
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

    updates = body.dict(exclude_unset=True)
    if "description" in updates and updates["description"]:
        updates["description"] = strip_html_text(updates["description"])
    for field, value in updates.items():
        setattr(product, field, value)
    db.commit()
    db.refresh(product)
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
    deleted = (
        db.query(Product)
        .filter(
            Product.id.in_(body.product_ids),
            Product.tenant_id == current_user.tenant_id,
        )
        .delete(synchronize_session=False)
    )
    db.commit()
    return {"message": f"Deleted {deleted} product(s)", "count": deleted}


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
    db.delete(product)
    db.commit()
